"""Çağrılar: yükleme (doğrulama + tek analiz), liste, ayrıntı, transkript, ses, silme, bakım, iş durumu. Düzeltmeler: duzeltmeler.py."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..db import Cagri, Flag, Is
from ..saklama import cagri_sil, temizle
from ..semalar import (
    UZANTILAR,
)
from ..ses_dogrula import DosyaHatasi, dogrula
from . import Baglam, cagri_ozet


def kur(b: Baglam) -> APIRouter:
    r = APIRouter()
    a, Oturum, kuyruk = b.a, b.Oturum, b.kuyruk
    _cagri, _turler, _flag_sayilari = b.cagri, b.turler, b.flag_sayilari

    @r.post("/api/calls", status_code=202)
    async def cagri_yukle(dosya: UploadFile = File(...), ek_bilgi: str | None = Form(None),
                          oncelik: Literal["normal", "yuksek"] = Form("normal")):
        uz = Path(dosya.filename or "").suffix.lower()
        if uz not in UZANTILAR:
            raise HTTPException(415, f"desteklenmeyen biçim: {uz or '?'} (desteklenen: {', '.join(sorted(UZANTILAR))})")
        try:
            ek = json.loads(ek_bilgi) if ek_bilgi else {}
            if not isinstance(ek, dict):
                raise ValueError
        except ValueError:
            raise HTTPException(422, "ek_bilgi bir JSON nesnesi olmalı") from None
        # diske akıt + özet (büyük dosyayı belleğe almadan)
        ozet, boyut, sinir = hashlib.sha256(), 0, a.max_dosya_mb * 1024 * 1024
        with tempfile.NamedTemporaryFile(delete=False, dir=a.depo, suffix=uz) as gecici:
            while parca := await dosya.read(1 << 20):
                boyut += len(parca)
                if boyut > sinir:
                    gecici.close()
                    Path(gecici.name).unlink(missing_ok=True)
                    raise HTTPException(413, f"dosya {a.max_dosya_mb} MB'tan büyük")
                ozet.update(parca)
                gecici.write(parca)
        if boyut == 0:
            Path(gecici.name).unlink(missing_ok=True)
            raise HTTPException(422, "dosya boş")
        try:  # imza + içerik + süre/kanal/örnekleme sınırı (uzantı tek başına güvence değil)
            await run_in_threadpool(dogrula, gecici.name, uz, a.max_sure_dk * 60)
        except DosyaHatasi as e:
            Path(gecici.name).unlink(missing_ok=True)
            raise HTTPException(e.durum, str(e)) from None
        sha = ozet.hexdigest()
        anahtar = f"{sha}:{b.simdiki_stt or a.stt}"[:200]

        def _mevcut(s, c: Cagri) -> dict:
            is_ = s.scalars(select(Is).where(Is.cagri_id == c.id).order_by(Is.olusturma.desc())).first()
            return {"cagri_id": c.id, "is_id": is_.id if is_ else None, "durum": c.durum, "tekrar": True}

        with Oturum() as s:
            # aynı dosya AYNI STT modeliyle işlendiyse yeniden işleme; model değiştiyse (mihu → whisper, turbo → whisper-tel) yeni
            # analiz açılır, eskisi (ve üzerindeki inceleme/düzeltmeler) olduğu gibi kalır
            adaylar = s.scalars(select(Cagri).where(Cagri.sha256 == sha, Cagri.durum != "hata")
                                .order_by(Cagri.id.desc())).all()
            eski = next((c for c in adaylar if b.ayni_stt(c.stt_motoru)), None)
            if eski is not None:
                Path(gecici.name).unlink(missing_ok=True)
                return _mevcut(s, eski)
            hedef = a.depo / f"{sha}{uz}"
            if hedef.exists():  # aynı ses başka motorla işlenmişti: dosya zaten depoda
                Path(gecici.name).unlink(missing_ok=True)
            else:
                shutil.move(gecici.name, hedef)
            c = Cagri(dosya_adi=Path(dosya.filename).name[:255], sha256=sha, yol=str(hedef), ek_bilgi=ek,
                      analiz_anahtari=anahtar)
            s.add(c)
            try:
                s.flush()
                is_ = Is(cagri_id=c.id, oncelik=oncelik)
                s.add(is_)
                s.commit()
            except IntegrityError:
                # aynı dosya aynı anda başka bir istekle yüklendi: o kayıt kazandı, onu döndür (iş kuyruğa bir kez girer)
                s.rollback()
                eski = s.scalars(select(Cagri).where(Cagri.analiz_anahtari == anahtar)).first()
                if eski is None:
                    raise
                if not a.ses_sakla and eski.durum in ("bitti", "hata"):
                    hedef.unlink(missing_ok=True)  # kazanan iş sesi çoktan bıraktı; bu yükleme taşıdığı kopyayı bırakmasın
                return _mevcut(s, eski)
            cagri_id, is_id = c.id, is_.id
        kuyruk.ekle(is_id, oncelik)
        return {"cagri_id": cagri_id, "is_id": is_id, "durum": "sirada", "tekrar": False}

    @r.get("/api/calls")
    def cagrilar(durum: str | None = None, flag: str | None = Query(None, description="SIKAYET|IPTAL|KUFUR|IADE"),
                 sayfa: int = Query(1, ge=1), boyut: int = Query(50, ge=1, le=200)):
        with Oturum() as s:
            q = select(Cagri)
            if durum:
                q = q.where(Cagri.durum == durum)
            if flag:
                q = q.where(Cagri.id.in_(select(Flag.cagri_id).where(Flag.tur == flag.upper())))
            toplam = s.scalar(select(func.count()).select_from(q.subquery()))
            liste = list(s.scalars(q.order_by(Cagri.olusturma.desc()).offset((sayfa - 1) * boyut).limit(boyut)))
            sayilar = _flag_sayilari(s, [c.id for c in liste])
            return {"toplam": toplam, "sayfa": sayfa, "cagrilar": [cagri_ozet(c, sayilar[c.id]) for c in liste]}

    @r.get("/api/calls/{cagri_id}")
    def cagri(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            is_ = s.scalars(select(Is).where(Is.cagri_id == c.id).order_by(Is.olusturma.desc())).first()
            d = cagri_ozet(c, _flag_sayilari(s, [c.id])[c.id])
            d["is"] = None if is_ is None else {"id": is_.id, "durum": is_.durum, "deneme": is_.deneme,
                                               "hata": is_.hata, "sureler": is_.sureler,
                                               "oncelik": is_.oncelik or "normal"}
            return d

    @r.get("/api/calls/{cagri_id}/transcript")
    def transkript(cagri_id: str):
        return b.transkript(cagri_id)

    @r.get("/api/calls/{cagri_id}/flags")
    def flagler(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            return [{"id": f.id, "tur": f.tur, "metin": f.metin, "sira_no": f.sira_no, "kelime_bas": f.kelime_bas,
                     "kelime_bit": f.kelime_bit, "bas": f.bas, "bit": f.bit, "konusmaci": f.konusmaci,
                     "model_surumu": f.model_surumu, "guven": f.guven, "alt_kategori": f.alt_kategori}
                    for f in c.flagler]

    @r.get("/api/calls/{cagri_id}/audio")
    def ses_dosyasi(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if not Path(c.yol).exists():
                raise HTTPException(410, "ses dosyası saklanmıyor (SES_SAKLA=hayir) ya da saklama süresi dolmuş")
            return FileResponse(c.yol, filename=c.dosya_adi)

    @r.delete("/api/calls/{cagri_id}")
    def cagri_silme(cagri_id: str):
        """KVKK silme talebi: ses, metin, flag ve incelemeler kalıcı olarak silinir."""
        with Oturum() as s:
            cagri_sil(s, _cagri(s, cagri_id))
            s.commit()
        return {"silindi": cagri_id}

    @r.post("/api/bakim/temizle")
    def bakim_temizle():
        """Saklama süresi dolanları şimdi sil (normalde her 6 saatte bir kendiliğinden çalışır)."""
        return {**temizle(a, Oturum), "ses_saklama_gun": a.ses_saklama_gun, "metin_saklama_gun": a.metin_saklama_gun}

    @r.get("/api/jobs/{is_id}")
    def is_durumu(is_id: str):
        with Oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                raise HTTPException(404, "iş bulunamadı")
            return {"id": is_.id, "cagri_id": is_.cagri_id, "durum": is_.durum, "deneme": is_.deneme,
                    "hata": is_.hata, "sureler": is_.sureler}

    return r
