"""Alıcı servis: gelen kayıtlar klasörünü izler, yeni ses dosyalarını API'ye yükler (santral/SFTP'nin bıraktığı yer).

    python -m flagapi.alici --klasor D:\\gelen_kayitlar --api http://localhost:8001     (backend klasöründen)
    Docker'da: docker-compose.yml'deki "alici" servisi (GELEN_DIR_HOST klasörü /gelen'e bağlanır)

Akış: klasör her ALICI_ARALIK saniyede taranır → boyutu iki taramada değişmeyen (yazılması bitmiş) ses dosyası
POST /api/calls ile yüklenir (kuyruğa girer, işçiler analiz eder) → başarılıysa SİLİNİR (SES_SAKLA=hayir, varsayılan:
ses tutulmaz, sonuç veritabanında) ya da SES_SAKLA=evet ise <klasör>/islendi/<tarih>/ altına taşınır;
desteklenmeyen/bozuksa <klasör>/hatali/ altına taşınır (biri bakıp silsin diye). API'ye ulaşılamazsa dosya yerinde kalır, sonra yeniden denenir.
Analiz sonuçları veritabanında; dosya adı ve klasördeki yolu çağrının ek_bilgi'sinde (kaynak_yol) saklanır.
API_ANAHTARI ortam değişkeni varsa istekler onunla yapılır.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import signal
import time
from datetime import date
from pathlib import Path

log = logging.getLogger("flagapi.alici")

UZANTILAR = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".amr", ".webm", ".wma", ".3gp", ".mp4"}
ATLANAN = {"islendi", "hatali"}


def adaylar(klasor: Path) -> list[Path]:
    """Klasördeki (alt klasörler dahil; islendi/ ve hatali/ hariç) ses dosyaları, eskiden yeniye."""
    out = []
    for p in klasor.rglob("*"):
        if p.is_file() and p.suffix.lower() in UZANTILAR and not (ATLANAN & set(p.relative_to(klasor).parts[:-1])):
            out.append(p)
    return sorted(out, key=lambda p: p.stat().st_mtime)


def tasi(dosya: Path, klasor: Path, hedef_alt: str) -> Path:
    hedef = klasor / hedef_alt / dosya.relative_to(klasor)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    if hedef.exists():  # aynı adla daha önce gelmiş: üzerine yazma
        hedef = hedef.with_name(f"{hedef.stem}_{int(time.time())}{hedef.suffix}")
    shutil.move(str(dosya), str(hedef))
    return hedef


class Alici:
    def __init__(self, klasor: Path, gonder, aralik: float = 10.0, sakla: bool = False):
        """gonder(dosya: Path, ek_bilgi: dict) → ("tamam" | "red" | "ulasilamadi", mesaj).
        sakla: yüklenen dosya islendi/'ye taşınsın mı (False: silinir; API kopyasını analizden sonra kendisi siler)."""
        self.klasor, self.gonder, self.aralik, self.sakla = klasor, gonder, aralik, sakla
        self._onceki: dict[Path, tuple[int, float]] = {}
        self.calis = True

    def bir_tur(self) -> dict[str, int]:
        sayac = {"tamam": 0, "red": 0, "ulasilamadi": 0, "bekliyor": 0}
        simdiki = {}
        for p in adaylar(self.klasor):
            st = p.stat()
            imza = (st.st_size, st.st_mtime)
            simdiki[p] = imza
            if self._onceki.get(p) != imza or st.st_size == 0:  # hâlâ yazılıyor (ya da yeni göründü)
                sayac["bekliyor"] += 1
                continue
            sonuc, mesaj = self.gonder(p, {"kaynak": "alici", "kaynak_yol": p.relative_to(self.klasor).as_posix()})
            sayac[sonuc] += 1
            if sonuc == "tamam":
                if self.sakla:
                    yeni = tasi(p, self.klasor, f"islendi/{date.today().isoformat()}")
                    log.info("yüklendi: %s (%s) → %s", p.name, mesaj, yeni.relative_to(self.klasor))
                else:
                    p.unlink(missing_ok=True)
                    log.info("yüklendi ve silindi: %s (%s)", p.name, mesaj)
                simdiki.pop(p, None)
            elif sonuc == "red":
                yeni = tasi(p, self.klasor, "hatali")
                log.warning("reddedildi: %s (%s) → %s", p.name, mesaj, yeni.relative_to(self.klasor))
                simdiki.pop(p, None)
            else:
                log.warning("API'ye ulaşılamadı, sonra denenecek: %s (%s)", p.name, mesaj)
                break  # API kapalıysa bu turda diğerlerini deneme
        self._onceki = simdiki
        return sayac

    def surekli(self) -> None:
        log.info("izleniyor: %s (her %.0f sn)", self.klasor, self.aralik)
        while self.calis:
            try:
                self.bir_tur()
            except Exception:  # noqa: BLE001 — servis tek bir hatada durmasın
                log.exception("tarama hatası")
            for _ in range(int(self.aralik * 10)):
                if not self.calis:
                    break
                time.sleep(0.1)


def http_gonderici(api: str, anahtar: str | None):
    import httpx

    basliklar = {"Authorization": f"Bearer {anahtar}"} if anahtar else {}
    istemci = httpx.Client(base_url=api, timeout=600, headers=basliklar)

    def gonder(dosya: Path, ek: dict) -> tuple[str, str]:
        try:
            with dosya.open("rb") as f:
                r = istemci.post("/api/calls", files={"dosya": (dosya.name, f, "application/octet-stream")},
                                 data={"ek_bilgi": json.dumps(ek, ensure_ascii=False)})
        except (httpx.HTTPError, OSError) as e:
            return "ulasilamadi", str(e)
        if r.status_code in (200, 202):
            d = r.json()
            return "tamam", f"çağrı {d.get('cagri_id')}{' (daha önce işlenmiş)' if d.get('tekrar') else ''}"
        if r.status_code in (413, 415, 422):
            return "red", f"{r.status_code}: {r.text[:200]}"
        return "ulasilamadi", f"{r.status_code}: {r.text[:200]}"  # 401/5xx: ayar ya da sunucu sorunu, dosya kalsın

    return gonder


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--klasor", default=os.getenv("GELEN_DIR"), help="izlenecek klasör (GELEN_DIR)")
    ap.add_argument("--api", default=os.getenv("ALICI_API", "http://localhost:8001"))
    ap.add_argument("--aralik", type=float, default=float(os.getenv("ALICI_ARALIK", "10")))
    ap.add_argument("--bir-kez", action="store_true", help="iki tur tara ve çık (deneme için)")
    a = ap.parse_args()
    if not a.klasor:
        raise SystemExit("izlenecek klasör yok: --klasor ya da GELEN_DIR")
    klasor = Path(a.klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    sakla = os.getenv("SES_SAKLA", "hayir").lower() in ("1", "evet", "true", "yes")
    alici = Alici(klasor, http_gonderici(a.api, os.getenv("API_ANAHTARI")), a.aralik, sakla=sakla)
    if a.bir_kez:
        alici.bir_tur()
        time.sleep(1)
        print(alici.bir_tur())
        return
    signal.signal(signal.SIGINT, lambda *_: setattr(alici, "calis", False))
    signal.signal(signal.SIGTERM, lambda *_: setattr(alici, "calis", False))
    alici.surekli()


if __name__ == "__main__":
    main()
