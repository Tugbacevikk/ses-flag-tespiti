"""Kullanıcılar, roller, istek sınırı ve işlem geçmişi (audit log).

Roller (en yetkiliden):
  yonetici : her şey (silme, bakım, toplu yeniden flagleme, eğitim verisi, işlem geçmişi)
  kalite   : okuma + çağrı yükleme + inceleme/düzeltme (✓ ✗ Tür, eksik flag, satır böl/birleştir, konuşmacı,
             tek çağrıyı yeniden flagleme)
  rapor    : yalnız okuma (çağrılar, transkript, flag arama, raporlar)

Kullanıcılar KULLANICILAR ortam değişkeninde (ya da KULLANICILAR_DOSYA'da, satır satır):
    KULLANICILAR="ayse:sha256:9f86d0...:kalite;mehmet:sha256:...:rapor;admin:sha256:...:yonetici"
Anahtar düz yazılabilir ama özeti (sha256:<hex>) önerilir: .env sızsa da anahtar çıkmaz. Yeni kullanıcı:
    python -m flagapi.yetki yeni ayse kalite        (backend klasöründen; anahtarı ve KULLANICILAR satırını yazar)
Eski ayarlar çalışmaya devam eder: API_ANAHTARI → "api" (yonetici), OKUR_ANAHTARI → "okur" (rapor).
İstek: Authorization: Bearer <anahtar> ya da X-API-Key: <anahtar>.
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import re
import secrets
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass

ROLLER = ("yonetici", "kalite", "rapor")

# kalite rolünün yazabileceği uçlar (yöntem, yol kalıbı); diğer yazma uçları yalnız yönetici
KALITE_YAZMA = [
    ("POST", re.compile(r"^/api/calls$")),
    ("POST", re.compile(r"^/api/reviews$")),
    ("POST", re.compile(r"^/api/calls/[^/]+/(duzelt|satir|metin|rolleri-degistir|flagle)$")),
]

aktif_kullanici: contextvars.ContextVar[str | None] = contextvars.ContextVar("aktif_kullanici", default=None)


@dataclass(frozen=True)
class Kullanici:
    ad: str
    rol: str
    anahtar: str  # "sha256:<hex>" ya da düz anahtar

    def eslesir(self, verilen: str) -> bool:
        if self.anahtar.startswith("sha256:"):
            ozet = hashlib.sha256(verilen.encode()).hexdigest()
            return hmac.compare_digest(ozet, self.anahtar.removeprefix("sha256:").lower())
        return hmac.compare_digest(verilen.encode(), self.anahtar.encode())


def kullanicilari_oku(metin: str | None) -> list[Kullanici]:
    """"ad:anahtar:rol" kayıtları (; ya da satır sonuyla ayrılmış; # yorum). Anahtar "sha256:<hex>" olabilir."""
    out = []
    for parca in re.split(r"[;\n]", metin or ""):
        parca = parca.split("#", 1)[0].strip()
        if not parca:
            continue
        ad, _, kalan = parca.partition(":")
        anahtar, _, rol = kalan.rpartition(":")
        if not ad or not anahtar or rol not in ROLLER:
            raise ValueError(f"KULLANICILAR kaydı hatalı (ad:anahtar:rol, rol {'/'.join(ROLLER)}): {parca[:40]}")
        out.append(Kullanici(ad.strip(), rol, anahtar.strip()))
    return out


def kullanici_listesi(a) -> list[Kullanici]:
    liste = list(a.kullanicilar)
    if a.api_anahtari:
        liste.append(Kullanici("api", "yonetici", a.api_anahtari))
    if a.okur_anahtari:
        liste.append(Kullanici("okur", "rapor", a.okur_anahtari))
    return liste


def bul(kullanicilar: list[Kullanici], verilen: str) -> Kullanici | None:
    if not verilen:
        return None
    return next((k for k in kullanicilar if k.eslesir(verilen)), None)


def izinli(rol: str, yontem: str, yol: str) -> bool:
    if yontem in ("GET", "HEAD", "OPTIONS"):
        return yol not in ("/api/islem-gecmisi", "/api/kontrol") or rol == "yonetici"
    if rol == "yonetici":
        return True
    if rol == "kalite":
        return any(yontem == y and k.match(yol) for y, k in KALITE_YAZMA)
    return False


class IstekSiniri:
    """Kayan pencere (60 sn) istek sınırı, kimlik (kullanıcı ya da IP) başına. Süreç içi: birden çok API süreci
    çalışıyorsa her biri kendi sayar (sınır süreç başınadır)."""

    def __init__(self, dakikada: int, yukleme_dakikada: int):
        self.dakikada, self.yukleme_dakikada = dakikada, yukleme_dakikada
        self._kayit: dict[tuple[str, str], deque] = {}
        self._kilit = threading.Lock()

    def bekle(self, kimlik: str, yukleme: bool, simdi: float | None = None) -> float:
        """0: geçebilir; >0: kaç saniye sonra yeniden denenmeli."""
        simdi = time.monotonic() if simdi is None else simdi
        kovalar = [("hepsi", self.dakikada)] + ([("yukleme", self.yukleme_dakikada)] if yukleme else [])
        with self._kilit:
            for tur, sinir in kovalar:
                if sinir <= 0:
                    continue
                q = self._kayit.setdefault((kimlik, tur), deque())
                while q and simdi - q[0] >= 60:
                    q.popleft()
                if len(q) >= sinir:
                    return round(60 - (simdi - q[0]), 1)
            for tur, sinir in kovalar:
                if sinir > 0:
                    self._kayit[(kimlik, tur)].append(simdi)
        return 0.0


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[1] != "yeni" or sys.argv[3] not in ROLLER:
        sys.exit(f"kullanım: python -m flagapi.yetki yeni <ad> <{'|'.join(ROLLER)}>")
    ad, rol = sys.argv[2], sys.argv[3]
    anahtar = secrets.token_urlsafe(24)
    print(f"{ad} ({rol}) anahtarı — kişiye güvenli yoldan ilet, bir daha gösterilmez:\n  {anahtar}\n")
    print("backend/.env içindeki KULLANICILAR'a ekle (; ile ayır):")
    print(f"  {ad}:sha256:{hashlib.sha256(anahtar.encode()).hexdigest()}:{rol}")


if __name__ == "__main__":
    main()
