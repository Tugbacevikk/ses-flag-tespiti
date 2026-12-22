"""Veritabanı sürüm göçü (Alembic). Uygulama açılırken baglan() çağırır; elle de çalıştırılabilir:

    python -m flagapi.gocler durum                 # veritabanının sürümü ve en güncel sürüm
    python -m flagapi.gocler yukselt               # önce yedek, sonra güncel sürüme göç
    python -m flagapi.gocler yeni "ne değişti"     # (geliştirici) model değişikliğinden yeni göç dosyası üretir

Üç durum:
  - Boş veritabanı: göçler baştan uygulanır (0001 taban şeması + sonrakiler).
  - Sürüm bilgisi olmayan eski kurulum (göçten önce create_all ile kurulmuş): eksik tablo ve sütunlar eklenir ve
    taban sürümü (0001) olarak işaretlenir; sonraki göçler normal uygulanır.
  - Sürümlü veritabanı: yalnız uygulanmamış göçler çalışır.
Birden çok süreç (API + işçiler) aynı anda açılırsa PostgreSQL'de danışma kilidiyle tek süreç göç yapar.
Kural: db.py'deki modelde her değişiklik bir göç dosyası ister (tests/test_gocler.py denetler).
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import inspect, text

log = logging.getLogger(__name__)
KLASOR = Path(__file__).parent / "goc"
TABAN = "0001"
KILIT = 734_201  # PostgreSQL danışma kilidi numarası (rastgele, sabit)


def _ayar():
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(KLASOR))
    return cfg


def en_guncel() -> str:
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_ayar()).get_current_head()


def mevcut(motor) -> str | None:
    from alembic.runtime.migration import MigrationContext

    with motor.connect() as b:
        return MigrationContext.configure(b).get_current_revision()


def goc_uygula(motor) -> str:
    """Veritabanını en güncel sürüme getirir. Döner: yapılan iş ("guncel" | "kuruldu" | "isaretlendi+..." | "yukseltildi")."""
    from alembic import command

    from .db import Taban, eksik_sutunlari_ekle

    cfg = _ayar()
    with motor.connect() as b:
        pg = b.dialect.name == "postgresql"
        sqlite = b.dialect.name == "sqlite"
        if sqlite:
            # Göç sırasında yabancı anahtarlar KAPALI: Alembic SQLite'ta bazı değişiklikleri tabloyu yeniden kurarak
            # yapar; anahtarlar açıkken eski tablonun silinmesi bağlı satırları CASCADE ile siler (K-051).
            b.exec_driver_sql("PRAGMA foreign_keys=OFF")
        if pg:
            b.execute(text("SELECT pg_advisory_lock(:k)"), {"k": KILIT})
            b.commit()
        try:
            tablolar = set(inspect(b).get_table_names())
            bizim = {t.name for t in Taban.metadata.sorted_tables}
            cfg.attributes["connection"] = b
            sonuc = "guncel"
            if "alembic_version" not in tablolar and tablolar & bizim:
                # göçten önceki kurulum: tabanı tamamla ve işaretle
                Taban.metadata.create_all(b)
                eklenen = eksik_sutunlari_ekle(b)
                b.commit()
                command.stamp(cfg, TABAN)
                b.commit()
                sonuc = "isaretlendi" + (f" (+{len(eklenen)} sütun)" if eklenen else "")
                log.info("eski veritabanı taban sürüm (%s) olarak işaretlendi", TABAN)
            onceki = mevcut_baglanti(b)
            if onceki != en_guncel():
                if onceki is not None and sqlite:  # var olan veritabanı: göçten önce kendiliğinden yedek
                    # str(motor.url) yolu kaçışlı yazar (Windows: "D%3A%5C..."): URL nesnesi verilir
                    yedek = yedek_al(motor.url, Path(str(motor.url.database)).parent / "yedek")
                    if yedek:
                        log.warning("veritabanı göçü %s → %s; önce yedek alındı: %s", onceki, en_guncel(), yedek)
                command.upgrade(cfg, "head")
                b.commit()
                if sonuc == "guncel":
                    sonuc = "kuruldu" if onceki is None else "yukseltildi"
                log.info("veritabanı göçü: %s → %s", onceki, en_guncel())
            if sqlite:
                bozuk = b.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if bozuk:
                    log.error("göç sonrası yabancı anahtar tutarsızlığı: %d satır", len(bozuk))
        finally:
            if pg:
                b.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": KILIT})
                b.commit()
            if sqlite:
                b.exec_driver_sql("PRAGMA foreign_keys=ON")
    return sonuc


def mevcut_baglanti(b) -> str | None:
    from alembic.runtime.migration import MigrationContext

    return MigrationContext.configure(b).get_current_revision()


def yedek_al(db_url, klasor: Path) -> Path | None:
    """Göçten önce yedek: SQLite dosya kopyası; PostgreSQL pg_dump (kuruluysa). Döner: yedek yolu.
    db_url: metin ya da SQLAlchemy URL nesnesi (yol, URL'nin database alanından okunur; metin hâli kaçışlı olabilir)."""
    from contextlib import closing

    from sqlalchemy.engine import make_url

    url = make_url(db_url)
    klasor.mkdir(parents=True, exist_ok=True)
    zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
    if url.get_backend_name() == "sqlite":
        if not url.database or url.database == ":memory:":
            return None
        kaynak = Path(url.database)
        if not kaynak.exists():
            log.warning("göç öncesi yedek alınamadı: veritabanı dosyası bulunamadı (%s)", kaynak)
            return None
        hedef = klasor / f"goc_oncesi_{zaman}.db"
        import sqlite3

        # dosya kopyası WAL günlüğündeki son yazmaları kaçırabilir; SQLite yedek API'si tutarlı tam kopya verir.
        # closing: sqlite3'ün "with"i bağlantıyı kapatmaz; Windows'ta açık dosya silinemez / kopyalanamaz
        try:
            with closing(sqlite3.connect(kaynak)) as k, closing(sqlite3.connect(hedef)) as h:
                k.backup(h)
        except sqlite3.DatabaseError:  # SQLite dosyası değilse (bozuk) olduğu gibi kopyala
            hedef.unlink(missing_ok=True)
            shutil.copy2(kaynak, hedef)
        return hedef
    if shutil.which("pg_dump"):
        hedef = klasor / f"goc_oncesi_{zaman}.sql"
        hedef_url = url.set(drivername="postgresql").render_as_string(hide_password=False)
        subprocess.run(["pg_dump", "--dbname", hedef_url, "--file", str(hedef)], check=True)
        return hedef
    log.warning("pg_dump yok: göçten önce yedek alınamadı (docker compose'daki 'yedek' servisi yedekleri tutar)")
    return None


def main() -> None:
    import argparse

    from sqlalchemy import create_engine

    from .ayarlar import Ayarlar

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("komut", choices=["durum", "yukselt", "yeni"])
    ap.add_argument("mesaj", nargs="?", help="yeni: göçün kısa açıklaması")
    ap.add_argument("--yedek", default=None, help="yükseltmeden önce yedek klasörü (varsayılan: <DEPO_DIR>/../yedek)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ayar = Ayarlar()
    motor = create_engine(ayar.db_url)
    if a.komut == "durum":
        print(f"veritabanı sürümü: {mevcut(motor) or 'yok (boş ya da göç öncesi kurulum)'} · en güncel: {en_guncel()}")
        return
    if a.komut == "yeni":
        from alembic import command

        if not a.mesaj:
            sys.exit("göç açıklaması gerekli: python -m flagapi.gocler yeni \"flag tablosuna x sütunu\"")
        cfg = _ayar()
        with motor.begin() as b:
            cfg.attributes["connection"] = b
            numara = f"{int(en_guncel()) + 1:04d}"
            command.revision(cfg, message=a.mesaj, autogenerate=True, rev_id=numara)
        print(f"yeni göç: goc/versions/{numara}_*.py — gözden geçirip commit edin")
        return
    yedek = yedek_al(ayar.db_url, Path(a.yedek) if a.yedek else ayar.depo.parent / "yedek")
    if yedek:
        print(f"yedek: {yedek}")
    print("sonuç:", goc_uygula(motor), "· sürüm:", mevcut(motor))


if __name__ == "__main__":
    main()
