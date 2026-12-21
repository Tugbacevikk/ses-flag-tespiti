"""Veritabanı sürüm göçü (flagapi/gocler.py)."""
import sqlite3

from sqlalchemy import create_engine


def test_bos_veritabani_goclerle_kurulur_ve_model_ile_ayni(tmp_path):
    """KURAL: db.py'deki model değişip göç yazılmazsa bu test kırılır (python -m flagapi.gocler yeni "...")."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from flagapi.db import Taban
    from flagapi.gocler import en_guncel, goc_uygula, mevcut

    m = create_engine(f"sqlite:///{tmp_path / 'yeni.db'}")
    assert goc_uygula(m) == "kuruldu" and mevcut(m) == en_guncel()
    def tur_karsilastir(_ctx, _ins_sutun, _meta_sutun, ins_tur, meta_tur):
        # SQLite metin uzunluğu uygulamaz; 0009 orada VARCHAR(128) → TEXT'i bilerek atlar (tablo yeniden kurulmasın)
        if {type(ins_tur).__name__, type(meta_tur).__name__} <= {"VARCHAR", "String", "TEXT", "Text"}:
            return False
        return None

    with m.connect() as b:
        fark = compare_metadata(MigrationContext.configure(b, opts={"compare_type": tur_karsilastir}), Taban.metadata)
    assert fark == [], f"modelde göçü yazılmamış değişiklik var: {fark}"
    assert goc_uygula(m) == "guncel"


def test_goc_oncesi_kurulum_tamamlanir_ve_isaretlenir(tmp_path):
    from flagapi.db import baglan
    from flagapi.gocler import TABAN, mevcut

    yol = tmp_path / "eski.db"
    with sqlite3.connect(yol) as b:  # göç öncesi: alembic_version yok, flagler tablosunda yeni sütunlar eksik
        b.execute("CREATE TABLE flagler (id INTEGER PRIMARY KEY, cagri_id VARCHAR(32), sira_no INTEGER, tur VARCHAR(16),"
                  " metin TEXT, kelime_bas INTEGER, kelime_bit INTEGER, bas FLOAT, bit FLOAT, konusmaci VARCHAR(32),"
                  " model_surumu VARCHAR(128))")
        b.execute("INSERT INTO flagler (id, tur, metin) VALUES (1, 'IPTAL', 'iptal edin')")
    motor, Oturum = baglan(f"sqlite:///{yol}")
    assert mevcut(motor) == TABAN or mevcut(motor) is not None
    with sqlite3.connect(yol) as b:
        assert "guven" in {r[1] for r in b.execute("PRAGMA table_info(flagler)")}
        assert b.execute("SELECT metin FROM flagler WHERE id = 1").fetchone()[0] == "iptal edin"  # veri korunur
        assert {"cagrilar", "gorevler", "alembic_version"} <= {r[0] for r in b.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}


def test_yedek_al(tmp_path):
    from flagapi.gocler import yedek_al

    yol = tmp_path / "v.db"
    yol.write_bytes(b"veri")
    y = yedek_al(f"sqlite:///{yol}", tmp_path / "yedek")
    assert y is not None and y.read_bytes() == b"veri"
    assert yedek_al(f"sqlite:///{tmp_path / 'yok.db'}", tmp_path / "yedek") is None
