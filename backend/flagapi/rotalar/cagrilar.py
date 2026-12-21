"""Çağrılar: yükleme, liste, transkript, satır/konuşmacı/flag düzeltmeleri, inceleme, yeniden flag'leme, iş durumu."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from ..db import Cagri, Flag, Inceleme, Is, Sira
from ..isleme import (
    DUZELTME_KARARI,
    _kelimeleri_onar,
    aranan_turler,
    duzeltme_uygula,
    sira_flaglari,
)
from ..listeler import katman_yukle
from ..maske import maskele
from ..saklama import cagri_sil, temizle
from ..semalar import (
    UZANTILAR,
    DuzeltmeIstegi,
    IncelemeIstegi,
    MetinIstegi,
    SatirIstegi,
)
from ..ses_dogrula import DosyaHatasi, dogrula
from ..yetki import aktif_kullanici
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
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            return {"dosya": c.dosya_adi, "sure": c.sure or 0, "stt_motoru": c.stt_motoru,
                    "ses_var": Path(c.yol).exists(),
                    "model_surumu": c.model_surumu,
                    "siralar": [{"no": x.no, "konusmaci": x.konusmaci, "kanal": x.kanal, "bas": x.bas,
                                 "bit": x.bit, "kelimeler": x.kelimeler,
                                 **({"duzeltme": x.duzeltme} if x.duzeltme else {})} for x in c.siralar],
                    "duzeltmeler": [{"karar": i.karar, "sira_no": i.sira_no, "kelime_bas": i.kelime_bas,
                                     "kelime_bit": i.kelime_bit, "dogru_tur": i.dogru_tur}
                                    for i in s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)
                                                       .order_by(Inceleme.id))]}

    @r.post("/api/calls/{cagri_id}/rolleri-degistir")
    def rolleri_degistir(cagri_id: str, inceleyen: str | None = None):
        """Bütün MÜŞTERİ satırlarını TEMSİLCİ, TEMSİLCİ satırlarını MÜŞTERİ yapar (konuşmacı ayırma rolleri ters
        bulduysa: ör. giden aramada telefonu ilk açan müşteri). Her satır bir konuşmacı düzeltmesi olarak kaydedilir.
        Tekrar çağrılırsa geri alır."""
        karsi = {"MUSTERI": "TEMSILCI", "TEMSILCI": "MUSTERI"}
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            for sira in c.siralar:
                if sira.konusmaci not in karsi:
                    continue
                d = {"konusmaci": sira.konusmaci, "kelimeler": sira.kelimeler, "kanal": sira.kanal}
                duzeltme_uygula(d, "konusmaci", rol=karsi[sira.konusmaci])
                sira.konusmaci, sira.kelimeler = d["konusmaci"], d["kelimeler"]
                s.execute(delete(Flag).where(Flag.cagri_id == c.id, Flag.sira_no == sira.no))
                for f in sira_flaglari(sira.no, sira.konusmaci, sira.kelimeler, sira.kanal):
                    s.add(Flag(cagri_id=c.id, **{"model_surumu": c.model_surumu or "elle", **f}))
                s.add(Inceleme(cagri_id=c.id, karar="konusmaci", dogru_tur=sira.konusmaci, sira_no=sira.no,
                               not_="rolleri_degistir", inceleyen=inceleyen or aktif_kullanici.get()))
            s.commit()
        return transkript(cagri_id)

    @r.post("/api/calls/{cagri_id}/satir")
    def satir(cagri_id: str, istek: SatirIstegi):
        """Satır düzeni: "bol" — sıra no'yu kelime_bas'tan ikiye böler (iki kişinin karıştığı satır; ikinci parça
        aynı konuşmacıyla başlar, sonra açılır listeden değiştirilir); "birlestir" — sırayı bir öncekine ekler
        (konuşmacı öncekinin). Sonraki sıraların numaraları, flag'leri ve incelemeleri kaydırılır."""
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            siralar = list(c.siralar)
            k = next((i for i, x in enumerate(siralar) if x.no == istek.sira_no), None)
            if k is None:
                raise HTTPException(404, "konuşma sırası bulunamadı")
            sira = siralar[k]
            incelemeler = list(s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)))
            if istek.islem == "bol":
                j = istek.kelime_bas
                if j is None or not 1 <= j < len(sira.kelimeler):
                    raise HTTPException(422, f"bölme yeri 1..{len(sira.kelimeler) - 1} arasında olmalı")
                for x in siralar[k + 1:]:
                    x.no += 1
                for i in incelemeler:
                    if i.sira_no is not None and i.sira_no > sira.no:
                        i.sira_no += 1
                    elif i.sira_no == sira.no and i.kelime_bas is not None and i.kelime_bas >= j:
                        i.sira_no = sira.no + 1
                        i.kelime_bas -= j
                        i.kelime_bit = None if i.kelime_bit is None else i.kelime_bit - j
                kel = sira.kelimeler
                yeni = Sira(cagri_id=c.id, no=sira.no + 1, konusmaci=sira.konusmaci, kanal=sira.kanal,
                            bas=kel[j]["bas"], bit=sira.bit, kelimeler=_kelimeleri_onar(kel[j:]))
                sira.kelimeler, sira.bit = _kelimeleri_onar(kel[:j]), kel[j - 1]["bit"]
                c.siralar.append(yeni)
                degisen = [sira, yeni]
            else:
                if k == 0:
                    raise HTTPException(422, "ilk satır bir öncekiyle birleştirilemez")
                once = siralar[k - 1]
                n = len(once.kelimeler)
                for i in incelemeler:
                    if i.sira_no == sira.no:
                        i.sira_no = once.no
                        i.kelime_bas = None if i.kelime_bas is None else i.kelime_bas + n
                        i.kelime_bit = None if i.kelime_bit is None else i.kelime_bit + n
                    elif i.sira_no is not None and i.sira_no > sira.no:
                        i.sira_no -= 1
                once.kelimeler = _kelimeleri_onar(once.kelimeler + sira.kelimeler)
                once.bit = max(once.bit, sira.bit)
                c.siralar.remove(sira)
                s.delete(sira)
                for x in siralar[k + 1:]:
                    x.no -= 1
                degisen = [once]
            s.flush()
            # flag'ler sıra numarasına bağlı: hepsini yeni düzene göre yeniden kur
            s.execute(delete(Flag).where(Flag.cagri_id == c.id))
            for x in c.siralar:
                for f in sira_flaglari(x.no, x.konusmaci, x.kelimeler, x.kanal):
                    s.add(Flag(cagri_id=c.id, **{"model_surumu": c.model_surumu or "elle", **f}))
            s.add(Inceleme(cagri_id=c.id, karar="bolme" if istek.islem == "bol" else "birlesme",
                           sira_no=degisen[0].no, kelime_bas=istek.kelime_bas, inceleyen=istek.inceleyen or aktif_kullanici.get()))
            s.commit()
        return transkript(cagri_id)

    @r.post("/api/calls/{cagri_id}/metin")
    def metin_duzelt(cagri_id: str, istek: MetinIstegi):
        """Ses tanımanın yanlış yazdığı sırayı düzelt (K-041). Metin kaydedilmeden önce maskelenir (kişisel veri).
        Kelime sayısı aynıysa kelimeler yerinde düzelir ve o sıranın flag'leri yeni metinle yeniden kurulur; değilse
        düzeltme sıranın yanında saklanır (firma içi Whisper eğitiminin verisi). Boş metin ya da ses tanımanın
        yazdığının aynısı düzeltmeyi geri alır."""
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            sira = next((x for x in c.siralar if x.no == istek.sira_no), None)
            if sira is None:
                raise HTTPException(404, "konuşma sırası bulunamadı")
            stt = (sira.duzeltme or {}).get("stt") or " ".join(k["metin"] for k in sira.kelimeler)
            yeni_k = [{"metin": w} for w in istek.metin.split()]
            maskele(yeni_k)
            yeni = " ".join(k["metin"] for k in yeni_k)
            kelimeler = [dict(k) for k in sira.kelimeler]
            hedef = yeni.split() if yeni else stt.split()  # geri alınca ses tanımanın metni geri gelir
            if len(hedef) == len(kelimeler):
                for k, w in zip(kelimeler, hedef):
                    k["metin"] = w
                sira.kelimeler = kelimeler
            geri = not yeni or yeni == stt
            sira.duzeltme = None if geri else {"metin": yeni, "stt": stt, "zaman": datetime.now(UTC).isoformat(timespec="seconds"),
                                               "inceleyen": istek.inceleyen or aktif_kullanici.get(),
                                               "kelimeler_guncel": len(hedef) == len(kelimeler)}
            s.execute(delete(Flag).where(Flag.cagri_id == c.id, Flag.sira_no == sira.no))
            for f in sira_flaglari(sira.no, sira.konusmaci, sira.kelimeler, sira.kanal):
                s.add(Flag(cagri_id=c.id, **{"model_surumu": c.model_surumu or "elle", **f}))
            s.add(Inceleme(cagri_id=c.id, karar="metin_geri" if geri else "metin_duzelt", sira_no=sira.no,
                           not_=None if geri else f"stt:{stt[:900]}", inceleyen=istek.inceleyen or aktif_kullanici.get()))
            s.commit()
        return transkript(cagri_id)

    @r.post("/api/calls/{cagri_id}/duzelt")
    def duzelt(cagri_id: str, istek: DuzeltmeIstegi):
        """İnsan düzeltmesi: flag sil / türünü değiştir / eksik flag ekle / doğru diye onayla / konuşmacıyı değiştir.
        Transkript ve flag'ler hemen güncellenir; düzeltme incelemeler tablosuna da yazılır (ölçüm ve eğitim verisi
        için) ve "Yeniden flag'le" sonrası tekrar uygulanır. Güncel transkripti döner."""
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            sira = next((x for x in c.siralar if x.no == istek.sira_no), None)
            if sira is None:
                raise HTTPException(404, "konuşma sırası bulunamadı")
            d = {"konusmaci": sira.konusmaci, "kelimeler": sira.kelimeler, "kanal": sira.kanal}
            # modelin o aralıktaki asıl türü (rapordaki kesinlik hesabı için; flag kaydı yeniden kurulunca kaybolur)
            model_tur = next((f["tur"] for f in sira_flaglari(sira.no, sira.konusmaci, sira.kelimeler, sira.kanal)
                              if istek.kelime_bas is not None and istek.kelime_bit is not None
                              and f["kelime_bas"] <= istek.kelime_bit and f["kelime_bit"] >= istek.kelime_bas), None)
            if istek.tur is not None and istek.tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.tur}")
            ozel = katman_yukle(Oturum).kimde
            izinli = aranan_turler(d["konusmaci"], d["kanal"], ozel)
            if istek.islem in ("flag_ekle", "flag_tur") and izinli is not None and istek.tur not in izinli:
                raise HTTPException(422, "anons sözüne flag eklenmez; önce konuşmacıyı düzelt" if not izinli else
                                    "bu tür temsilci sözünde aranmıyor; söz müşteriye aitse önce konuşmacıyı Müşteri yap")
            try:
                duzeltme_uygula(d, istek.islem, istek.kelime_bas, istek.kelime_bit, istek.tur, istek.konusmaci, ozel)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            sira.konusmaci, sira.kelimeler = d["konusmaci"], d["kelimeler"]
            s.execute(delete(Flag).where(Flag.cagri_id == c.id, Flag.sira_no == sira.no))
            for f in sira_flaglari(sira.no, sira.konusmaci, sira.kelimeler, sira.kanal):
                s.add(Flag(cagri_id=c.id, **{"model_surumu": c.model_surumu or "elle", **f}))
            s.add(Inceleme(cagri_id=c.id, karar=DUZELTME_KARARI[istek.islem],
                           dogru_tur=istek.konusmaci if istek.islem == "konusmaci" else istek.tur,
                           sira_no=sira.no, kelime_bas=istek.kelime_bas, kelime_bit=istek.kelime_bit,
                           not_=f"model_tur:{model_tur}" if model_tur and istek.islem != "flag_ekle" else None,
                           inceleyen=istek.inceleyen or aktif_kullanici.get()))
            s.commit()
        return transkript(cagri_id)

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

    @r.post("/api/calls/{cagri_id}/flagle")
    def yeniden_flagle(cagri_id: str):
        """Saklı metni şimdiki flag modeli + listelerle yeniden etiketler (görev: işçide çalışır). Çoğu zaman
        saniyeler içinde biter ve sonuç döner; uzarsa 202 + görev kimliği."""
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
        return b.gorev_sonucu(b.gorev("yeniden_flagle", {"cagri_id": cagri_id}), 20)

    @r.post("/api/flagle")
    def hepsini_flagle(hepsi: bool = Query(False, description="true: sürümü aynı olanlar da")):
        """Eski model sürümüyle işlenmiş bitmiş çağrıları yeniden etiketler (görev). 20 sn içinde biterse sonuç,
        yoksa 202 + görev kimliği (GET /api/gorevler/{id})."""
        return b.gorev_sonucu(b.gorev("hepsini_flagle", {"hepsi": hepsi}), 20)

    @r.get("/api/jobs/{is_id}")
    def is_durumu(is_id: str):
        with Oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                raise HTTPException(404, "iş bulunamadı")
            return {"id": is_.id, "cagri_id": is_.cagri_id, "durum": is_.durum, "deneme": is_.deneme,
                    "hata": is_.hata, "sureler": is_.sureler}

    @r.post("/api/reviews", status_code=201)
    def inceleme(istek: IncelemeIstegi):
        with Oturum() as s:
            _cagri(s, istek.cagri_id)
            if istek.flag_id is not None:
                f = s.get(Flag, istek.flag_id)
                if f is None or f.cagri_id != istek.cagri_id:
                    raise HTTPException(422, "flag bu çağrıya ait değil")
            elif istek.karar != "eksik":
                raise HTTPException(422, "flag_id yalnızca karar='eksik' iken boş olabilir")
            if istek.dogru_tur is not None and istek.dogru_tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.dogru_tur}")
            if istek.karar in ("eksik", "tur_degisti") and istek.dogru_tur is None:
                raise HTTPException(422, "bu karar için dogru_tur gerekli")
            if istek.karar == "eksik" and None in (istek.sira_no, istek.kelime_bas, istek.kelime_bit):
                raise HTTPException(422, "eksik flag için sira_no, kelime_bas, kelime_bit gerekli")
            if istek.flag_id is not None and istek.sira_no is None:  # yeniden flag'lemede tekrar uygulanabilsin
                istek.sira_no, istek.kelime_bas, istek.kelime_bit = f.sira_no, f.kelime_bas, f.kelime_bit
            kayit = Inceleme(cagri_id=istek.cagri_id, flag_id=istek.flag_id, karar=istek.karar,
                             dogru_tur=istek.dogru_tur, sira_no=istek.sira_no, kelime_bas=istek.kelime_bas,
                             kelime_bit=istek.kelime_bit, not_=istek.not_, inceleyen=istek.inceleyen or aktif_kullanici.get())
            s.add(kayit)
            s.commit()
            return {"id": kayit.id}

    return r
