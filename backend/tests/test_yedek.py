import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.yedek import al, geri_yukle  # noqa: E402


def test_sqlite_yedek_ve_geri_yukleme(tmp_path):
    db = tmp_path / "vt.db"
    with sqlite3.connect(db) as b:
        b.execute("CREATE TABLE t (x INTEGER)")
        b.execute("INSERT INTO t VALUES (1)")
    url = f"sqlite:///{db}"
    y = al(url, tmp_path / "yedek")
    with sqlite3.connect(db) as b:
        b.execute("DELETE FROM t")
    geri_yukle(url, y)
    with sqlite3.connect(db) as b:
        assert b.execute("SELECT x FROM t").fetchall() == [(1,)]
    assert (tmp_path / "vt.geri_yukleme_oncesi.db").exists()


def test_eski_yedekler_silinir(tmp_path):
    db = tmp_path / "vt.db"
    sqlite3.connect(db).close()
    kl = tmp_path / "y"
    kl.mkdir()
    for i in range(5):
        (kl / f"flag_2026010{i}_000000.db").write_bytes(b"x")
    al(f"sqlite:///{db}", kl, sakla=3)
    assert len(list(kl.glob("flag_*.db"))) == 3
