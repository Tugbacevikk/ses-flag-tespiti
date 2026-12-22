"""Veritabanı yedeği ve geri yükleme (çağrılar, metinler, flag'ler, incelemeler, işlem geçmişi).

    python -m flagapi.yedek al                       (backend klasöründen; → YEDEK_DIR, varsayılan data/yedekler)
    python -m flagapi.yedek liste
    python -m flagapi.yedek geri-yukle <dosya>       (ÖNCE API'yi ve işçileri durdur)

SQLite: SQLite'ın çevrimiçi yedek API'si (yazılırken de tutarlı kopya), .db dosyası.
PostgreSQL: pg_dump özel biçim (.dump); geri yükleme pg_restore --clean. pg_dump / pg_restore PATH'te olmalı
(Docker'da "yedek" servisi postgres imajıyla her gün kendisi alır: docker-compose.yml).
Eski yedekler YEDEK_SAKLA (varsayılan 14) adetten fazlaysa en eskiler silinir. Ses dosyası yedeklenmez
(varsayılan olarak zaten saklanmaz; SES_SAKLA=evet ise ses klasörünü ayrıca yedekleyin).
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from .ayarlar import KOK, Ayarlar


def yedek_klasoru() -> Path:
    return Path(os.getenv("YEDEK_DIR", str(KOK / "data" / "yedekler")))


def _pg_ortam(db_url: str) -> tuple[list[str], dict]:
    u = urlparse(db_url.replace("+psycopg", "").replace("+psycopg2", ""))
    ortam = {**os.environ, "PGPASSWORD": u.password or ""}
    return ["-h", u.hostname or "localhost", "-p", str(u.port or 5432), "-U", u.username or "postgres",
            "-d", u.path.lstrip("/")], ortam


def al(db_url: str, klasor: Path, sakla: int = 14) -> Path:
    klasor.mkdir(parents=True, exist_ok=True)
    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    if db_url.startswith("sqlite"):
        hedef = klasor / f"flag_{zaman}.db"
        # closing: sqlite3'ün "with"i bağlantıyı kapatmaz; Windows'ta açık kalan dosya silinemez
        with closing(sqlite3.connect(db_url.removeprefix("sqlite:///"))) as kaynak, closing(sqlite3.connect(hedef)) as h:
            kaynak.backup(h)
    else:
        hedef = klasor / f"flag_{zaman}.dump"
        arg, ortam = _pg_ortam(db_url)
        subprocess.run(["pg_dump", "-Fc", "-f", str(hedef), *arg], env=ortam, check=True)
    for eski in sorted(klasor.glob("flag_*.*"))[:-sakla] if sakla > 0 else []:
        eski.unlink()
    return hedef


def geri_yukle(db_url: str, dosya: Path) -> None:
    if not dosya.exists():
        raise SystemExit(f"yedek yok: {dosya}")
    if db_url.startswith("sqlite"):
        hedef = Path(db_url.removeprefix("sqlite:///"))
        if hedef.exists():
            shutil.copy2(hedef, hedef.with_suffix(".geri_yukleme_oncesi.db"))  # yanlış yedek seçilirse dönülebilsin
        for ek in ("-wal", "-shm"):
            Path(str(hedef) + ek).unlink(missing_ok=True)
        with closing(sqlite3.connect(dosya)) as kaynak, closing(sqlite3.connect(hedef)) as h:
            kaynak.backup(h)
    else:
        arg, ortam = _pg_ortam(db_url)
        subprocess.run(["pg_restore", "--clean", "--if-exists", "--no-owner", *arg, str(dosya)], env=ortam, check=True)


def main() -> None:
    a = Ayarlar()
    kl = yedek_klasoru()
    komut = sys.argv[1] if len(sys.argv) > 1 else ""
    if komut == "al":
        print(f"yedek alındı → {al(a.db_url, kl, int(os.getenv('YEDEK_SAKLA', '14')))}")
    elif komut == "liste":
        for p in sorted(kl.glob("flag_*.*")):
            print(f"{p.name}  {p.stat().st_size / 1024 ** 2:.1f} MB")
    elif komut == "geri-yukle" and len(sys.argv) == 3:
        geri_yukle(a.db_url, Path(sys.argv[2]))
        print("geri yüklendi; API'yi ve işçileri yeniden başlat")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
