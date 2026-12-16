"""HTTP API (FastAPI).

    uvicorn flagapi.api:app --app-dir backend --port 8001

Uçlar:
  POST /api/calls                    çağrı dosyası yükle → analiz kuyruğa alınır (oncelik=yuksek: sıranın önüne)
  GET  /api/calls                    çağrı listesi (durum / flag türü süzgeci)
  GET  /api/calls/{id}               çağrı ayrıntısı + flag sayıları + iş durumu
  GET  /api/calls/{id}/transcript    zaman damgalı, BILOU etiketli transkript (arayüzün AnalizSonucu biçimi)
  GET  /api/calls/{id}/flags         tespit edilen flag'ler
  GET  /api/calls/{id}/audio         ses dosyası (arayüzde oynatmak için)
  GET  /api/jobs/{id}                analiz işinin durumu
  DELETE /api/calls/{id}             KVKK silme: çağrının sesi, metni, flag'leri, incelemeleri
  POST /api/bakim/temizle            saklama süresi dolanları şimdi sil
  POST /api/calls/{id}/flagle        saklı metni şimdiki flag modeliyle yeniden etiketle (STT tekrar çalışmaz)
  POST /api/flagle                   eski model sürümüyle işlenmiş bütün çağrıları yeniden etiketle
  POST /api/reviews                  insan incelemesi (flag doğru / yanlış / eksik / türü değişmeli)
  GET  /api/reports/summary          özet: flag sayıları, inceleme doğruluk oranları
  GET  /api/saglik                   sistem durumu
  GET  /api/metrics                  Prometheus metrikleri (kuyruk, canlı işçi, analiz süresi, HTTP)
  GET  /api/islem-gecmisi            audit log: kim ne zaman neyi değiştirdi (yalnız yönetici)
Her uç /api/v1/... önekiyle de çağrılabilir (sürümlü adres; cevapta API-Version: 1). Kimlik, roller ve istek
sınırı: flagapi/yetki.py.
  GET  /api/veri                     data/bilou'daki etiketli veri dosyaları (Veri İnceleme)
  GET  /api/veri/{ad}                dosyanın satırları (kontrollü kopyası varsa o: kaldığın yerden)
  PUT  /api/veri/{ad}                incelenmiş satırları data/bilou/<ad>_kontrollu.jsonl olarak kaydet
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text

from .ayarlar import Ayarlar
from .db import Cagri, Flag, FlagTuruKaydi, Inceleme, IslemGecmisi, Is, ListeIfadesi, Sira, baglan, simdi
from .flag import FlagMotoru, flag_motoru_kur
from .isleme import DUZELTME_KARARI, Isleyici, _kelimeleri_onar, aranan_turler, duzeltme_uygula, sira_flaglari
from .kuyruk import RedisKuyruk, ThreadKuyruk
from .listeler import YERLESIK, ifade_normal, ipucu_yaz, katman_yukle, tara, tur_kimde, tur_kodu, tur_listesi
from .saklama import cagri_sil, temizle, zamanlayici_baslat
from .stt import Stt, stt_kur
from .olcum import IstekSayaci
from .olcum import metin as metrik_metni
from .yetki import IstekSiniri, aktif_kullanici, bul, izinli, kullanici_listesi

log = logging.getLogger(__name__)
UZANTILAR = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".amr", ".webm", ".wma", ".3gp", ".mp4"}
TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
ETIKET_SETI = {"O"} | {f"{on}-{t}" for t in TURLER for on in "BILU"}
_DOSYA_ADI = re.compile(r"^[\w.-]+\.jsonl$")
TUR_KALIBI = r"^[A-Z][A-Z0-9_]{1,15}$"
RENK_KALIBI = r"^#[0-9a-fA-F]{6}$"


class TurIstegi(BaseModel):
    """Şirkete özel flag türü (yalnız kelime listesiyle bulunur)."""
    ad: str = Field(min_length=2, max_length=40)
    renk: str | None = Field(None, pattern=RENK_KALIBI)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] = "MUSTERI"
    tanim: str | None = Field(None, max_length=300, description="anlamdan bul için Türkçe tanım (isteğe bağlı)")
    ipucu: str | None = Field(None, max_length=500, description="ipucu kelimeleri, virgülle (isteğe bağlı)")
    anlam_esik: float | None = Field(None, ge=0.3, le=0.99, description="türe özel anlam eşiği (boşsa genel)")


class TurGuncelleme(BaseModel):
    ad: str | None = Field(None, min_length=2, max_length=40)
    renk: str | None = Field(None, pattern=RENK_KALIBI)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] | None = None
    aktif: bool | None = None
    tanim: str | None = Field(None, max_length=300, description="boş metin tanımı kaldırır")
    ipucu: str | None = Field(None, max_length=500, description="ipucu kelimeleri, virgülle; boş metin kaldırır")
    anlam_esik: float | None = Field(None, ge=0, le=0.99, description="türe özel anlam eşiği; 0 genel eşiğe döndürür")


class AnlamOnizleIstegi(BaseModel):
    """Kaydetmeden önce: bu tanım + ipucu + eşikle mevcut çağrılarda hangi cümleler bulunurdu."""
    tur: str | None = Field(None, pattern=TUR_KALIBI, description="var olan tür (hariç listesi ve kimde için)")
    tanim: str = Field(min_length=5, max_length=300)
    ipucu: str | None = Field(None, max_length=500)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] | None = None
    esik: float | None = Field(None, ge=0.3, le=0.99)
    en_cok_cagri: int = Field(300, ge=1, le=5000)
    en_cok_cumle: int = Field(300, ge=1, le=2000, description="modelin bakacağı en çok cümle (süre sınırı)")
    ornek: int = Field(40, ge=0, le=200)


class IfadeIstegi(BaseModel):
    tur: str = Field(pattern=TUR_KALIBI)
    tip: Literal["ara", "haric"] = "ara"
    ifade: str = Field(min_length=2, max_length=200)


class TopluIfadeIstegi(BaseModel):
    """Dosyadan ya da yapıştırılan metinden çok ifade: satır, virgül ya da noktalı virgülle ayrılmış."""
    tur: str = Field(pattern=TUR_KALIBI)
    tip: Literal["ara", "haric"] = "ara"
    metin: str = Field(min_length=1, max_length=200_000)


class VeriKaydi(BaseModel):
    satirlar: list[dict] = Field(..., max_length=200_000)


class IncelemeIstegi(BaseModel):
    cagri_id: str
    karar: Literal["dogru", "yanlis", "eksik", "tur_degisti"]
    flag_id: int | None = None
    dogru_tur: str | None = Field(None, pattern=TUR_KALIBI)  # yerleşik dört tür ya da arayüzde tanımlı özel tür
    sira_no: int | None = None
    kelime_bas: int | None = Field(None, ge=0)
    kelime_bit: int | None = Field(None, ge=0)
    not_: str | None = Field(None, alias="not", max_length=2000)
    inceleyen: str | None = Field(None, max_length=64)


class DuzeltmeIstegi(BaseModel):
    """Arayüzden insan düzeltmesi. Kelime aralığı sıranın kelime sırasıdır (0'dan, iki uç dahil)."""
    islem: Literal["flag_sil", "flag_tur", "flag_ekle", "flag_dogru", "konusmaci"]
    sira_no: int = Field(ge=0)
    kelime_bas: int | None = Field(None, ge=0)
    kelime_bit: int | None = Field(None, ge=0)
    tur: str | None = Field(None, pattern=TUR_KALIBI)
    konusmaci: Literal["MUSTERI", "TEMSILCI", "SISTEM", "BILINMIYOR"] | None = None  # BILINMIYOR: emin değilim
    inceleyen: str | None = Field(None, max_length=64)


class SatirIstegi(BaseModel):
    """Satırı böl (kelime_bas: yeni satırın ilk kelimesi) ya da öncekiyle birleştir."""
    islem: Literal["bol", "birlestir"]
    sira_no: int = Field(ge=0)
    kelime_bas: int | None = Field(None, ge=1)
    inceleyen: str | None = Field(None, max_length=64)


def _motor_turu(stt_ad: str) -> str:
    """Kayıttaki STT adı ("whisper:large-v3-turbo", "mihu-turkish-stt-66m-v2") → ayardaki motor adı."""
    return stt_ad.split(":")[0].split("-")[0]


def _cagri_ozet(c: Cagri, sayilar: dict[str, int] | None = None) -> dict:
    return {"id": c.id, "dosya": c.dosya_adi, "durum": c.durum, "hata": c.hata, "sure": c.sure,
            "kanal_sayisi": c.kanal_sayisi, "stt_motoru": c.stt_motoru, "model_surumu": c.model_surumu,
            "olusturma": c.olusturma.isoformat(), "bitis": c.bitis.isoformat() if c.bitis else None,
            "flag_sayilari": sayilar if sayilar is not None else {}, "ek_bilgi": c.ek_bilgi}


def uygulama_kur(ayarlar: Ayarlar | None = None, stt: Stt | None = None, flag: FlagMotoru | None = None,
                 kuyruk=None) -> FastAPI:
    a = ayarlar or Ayarlar()
    a.depo.mkdir(parents=True, exist_ok=True)
    if a.db_url.startswith("sqlite:///"):
        Path(a.db_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    _, Oturum = baglan(a.db_url)

    if kuyruk is None:
        if a.redis_url:
            import redis

            kuyruk = RedisKuyruk(redis.Redis.from_url(a.redis_url))
        else:
            kuyruk = ThreadKuyruk(a.isci_sayisi, a.max_deneme)
    isleyici = None
    flag_isleyici: dict = {}  # Redis modunda yeniden flagleme için STT'siz işleyici (ilk istekte kurulur)

    def flagleyici() -> Isleyici:
        if isleyici is not None:
            return isleyici
        if "i" not in flag_isleyici:
            from .stt import SessizStt
            flag_isleyici["i"] = Isleyici(a, Oturum, SessizStt(), flag or flag_motoru_kur(a.flag_model_dir, a.flag_onnx))
        return flag_isleyici["i"]

    if isinstance(kuyruk, ThreadKuyruk):  # yerel mod: modeller bu süreçte yüklenir
        isleyici = Isleyici(a, Oturum, stt or stt_kur(a.stt, a.mihu_dir, a.stt_is_parcacigi, a.whisper_model, a.whisper_cihaz,
                                                        a.whisper_is_parcacigi, a.whisper_isin, a.whisper_ipucu),
                            flag or flag_motoru_kur(a.flag_model_dir, a.flag_onnx))
        kuyruk.bagla(isleyici.isle, isleyici.birak)
    simdiki_stt = isleyici.stt.ad if isleyici is not None else None  # tam ad: "whisper:whisper-tel-ct2"

    def ayni_stt(kayit: str | None) -> bool:
        if kayit is None:
            return True
        return kayit == simdiki_stt if simdiki_stt else _motor_turu(kayit) == a.stt

    @asynccontextmanager
    async def yasam(_app):
        if isinstance(kuyruk, ThreadKuyruk):  # kapanışta yarım kalan işleri yeniden kuyruğa al
            with Oturum() as s:
                for is_id, oncelik in s.execute(select(Is.id, Is.oncelik).where(Is.durum.in_(("sirada", "isleniyor")))):
                    kuyruk.ekle(is_id, oncelik or "normal")
        dur = zamanlayici_baslat(a, Oturum) if (a.ses_saklama_gun or a.metin_saklama_gun) else None
        yield
        if dur:
            dur.set()
        kuyruk.kapat(bekle=False)

    app = FastAPI(title="Ses Flag Tespiti API", version="1.0.0", lifespan=yasam)
    kullanicilar = kullanici_listesi(a)
    sinir = IstekSiniri(a.istek_siniri, a.yukleme_siniri)
    sayac = IstekSayaci()
    if not kullanicilar:
        log.warning("Kullanıcı/anahtar tanımlı değil: API kimliksiz (açık) çalışıyor. Yalnız geliştirme için!")

    def _gecmise_yaz(kayit: dict) -> None:
        try:
            with Oturum() as s:
                s.add(IslemGecmisi(**kayit))
                s.commit()
        except Exception:  # noqa: BLE001 — işlem geçmişi yazılamazsa istek yine tamamlanır
            log.exception("işlem geçmişi yazılamadı")

    @app.middleware("http")
    async def kapi(request, call_next):
        """Sırayla: /api/v1/... → /api/... (sürüm öneki) · kimlik (Bearer / X-API-Key) · rol yetkisi · istek sınırı
        · değiştirme isteklerini ve reddedilen girişleri işlem geçmişine yaz. /api/saglik herkese açık."""
        from starlette.concurrency import run_in_threadpool

        yol = request.url.path
        surumlu = yol.startswith("/api/v1/")
        if surumlu:
            yol = "/api/" + yol.removeprefix("/api/v1/")
            request.scope["path"] = yol
            request.scope["raw_path"] = yol.encode()
        if request.method == "OPTIONS" or not yol.startswith("/api/"):
            return await call_next(request)
        ip = request.client.host if request.client else None
        cagri = re.match(r"^/api/calls/([0-9a-f]{32})", yol)
        kayit = {"yontem": request.method, "yol": yol[:255], "ip": ip, "cagri_id": cagri.group(1) if cagri else None}
        kullanici = None
        if kullanicilar and yol != "/api/saglik":
            verilen = (request.headers.get("x-api-key")
                       or request.headers.get("authorization", "").removeprefix("Bearer ")).strip()
            kullanici = bul(kullanicilar, verilen)
            if kullanici is None:
                await run_in_threadpool(_gecmise_yaz, {**kayit, "durum_kodu": 401})
                return JSONResponse({"detail": "geçerli API anahtarı gerekli (Authorization: Bearer ...)"},
                                    status_code=401, headers={"WWW-Authenticate": "Bearer"})
            if not izinli(kullanici.rol, request.method, yol):
                await run_in_threadpool(_gecmise_yaz, {**kayit, "kullanici": kullanici.ad, "rol": kullanici.rol,
                                                       "durum_kodu": 403})
                ad = {"rapor": "yalnız okuma", "kalite": "okuma, yükleme ve inceleme"}.get(kullanici.rol, kullanici.rol)
                return JSONResponse({"detail": f"bu işlem için yetkin yok (rolün: {kullanici.rol} — {ad})"},
                                    status_code=403)
        if yol != "/api/saglik":
            bekle = sinir.bekle(kullanici.ad if kullanici else f"ip:{ip}",
                                yukleme=request.method == "POST" and yol == "/api/calls")
            if bekle:
                return JSONResponse({"detail": f"çok fazla istek; {bekle:.0f} sn sonra yeniden dene"},
                                    status_code=429, headers={"Retry-After": str(max(1, int(bekle + 0.5)))})
        jeton = aktif_kullanici.set(kullanici.ad if kullanici else None)
        t0 = time.perf_counter()
        try:
            yanit = await call_next(request)
        finally:
            aktif_kullanici.reset(jeton)
        sayac.ekle(request.method, yol, yanit.status_code, time.perf_counter() - t0)
        if request.method not in ("GET", "HEAD"):
            await run_in_threadpool(_gecmise_yaz, {**kayit, "kullanici": kullanici.ad if kullanici else None,
                                                   "rol": kullanici.rol if kullanici else None,
                                                   "durum_kodu": yanit.status_code})
        if surumlu:
            yanit.headers["API-Version"] = "1"
        return yanit

    # CORS en dışta olsun (en son eklenen en dıştadır): 401 cevapları da tarayıcıya okunabilir gelsin
    app.add_middleware(CORSMiddleware, allow_origins=a.cors, allow_methods=["*"], allow_headers=["*"])
    app.state.ayarlar, app.state.oturum, app.state.kuyruk, app.state.isleyici = a, Oturum, kuyruk, isleyici

    def _turler(s) -> set[str]:
        return set(YERLESIK) | set(s.scalars(select(FlagTuruKaydi.kod)))

    def _cagri(s, cagri_id: str) -> Cagri:
        c = s.get(Cagri, cagri_id)
        if c is None:
            raise HTTPException(404, "çağrı bulunamadı")
        return c

    def _flag_sayilari(s, cagri_ids: list[str]) -> dict[str, dict[str, int]]:
        sonuc: dict[str, dict[str, int]] = {i: {} for i in cagri_ids}
        if cagri_ids:
            for cid, tur, n in s.execute(select(Flag.cagri_id, Flag.tur, func.count())
                                         .where(Flag.cagri_id.in_(cagri_ids)).group_by(Flag.cagri_id, Flag.tur)):
                sonuc[cid][tur] = n
        return sonuc

    @app.post("/api/calls", status_code=202)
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
        sha = ozet.hexdigest()
        with Oturum() as s:
            # aynı dosya AYNI STT modeliyle işlendiyse yeniden işleme; model değiştiyse (mihu → whisper, turbo → whisper-tel) yeni
            # analiz açılır, eskisi (ve üzerindeki inceleme/düzeltmeler) olduğu gibi kalır
            adaylar = s.scalars(select(Cagri).where(Cagri.sha256 == sha, Cagri.durum != "hata")
                                .order_by(Cagri.id.desc())).all()
            eski = next((c for c in adaylar if ayni_stt(c.stt_motoru)), None)
            if eski is not None:
                Path(gecici.name).unlink(missing_ok=True)
                is_ = s.scalars(select(Is).where(Is.cagri_id == eski.id).order_by(Is.olusturma.desc())).first()
                return {"cagri_id": eski.id, "is_id": is_.id if is_ else None, "durum": eski.durum, "tekrar": True}
            hedef = a.depo / f"{sha}{uz}"
            if hedef.exists():  # aynı ses başka motorla işlenmişti: dosya zaten depoda
                Path(gecici.name).unlink(missing_ok=True)
            else:
                shutil.move(gecici.name, hedef)
            c = Cagri(dosya_adi=Path(dosya.filename).name[:255], sha256=sha, yol=str(hedef), ek_bilgi=ek)
            s.add(c)
            s.flush()
            is_ = Is(cagri_id=c.id, oncelik=oncelik)
            s.add(is_)
            s.commit()
            cagri_id, is_id = c.id, is_.id
        kuyruk.ekle(is_id, oncelik)
        return {"cagri_id": cagri_id, "is_id": is_id, "durum": "sirada", "tekrar": False}

    @app.get("/api/calls")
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
            return {"toplam": toplam, "sayfa": sayfa, "cagrilar": [_cagri_ozet(c, sayilar[c.id]) for c in liste]}

    @app.get("/api/calls/{cagri_id}")
    def cagri(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            is_ = s.scalars(select(Is).where(Is.cagri_id == c.id).order_by(Is.olusturma.desc())).first()
            d = _cagri_ozet(c, _flag_sayilari(s, [c.id])[c.id])
            d["is"] = None if is_ is None else {"id": is_.id, "durum": is_.durum, "deneme": is_.deneme,
                                               "hata": is_.hata, "sureler": is_.sureler,
                                               "oncelik": is_.oncelik or "normal"}
            return d

    @app.get("/api/calls/{cagri_id}/transcript")
    def transkript(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            return {"dosya": c.dosya_adi, "sure": c.sure or 0, "stt_motoru": c.stt_motoru,
                    "ses_var": Path(c.yol).exists(),
                    "model_surumu": c.model_surumu,
                    "siralar": [{"no": x.no, "konusmaci": x.konusmaci, "kanal": x.kanal, "bas": x.bas,
                                 "bit": x.bit, "kelimeler": x.kelimeler} for x in c.siralar],
                    "duzeltmeler": [{"karar": i.karar, "sira_no": i.sira_no, "kelime_bas": i.kelime_bas,
                                     "kelime_bit": i.kelime_bit, "dogru_tur": i.dogru_tur}
                                    for i in s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)
                                                       .order_by(Inceleme.id))]}

    @app.post("/api/calls/{cagri_id}/rolleri-degistir")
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

    @app.post("/api/calls/{cagri_id}/satir")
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

    @app.post("/api/calls/{cagri_id}/duzelt")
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

    @app.get("/api/calls/{cagri_id}/flags")
    def flagler(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            return [{"id": f.id, "tur": f.tur, "metin": f.metin, "sira_no": f.sira_no, "kelime_bas": f.kelime_bas,
                     "kelime_bit": f.kelime_bit, "bas": f.bas, "bit": f.bit, "konusmaci": f.konusmaci,
                     "model_surumu": f.model_surumu, "guven": f.guven, "alt_kategori": f.alt_kategori}
                    for f in c.flagler]

    @app.get("/api/calls/{cagri_id}/audio")
    def ses_dosyasi(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if not Path(c.yol).exists():
                raise HTTPException(410, "ses dosyası saklanmıyor (SES_SAKLA=hayir) ya da saklama süresi dolmuş")
            return FileResponse(c.yol, filename=c.dosya_adi)

    @app.delete("/api/calls/{cagri_id}")
    def cagri_silme(cagri_id: str):
        """KVKK silme talebi: ses, metin, flag ve incelemeler kalıcı olarak silinir."""
        with Oturum() as s:
            cagri_sil(s, _cagri(s, cagri_id))
            s.commit()
        return {"silindi": cagri_id}

    @app.post("/api/bakim/temizle")
    def bakim_temizle():
        """Saklama süresi dolanları şimdi sil (normalde her 6 saatte bir kendiliğinden çalışır)."""
        return {**temizle(a, Oturum), "ses_saklama_gun": a.ses_saklama_gun, "metin_saklama_gun": a.metin_saklama_gun}

    @app.post("/api/calls/{cagri_id}/flagle")
    def yeniden_flagle(cagri_id: str):
        with Oturum() as s:
            c = _cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
        return flagleyici().yeniden_flagle(cagri_id)

    @app.post("/api/flagle")
    def hepsini_flagle(hepsi: bool = Query(False, description="true: sürümü aynı olanlar da")):
        f = flagleyici()
        with Oturum() as s:
            q = select(Cagri.id).where(Cagri.durum == "bitti")
            if not hepsi:
                q = q.where((Cagri.model_surumu != f.flag.surum) | Cagri.model_surumu.is_(None))
            idler = list(s.scalars(q))
        sonuc = [f.yeniden_flagle(i) for i in idler]
        return {"model": f.flag.surum, "cagri": len(sonuc), "eklenen": sum(x["eklenen"] for x in sonuc),
                "kalkan": sum(x["kalkan"] for x in sonuc)}

    @app.get("/api/jobs/{is_id}")
    def is_durumu(is_id: str):
        with Oturum() as s:
            is_ = s.get(Is, is_id)
            if is_ is None:
                raise HTTPException(404, "iş bulunamadı")
            return {"id": is_.id, "cagri_id": is_.cagri_id, "durum": is_.durum, "deneme": is_.deneme,
                    "hata": is_.hata, "sureler": is_.sureler}

    @app.post("/api/reviews", status_code=201)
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

    @app.get("/api/ara")
    def flag_ara(tur: list[str] = Query(default=[], description="SIKAYET / IPTAL / KUFUR / IADE (birden çok olabilir)"),
                 q: str | None = Query(None, description="flag'li sözde geçen metin (büyük/küçük harf duyarsız)"),
                 dosya: str | None = Query(None, description="dosya adında geçen metin"),
                 konusmaci: str | None = Query(None, description="MUSTERI / TEMSILCI"),
                 bas_tarih: str | None = Query(None, description="yükleme tarihi en erken (YYYY-AA-GG)"),
                 bit_tarih: str | None = Query(None, description="yükleme tarihi en geç (YYYY-AA-GG, dahil)"),
                 en_cok_guven: float | None = Query(None, ge=0, le=1,
                                                    description="yalnız modelin güveni bu değer ve altında olanlar"),
                 incelenmemis: bool = Query(False, description="henüz kimsenin doğru/yanlış demediği flag'ler"),
                 alt_kategori: list[str] = Query(default=[], description="konu: urun, gecikme, fiyat, abonelik, …"),
                 kaynak: str | None = Query(None, pattern="^(model|liste|sozluk|anlam)$",
                                            description="flag'i ne buldu: model, liste (kelime listesi), sozluk (küfür), "
                                                        "anlam (tanımdan, anlamdan bul)"),
                 sirala: str = Query("yeni", pattern="^(yeni|guven)$",
                                     description="yeni: en yeni çağrı önce; guven: en emin olunmayan önce"),
                 sayfa: int = Query(1, ge=1), boyut: int = Query(50, ge=1, le=500)):
        """Bütün çağrılarda flag arama: hangi çağrıda, hangi saniyede, kim, ne dedi. Sonuçlar en yeni çağrı önce;
        özet = süzgece uyan flag'lerin tür başına sayısı ve kaç ayrı çağrıda geçtiği."""
        from datetime import datetime, timedelta

        def tarih(x: str, ad: str) -> datetime:
            try:
                return datetime.fromisoformat(x)
            except ValueError:
                raise HTTPException(422, f"{ad} YYYY-AA-GG biçiminde olmalı") from None

        kosul = [Cagri.durum == "bitti"]
        turler = [t.upper() for t in tur if t]
        if turler:
            with Oturum() as s:
                if bad := [t for t in turler if t not in _turler(s)]:
                    raise HTTPException(422, f"bilinmeyen tür: {bad}")
        if turler:
            kosul.append(Flag.tur.in_(turler))
        if q:
            from .stt import tr_kucuk  # metin küçük harfle saklanır (STT çıktısı); İ/I için Türkçe küçültme

            kosul.append(Flag.metin.contains(tr_kucuk(q.strip())))
        if dosya:
            kosul.append(func.lower(Cagri.dosya_adi).contains(dosya.strip().lower()))
        if konusmaci:
            kosul.append(Flag.konusmaci == konusmaci.upper())
        if bas_tarih:
            kosul.append(Cagri.olusturma >= tarih(bas_tarih, "bas_tarih"))
        if bit_tarih:
            kosul.append(Cagri.olusturma < tarih(bit_tarih, "bit_tarih") + timedelta(days=1))
        if en_cok_guven is not None:
            kosul.append(Flag.guven <= en_cok_guven)
        if alt_kategori:
            kosul.append(Flag.alt_kategori.in_([x.lower() for x in alt_kategori if x]))
        if kaynak in ("liste", "sozluk", "anlam"):
            kosul.append(Flag.model_surumu == kaynak)
        elif kaynak == "model":
            kosul.append(Flag.model_surumu.not_in(["liste", "sozluk", "anlam"]))
        if incelenmemis:
            kosul.append(~Flag.id.in_(select(Inceleme.flag_id).where(Inceleme.flag_id.is_not(None))))
        with Oturum() as s:
            taban = select(Flag, Cagri).join(Cagri, Flag.cagri_id == Cagri.id).where(*kosul)
            toplam = s.scalar(select(func.count()).select_from(taban.subquery()))
            ozet = {t: n for t, n in s.execute(select(Flag.tur, func.count()).join(Cagri, Flag.cagri_id == Cagri.id)
                                                .where(*kosul).group_by(Flag.tur))}
            cagri_sayisi = s.scalar(select(func.count(func.distinct(Flag.cagri_id)))
                                    .join(Cagri, Flag.cagri_id == Cagri.id).where(*kosul))
            sira = ((Flag.guven.is_(None), Flag.guven, Cagri.olusturma.desc()) if sirala == "guven"
                    else (Cagri.olusturma.desc(), Flag.bas))
            satirlar = s.execute(taban.order_by(*sira)
                                 .offset((sayfa - 1) * boyut).limit(boyut)).all()
            # flag'in geçtiği cümlenin tamamı (flag metni cümlenin yalnız bir parçası olabilir: bağlam için)
            anahtar = {(f.cagri_id, f.sira_no) for f, _ in satirlar}
            cumle = {}
            if anahtar:
                for x in s.scalars(select(Sira).where(Sira.cagri_id.in_({c for c, _ in anahtar}))):
                    if (x.cagri_id, x.no) in anahtar:
                        cumle[(x.cagri_id, x.no)] = " ".join(k.get("metin", "") for k in (x.kelimeler or []))
            return {"toplam": toplam, "sayfa": sayfa, "ozet": ozet, "cagri_sayisi": cagri_sayisi,
                    "sonuclar": [{"flag_id": f.id, "cagri_id": c.id, "dosya": c.dosya_adi,
                                  "tarih": c.olusturma.isoformat(), "tur": f.tur, "metin": f.metin,
                                  "konusmaci": f.konusmaci, "bas": f.bas, "bit": f.bit, "sira_no": f.sira_no,
                                  "guven": f.guven, "kaynak": f.model_surumu if f.model_surumu in ("sozluk", "liste", "anlam") else "model",
                                  "alt_kategori": f.alt_kategori, "cumle": cumle.get((f.cagri_id, f.sira_no)),
                                  "ek_bilgi": c.ek_bilgi} for f, c in satirlar]}

    @app.get("/api/reports/summary")
    def ozet():
        with Oturum() as s:
            durumlar = dict(s.execute(select(Cagri.durum, func.count()).group_by(Cagri.durum)).all())
            flag_say = dict(s.execute(select(Flag.tur, func.count()).group_by(Flag.tur)).all())
            # incelenen flag'in türü: flag kaydından ya da (arayüz düzeltmesinde) incelemedeki "model_tur:" notundan
            karar: dict[tuple[str, str], int] = {}
            for i, ftur in s.execute(select(Inceleme, Flag.tur).outerjoin(Flag, Inceleme.flag_id == Flag.id)
                                     .where(Inceleme.karar.in_(["dogru", "yanlis", "tur_degisti"]))).all():
                tur = ftur or ((i.not_ or "").split("model_tur:", 1)[1].split()[0]
                               if "model_tur:" in (i.not_ or "") else None)
                if tur:
                    karar[(tur, i.karar)] = karar.get((tur, i.karar), 0) + 1
            eksik = dict(s.execute(select(Inceleme.dogru_tur, func.count()).where(Inceleme.karar == "eksik")
                                   .group_by(Inceleme.dogru_tur)).all())
            tur_ozet = {}
            for t in TURLER + tuple(sorted(set(flag_say) - set(TURLER))):  # özel türler de
                k = {kr: n for (tur, kr), n in karar.items() if tur == t}
                dogru, incelenen = k.get("dogru", 0), sum(k.values())
                tur_ozet[t] = {"flag": flag_say.get(t, 0), "incelenen": incelenen,
                               "kesinlik": round(dogru / incelenen, 3) if incelenen else None,
                               "model_kacirdi": eksik.get(t, 0)}
            konular: dict[str, dict[str, int]] = {}
            for tur, kat, n in s.execute(select(Flag.tur, Flag.alt_kategori, func.count())
                                         .where(Flag.alt_kategori.is_not(None)).group_by(Flag.tur, Flag.alt_kategori)):
                konular.setdefault(tur, {})[kat] = n
            return {"cagrilar": durumlar, "turler": tur_ozet, "alt_kategoriler": konular}

    # -------------------------------------------------------------- kelime listeleri ve özel flag türleri
    # Model yeniden eğitilmeden şirketin kendi kelimeleriyle flag eklemesi/kaldırması (flagapi/listeler.py).
    # Okuma herkese açık; yazma yalnız yönetici (yetki.py: kalite rolü bu uçlara yazamaz).
    @app.get("/api/flag-turleri")
    def flag_turleri():
        return tur_listesi(Oturum)

    @app.post("/api/flag-turleri", status_code=201)
    def flag_turu_ekle(istek: TurIstegi):
        with Oturum() as s:
            var = _turler(s)
            kod, n = tur_kodu(istek.ad), 2
            while kod in var:
                kod, n = f"{tur_kodu(istek.ad)[:13]}_{n}", n + 1
            s.add(FlagTuruKaydi(kod=kod, ad=istek.ad.strip(), renk=istek.renk, kimde=istek.kimde,
                                tanim=(istek.tanim or "").strip() or None, ipucu=ipucu_yaz(istek.ipucu),
                                anlam_esik=istek.anlam_esik,
                                olusturan=aktif_kullanici.get()))
            s.commit()
        return next(t for t in tur_listesi(Oturum) if t["kod"] == kod)

    @app.patch("/api/flag-turleri/{kod}")
    def flag_turu_guncelle(kod: str, istek: TurGuncelleme):
        if kod in YERLESIK:
            raise HTTPException(422, "yerleşik türler (modelden) değiştirilemez; yalnız listelerine ifade eklenir")
        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "tür bulunamadı")
            for alan in ("ad", "renk", "kimde", "aktif"):
                deger = getattr(istek, alan)
                if deger is not None:
                    setattr(t, alan, deger.strip() if alan == "ad" else deger)
            if istek.tanim is not None:
                t.tanim = istek.tanim.strip() or None
            if istek.ipucu is not None:
                t.ipucu = ipucu_yaz(istek.ipucu)
            if istek.anlam_esik is not None:
                t.anlam_esik = istek.anlam_esik or None  # 0 → genel eşik
            s.commit()
        return next(t for t in tur_listesi(Oturum) if t["kod"] == kod)

    @app.delete("/api/flag-turleri/{kod}")
    def flag_turu_sil(kod: str):
        """Türü ve listelerini siler. Var olan çağrılardaki flag'leri "Eski çağrılara uygula" ile kalkar."""
        if kod in YERLESIK:
            raise HTTPException(422, "yerleşik türler silinemez")
        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "tür bulunamadı")
            s.execute(delete(ListeIfadesi).where(ListeIfadesi.tur == kod))
            s.delete(t)
            s.commit()
        return {"silindi": kod}

    @app.get("/api/listeler")
    def listeler(tur: str | None = None):
        with Oturum() as s:
            q = select(ListeIfadesi).order_by(ListeIfadesi.tur, ListeIfadesi.tip, ListeIfadesi.yazilis)
            if tur:
                q = q.where(ListeIfadesi.tur == tur)
            return [{"id": x.id, "tur": x.tur, "tip": x.tip, "ifade": x.yazilis, "ekleyen": x.ekleyen,
                     "zaman": x.zaman.isoformat()} for x in s.scalars(q)]

    @app.post("/api/listeler", status_code=201)
    def liste_ekle(istek: IfadeIstegi):
        normal = ifade_normal(istek.ifade)
        if len(normal) < 2:
            raise HTTPException(422, "ifade en az 2 harf olmalı")
        if len(normal.split()) > 8:
            raise HTTPException(422, "ifade en çok 8 kelime olabilir")
        with Oturum() as s:
            if istek.tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.tur}")
            if s.scalar(select(ListeIfadesi.id).where(ListeIfadesi.tur == istek.tur, ListeIfadesi.tip == istek.tip,
                                                       ListeIfadesi.ifade == normal)):
                raise HTTPException(409, "bu ifade listede zaten var")
            x = ListeIfadesi(tur=istek.tur, tip=istek.tip, ifade=normal, yazilis=" ".join(istek.ifade.split()),
                             ekleyen=aktif_kullanici.get())
            s.add(x)
            s.commit()
            return {"id": x.id, "tur": x.tur, "tip": x.tip, "ifade": x.yazilis, "ekleyen": x.ekleyen,
                    "zaman": x.zaman.isoformat()}

    @app.get("/api/flag-turleri/{kod}/ipucu-oner")
    def ipucu_onerisi(kod: str):
        """Türün kelime listesinden (ve tanımından) ipucu önerisi: "isim kökleri + fiil kökleri" (düzeltilebilir)."""
        from .listeler import ipucu_oner

        with Oturum() as s:
            t = s.get(FlagTuruKaydi, kod)
            if t is None:
                raise HTTPException(404, "özel tür yok")
            ifadeler = [x.yazilis or x.ifade for x in s.scalars(
                select(ListeIfadesi).where(ListeIfadesi.tur == kod, ListeIfadesi.tip == "ara"))]
            tanim = t.tanim
        return {"oneri": ipucu_oner(ifadeler, tanim), "ifade_sayisi": len(ifadeler)}

    @app.post("/api/anlam/onizle")
    def anlam_onizle(istek: AnlamOnizleIstegi):
        """Kaydetmeden önce anlamdan bul denemesi: son çağrıların cümlelerinde (türün arandığı konuşmacıda,
        ipucuna uyanlarda) modeli çalıştırır; eşiği geçen cümleler, eşik altında kalan yakınlar ve eşik dağılımı."""
        from .listeler import _aranir, ipucu_bul, ipucu_coz, katman_yukle

        bulucu = flagleyici().anlam
        if not bulucu.acik:
            raise HTTPException(409, "anlamdan bul kapalı: sunucuda ANLAM_MODELI ayarlı değil (README)")
        kimde = istek.kimde or (tur_kimde(Oturum, istek.tur) if istek.tur else None) or "MUSTERI"
        gruplar = ipucu_coz(istek.ipucu)
        katman = katman_yukle(Oturum)
        esik = istek.esik or (katman.esik.get(istek.tur) if istek.tur else None) or bulucu.esik
        adaylar, sayac = [], {"cumle": 0, "ipucu": 0, "haric": 0}
        with Oturum() as s:
            son = (select(Cagri.id).where(Cagri.durum == "bitti").order_by(Cagri.olusturma.desc())
                   .limit(istek.en_cok_cagri).subquery())
            taranan = s.scalar(select(func.count()).select_from(son))
            q = (select(Sira.cagri_id, Cagri.dosya_adi, Sira.konusmaci, Sira.kelimeler).join(Cagri, Cagri.id == Sira.cagri_id)
                 .where(Sira.cagri_id.in_(select(son.c.id))).order_by(Cagri.olusturma.desc(), Sira.no))
            for cagri_id, dosya, konusmaci, kelimeler in s.execute(q):
                if not kelimeler or not _aranir(kimde, konusmaci):
                    continue
                sayac["cumle"] += 1
                metin = [k["metin"] for k in kelimeler]
                odak = ipucu_bul(gruplar, metin) if gruplar else []
                if gruplar and not odak:
                    continue
                sayac["ipucu"] += 1
                if istek.tur and katman.haric_var(istek.tur, metin):
                    sayac["haric"] += 1
                    continue
                if len(adaylar) < istek.en_cok_cumle:
                    adaylar.append({"cagri_id": cagri_id, "dosya": dosya, "konusmaci": konusmaci,
                                    "saniye": kelimeler[odak[0] if odak else 0].get("bas"), "cumle": " ".join(metin),
                                    "odak": odak})
        puan = bulucu.puanlar([a["cumle"] for a in adaylar], {"T": istek.tanim.strip()}) if adaylar else []
        for a, p in zip(adaylar, puan):
            a["olasilik"] = p.get("T", 0.0)
        bulunan = [a for a in adaylar if a["olasilik"] >= esik]
        yakin = sorted([a for a in adaylar if esik - 0.15 <= a["olasilik"] < esik], key=lambda a: -a["olasilik"])
        esikler = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]
        return {"taranan_cagri": taranan, "taranan_cumle": sayac["cumle"], "ipucuna_uyan": sayac["ipucu"],
                "haric": sayac["haric"], "puanlanan": len(adaylar),
                "kesildi": sayac["ipucu"] - sayac["haric"] > len(adaylar), "esik": esik,
                "bulunan": len(bulunan), "cagri": len({a["cagri_id"] for a in bulunan}),
                "dagilim": {str(e): sum(a["olasilik"] >= e for a in adaylar) for e in esikler},
                "ornekler": [{**a, "bulunur": True} for a in sorted(bulunan, key=lambda a: -a["olasilik"])[:istek.ornek]]
                + [{**a, "bulunur": False} for a in yakin[:max(5, istek.ornek // 4)]]}

    @app.get("/api/listeler/onizle")
    def liste_onizle(tur: str = Query(pattern=TUR_KALIBI), ifade: str = Query(min_length=2, max_length=200),
                     en_cok_cagri: int = Query(1000, ge=1, le=20000)):
        """Eklemeden önce: ifade son çağrılarda (türün arandığı konuşmacıda) kaç yerde geçiyor, örnek cümleler."""
        kimde = tur_kimde(Oturum, tur)
        if kimde is None:
            raise HTTPException(422, f"bilinmeyen flag türü: {tur}")
        normal = ifade_normal(ifade)
        if len(normal) < 2:
            raise HTTPException(422, "ifade en az 2 harf olmalı")
        x = tara(Oturum, kimde, [tuple(normal.split())], en_cok_cagri, ornek=6)
        return {"taranan_cagri": x["taranan_cagri"], "eslesme": x["eslesme"][0], "cagri": x["cagri"][0],
                "ornekler": x["ornekler"]}

    @app.get("/api/listeler/sayilar")
    def liste_sayilari(tur: str = Query(pattern=TUR_KALIBI), en_cok_cagri: int = Query(1000, ge=1, le=20000)):
        """Türün her ifadesi son çağrılarda kaç yerde / kaç çağrıda geçiyor (arayüzde ifade etiketindeki sayı)."""
        kimde = tur_kimde(Oturum, tur)
        if kimde is None:
            raise HTTPException(422, f"bilinmeyen flag türü: {tur}")
        with Oturum() as s:
            kayitlar = list(s.scalars(select(ListeIfadesi).where(ListeIfadesi.tur == tur)))
        out = {}
        for tip in ("ara", "haric"):
            liste = [x for x in kayitlar if x.tip == tip]
            if liste:
                t = tara(Oturum, kimde, [tuple(x.ifade.split()) for x in liste], en_cok_cagri)
                out.update({str(x.id): {"eslesme": e, "cagri": c} for x, e, c in zip(liste, t["eslesme"], t["cagri"])})
        return {"taranan_cagri": t["taranan_cagri"] if kayitlar else 0, "ifadeler": out}

    @app.post("/api/listeler/toplu", status_code=201)
    def liste_toplu_ekle(istek: TopluIfadeIstegi):
        """Çok ifadeyi tek seferde ekler; var olan, çok kısa ya da çok uzun ifadeler atlanır (hata vermez)."""
        parcalar = [" ".join(p.split()) for p in re.split(r"[\n\r,;]+", istek.metin)]
        with Oturum() as s:
            if istek.tur not in _turler(s):
                raise HTTPException(422, f"bilinmeyen flag türü: {istek.tur}")
            var = set(s.scalars(select(ListeIfadesi.ifade).where(ListeIfadesi.tur == istek.tur,
                                                                 ListeIfadesi.tip == istek.tip)))
            eklenen, zaten, gecersiz = [], 0, []
            for p in parcalar:
                if not p:
                    continue
                normal = ifade_normal(p)
                if len(normal) < 2 or len(normal.split()) > 8 or len(p) > 200:
                    gecersiz.append(p[:60])
                    continue
                if normal in var:
                    zaten += 1
                    continue
                var.add(normal)
                s.add(ListeIfadesi(tur=istek.tur, tip=istek.tip, ifade=normal, yazilis=p,
                                   ekleyen=aktif_kullanici.get()))
                eklenen.append(p)
            if len(eklenen) > 5000:
                raise HTTPException(422, "tek seferde en çok 5000 ifade")
            s.commit()
        return {"eklenen": len(eklenen), "zaten_var": zaten, "gecersiz": gecersiz[:20], "gecersiz_sayi": len(gecersiz)}

    @app.delete("/api/listeler/{ifade_id}")
    def liste_sil(ifade_id: int):
        with Oturum() as s:
            x = s.get(ListeIfadesi, ifade_id)
            if x is None:
                raise HTTPException(404, "ifade bulunamadı")
            s.delete(x)
            s.commit()
        return {"silindi": ifade_id}

    uygulama: dict = {"durum": "hic"}  # listeleri eski çağrılara uygulama işinin durumu (arka planda)
    uygulama_kilidi = threading.Lock()

    @app.post("/api/listeler/uygula", status_code=202)
    def listeleri_uygula():
        """Güncel listeleri (ve modeli) bitmiş çağrılara yeniden uygular, arka planda. İnsan incelemesi/düzeltmesi
        olan çağrılara dokunulmaz (toplu yeniden flagleme incelenmiş çağrıyı değiştirmez). Durum: GET aynı yol."""
        with uygulama_kilidi:
            if uygulama.get("durum") == "calisiyor":
                raise HTTPException(409, "uygulama zaten sürüyor")
            with Oturum() as s:
                incelenmis = set(s.scalars(select(Inceleme.cagri_id).distinct()))
                bitmis = s.execute(select(Cagri.id, Cagri.dosya_adi).where(Cagri.durum == "bitti")
                                   .order_by(Cagri.olusturma.desc())).all()
            idler = [i for i, _ in bitmis if i not in incelenmis]
            atlanan = [{"cagri_id": i, "dosya": d} for i, d in bitmis if i in incelenmis]
            uygulama.clear()
            uygulama.update(durum="calisiyor", toplam=len(idler), yapilan=0, eklenen=0, kalkan=0, hata=0,
                            atlanan_incelenmis=len(atlanan), atlananlar=atlanan[:500],
                            baslangic=simdi().isoformat(), baslatan=aktif_kullanici.get())

        def calis():
            try:
                f = flagleyici()
                for i in idler:
                    try:
                        x = f.yeniden_flagle(i)
                        uygulama["eklenen"] += x["eklenen"]
                        uygulama["kalkan"] += x["kalkan"]
                    except Exception:  # noqa: BLE001 — bir çağrı hatası diğerlerini durdurmasın
                        log.exception("listeler uygulanamadı: %s", i)
                        uygulama["hata"] += 1
                    uygulama["yapilan"] += 1
                uygulama["durum"] = "bitti"
            except Exception as e:  # noqa: BLE001
                log.exception("listeleri uygulama durdu")
                uygulama.update(durum="hata", mesaj=f"{type(e).__name__}: {e}"[:300])
            uygulama["bitis"] = simdi().isoformat()

        threading.Thread(target=calis, name="liste-uygula", daemon=True).start()
        return dict(uygulama)

    @app.get("/api/listeler/uygula")
    def listeleri_uygulama_durumu():
        return dict(uygulama)

    # -------------------------------------------------------------- Veri İnceleme dosyaları
    def _veri_yolu(ad: str) -> Path:
        if not _DOSYA_ADI.match(ad) or ad.startswith("."):
            raise HTTPException(400, "geçersiz dosya adı")
        return a.veri_dir / ad

    def _kontrollu_adi(ad: str) -> str:
        kok = ad.removesuffix(".jsonl")
        return ad if kok.endswith("_kontrollu") else f"{kok}_kontrollu.jsonl"

    def _oku(yol: Path) -> list[dict]:
        with yol.open(encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    @app.get("/api/veri")
    def veri_listesi():
        if not a.veri_dir.exists():
            return {"klasor": str(a.veri_dir), "dosyalar": []}
        dosyalar = []
        for yol in sorted(a.veri_dir.glob("*.jsonl")):
            if yol.stem.endswith("_kontrollu") or yol.stem.startswith("sorunlu"):
                continue  # kontrollü kopyalar ana dosyanın içinde gösterilir; sorunlu.jsonl BILOU değil
            kontrollu = a.veri_dir / _kontrollu_adi(yol.name)
            k = {}
            if kontrollu.exists():
                satirlar = _oku(kontrollu)
                k = {"kontrol_edilen": sum(1 for x in satirlar if x.get("kontrol")),
                     "duzeltilen": sum(1 for x in satirlar if x.get("kontrol") and x.get("duzeltildi")),
                     "son_kayit": kontrollu.stat().st_mtime}
            with yol.open(encoding="utf-8") as f:
                satir = sum(1 for l in f if l.strip())
            dosyalar.append({"ad": yol.name, "satir": satir, "kontrollu": k or None})
        return {"klasor": str(a.veri_dir), "dosyalar": dosyalar}

    @app.get("/api/veri/{ad}")
    def veri_ac(ad: str):
        yol = _veri_yolu(ad)
        if not yol.exists():
            raise HTTPException(404, f"{ad} yok ({a.veri_dir})")
        kontrollu = a.veri_dir / _kontrollu_adi(ad)
        if kontrollu.exists() and kontrollu != yol:
            # kaldığı yerden: kontrollü kopya + ilk hâlinin etiketleri (neyin düzeltildiğini saymak için)
            ilk = {x["id"]: x["etiketler"] for x in _oku(yol)}
            satirlar = _oku(kontrollu)
            for x in satirlar:
                x.setdefault("ilk_etiketler", ilk.get(x["id"], x["etiketler"]))
            return {"ad": ad, "kaynak": kontrollu.name, "satirlar": satirlar}
        return {"ad": ad, "kaynak": ad, "satirlar": _oku(yol)}

    @app.put("/api/veri/{ad}")
    def veri_kaydet(ad: str, kayit: VeriKaydi):
        yol = _veri_yolu(ad)
        if not yol.exists():
            raise HTTPException(404, f"{ad} yok")
        for i, x in enumerate(kayit.satirlar, 1):
            tok, et = x.get("tokenler"), x.get("etiketler")
            if not isinstance(x.get("id"), str) or not isinstance(tok, list) or not isinstance(et, list) or len(tok) != len(et):
                raise HTTPException(422, f"{i}. satır geçersiz (id, tokenler, etiketler aynı uzunlukta olmalı)")
            if bad := set(et) - ETIKET_SETI:
                raise HTTPException(422, f"{i}. satırda bilinmeyen etiket: {sorted(bad)}")
        hedef = a.veri_dir / _kontrollu_adi(ad)
        gecici = hedef.with_suffix(".jsonl.tmp")
        with gecici.open("w", encoding="utf-8") as f:   # önce geçici dosya, sonra tek adımda değiştir:
            for x in kayit.satirlar:                     # yazma yarıda kesilirse eski kayıt bozulmaz
                x = {k: v for k, v in x.items() if k != "ilk_etiketler"}
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        os.replace(gecici, hedef)
        return {"kaydedildi": str(hedef), "ad": hedef.name, "satir": len(kayit.satirlar),
                "kontrol_edilen": sum(1 for x in kayit.satirlar if x.get("kontrol"))}

    @app.get("/api/metrics")
    def metrikler():
        """Prometheus metin biçimi: çağrı/flag sayıları, kuyruk, canlı işçi, analiz süresi, HTTP istekleri."""
        from fastapi.responses import PlainTextResponse

        with Oturum() as s:
            cagri = dict(s.execute(select(Cagri.durum, func.count()).group_by(Cagri.durum)).all())
            flag = dict(s.execute(select(Flag.tur, func.count()).group_by(Flag.tur)).all())
            son = s.scalars(select(Is.sureler).where(Is.durum == "bitti").order_by(Is.bitis.desc()).limit(100)).all()
        sureler = [x.get("toplam_sn") for x in son if x and x.get("toplam_sn") is not None]
        rtf = [x.get("rtf") for x in son if x and x.get("rtf") is not None]
        db = {"cagri": cagri, "flag": flag, "analiz": {"n": len(sureler), "sure_toplam": sum(sureler),
                                                     "rtf_ort": round(sum(rtf) / len(rtf), 4) if rtf else None}}
        return PlainTextResponse(metrik_metni(sayac, kuyruk.durum(), db), media_type="text/plain; version=0.0.4")

    @app.get("/api/islem-gecmisi")
    def islem_gecmisi(kullanici: str | None = None, cagri_id: str | None = None,
                      sayfa: int = Query(1, ge=1), boyut: int = Query(100, ge=1, le=500)):
        """Audit log (yalnız yönetici): değiştirme istekleri ve reddedilen girişler, en yeni önce."""
        with Oturum() as s:
            q = select(IslemGecmisi)
            if kullanici:
                q = q.where(IslemGecmisi.kullanici == kullanici)
            if cagri_id:
                q = q.where(IslemGecmisi.cagri_id == cagri_id)
            toplam = s.scalar(select(func.count()).select_from(q.subquery()))
            satirlar = s.scalars(q.order_by(IslemGecmisi.id.desc()).offset((sayfa - 1) * boyut).limit(boyut)).all()
            return {"toplam": toplam, "sayfa": sayfa,
                    "kayitlar": [{"zaman": x.zaman.isoformat(), "kullanici": x.kullanici, "rol": x.rol,
                                  "yontem": x.yontem, "yol": x.yol, "durum_kodu": x.durum_kodu, "ip": x.ip,
                                  "cagri_id": x.cagri_id} for x in satirlar]}

    @app.get("/api/saglik")
    def saglik():
        with Oturum() as s:
            s.execute(text("SELECT 1"))
            son = None if isleyici is not None else s.scalars(
                select(Cagri).where(Cagri.durum == "bitti").order_by(Cagri.bitis.desc())).first()
        d = {"durum": "ok", "kuyruk": kuyruk.durum(),
             "kimlik": "anahtar" if kullanicilar else "kapali", "api_surumu": "v1",
             "esikler": {"dusuk_guven": a.dusuk_guven, "stt_dusuk_guven": a.stt_dusuk_guven},
             "anlam": (isleyici.anlam.acik if isleyici is not None else bool(a.anlam_modeli))}
        if isleyici is not None:
            d |= {"stt_motoru": isleyici.stt.ad, "model_surumu": isleyici.flag.surum}
        else:  # Redis modu: modeller işçide; ayarı ve son biten analizin gerçekten kullandığı modelleri göster
            d["ayar"] = {"stt_motoru": a.stt, "whisper_model": Path(a.whisper_model).name if a.whisper_model else None,
                         "flag_modeli": "+".join(Path(x).name for x in a.flag_model_dir.split("+"))}
            if son is not None:
                d["son_analiz"] = {"stt_motoru": son.stt_motoru, "model_surumu": son.model_surumu}
        return d

    return app


def __getattr__(ad: str):
    """`uvicorn flagapi.api:app` için: uygulama ilk erişimde kurulur (testler içe aktarırken kurulmaz)."""
    if ad == "app":
        global app
        app = uygulama_kur()
        return app
    raise AttributeError(ad)
