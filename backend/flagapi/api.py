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
  GET  /api/gorevler/{id}            arka plan görevi (yeniden flag'leme, listeleri uygulama, anlam önizleme)
Her uç /api/v1/... önekiyle de çağrılabilir (sürümlü adres; cevapta API-Version: 1). Kimlik, roller ve istek
sınırı: flagapi/yetki.py.
  GET  /api/veri                     data/bilou'daki etiketli veri dosyaları (Veri İnceleme)
  GET  /api/veri/{ad}                dosyanın satırları (kontrollü kopyası varsa o: kaldığın yerden)
  PUT  /api/veri/{ad}                incelenmiş satırları data/bilou/<ad>_kontrollu.jsonl olarak kaydet

Yapı: uçlar flagapi/rotalar/ altında alanlara bölünmüştür; bu dosya yalnız uygulamayı kurar (ayarlar, kuyruk,
kimlik/yetki/istek sınırı ara katmanı, yaşam döngüsü). API hiçbir modeli çalıştırmaz (Redis modunda yüklemez de):
çağrı analizi ve ağır işler kuyruğa gider, işçide çalışır (isci.py, gorevler.py).
"""
from __future__ import annotations

import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .ayarlar import Ayarlar
from .db import Gorev, Is, IslemGecmisi, baglan
from .flag import FlagMotoru, flag_motoru_kur
from .gorevler import Gorevci
from .isleme import Isleyici
from .kuyruk import RedisKuyruk, ThreadKuyruk
from .olcum import IstekSayaci
from .rotalar import Baglam, arama, cagrilar, duzeltmeler, listeler, sistem, veri
from .saklama import zamanlayici_baslat
from .stt import Stt, stt_kur
from .yetki import IstekSiniri, aktif_kullanici, bul, izinli, kullanici_listesi

log = logging.getLogger(__name__)


class SorguGizle(logging.Filter):
    """Uvicorn erişim logundan adresin sorgu kısmını (?q=...) atar: Flag Arama'ya yazılan kelime/ad loga düşmesin
    (KVKK). Yol, yöntem ve durum kodu kalır."""

    def filter(self, kayit: logging.LogRecord) -> bool:
        a = kayit.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str) and "?" in a[2]:
            kayit.args = (*a[:2], a[2].split("?", 1)[0], *a[3:])
        return True


def erisim_logunu_gizle() -> None:
    lg = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SorguGizle) for f in lg.filters):
        lg.addFilter(SorguGizle())


def uygulama_kur(ayarlar: Ayarlar | None = None, stt: Stt | None = None, flag: FlagMotoru | None = None,
                 kuyruk=None) -> FastAPI:
    a = ayarlar or Ayarlar()
    erisim_logunu_gizle()
    a.depo.mkdir(parents=True, exist_ok=True)
    if a.db_url.startswith("sqlite:///"):
        Path(a.db_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    _, Oturum = baglan(a.db_url)

    if kuyruk is None:
        if a.redis_url:
            import redis

            kuyruk = RedisKuyruk(redis.Redis.from_url(a.redis_url))
        else:
            kuyruk = ThreadKuyruk(a.isci_sayisi, a.max_deneme, a.yeniden_bekleme_sn)
    isleyici = None
    if isinstance(kuyruk, ThreadKuyruk):  # yerel mod: işçi bu süreçteki iş parçacıklarıdır, modeller burada yüklenir
        isleyici = Isleyici(a, Oturum, stt or stt_kur(a.stt, a.mihu_dir, a.stt_is_parcacigi, a.whisper_model, a.whisper_cihaz,
                                                        a.whisper_is_parcacigi, a.whisper_isin, a.whisper_ipucu),
                            flag or flag_motoru_kur(a.flag_model_dir, a.flag_onnx))
        gorevci = Gorevci(isleyici, kuyruk)  # iki aşamalı: ses → metin, sonra flag (Redis modundaki işçiyle aynı akış)
        kuyruk.bagla(gorevci.isle, gorevci.birak)

    @asynccontextmanager
    async def yasam(_app):
        if isinstance(kuyruk, ThreadKuyruk):  # kapanışta yarım kalan işleri ve görevleri yeniden kuyruğa al
            with Oturum() as s:
                for is_id, oncelik in s.execute(select(Is.id, Is.oncelik)
                                                .where(Is.durum.in_(("sirada", "isleniyor", "flag_sirada")))):
                    kuyruk.ekle(is_id, oncelik or "normal")
                for (gid,) in s.execute(select(Gorev.id).where(Gorev.durum.in_(("sirada", "calisiyor")))):
                    kuyruk.ekle("g:" + gid)
        dur = zamanlayici_baslat(a, Oturum)  # süreler Ayarlar sayfasından sonradan açılabilir; 0 = o veri süresiz
        if isleyici is not None:
            isleyici.anlam_isit()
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

    b = Baglam(a=a, Oturum=Oturum, kuyruk=kuyruk, isleyici=isleyici, sayac=sayac, kullanicilar=kullanicilar)
    for modul in (cagrilar, duzeltmeler, arama, listeler, veri, sistem):
        app.include_router(modul.kur(b))
    return app


def __getattr__(ad: str):
    """`uvicorn flagapi.api:app` için: uygulama ilk erişimde kurulur (testler içe aktarırken kurulmaz)."""
    if ad == "app":
        global app
        app = uygulama_kur()
        return app
    raise AttributeError(ad)
