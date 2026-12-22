"""Her eski veritabanı sürümünden güncele göçte HİÇBİR satır kaybolmamalı (K-051).

0008'in ilk hâli SQLite'ta cagrilar tablosunu yeniden kuruyordu; yabancı anahtarlar açık olduğundan eski tablonun
silinmesi bağlı siralar/flagler/incelemeler/isler satırlarını CASCADE ile silmişti. Bu test her sürümden, içinde
veri olan bir veritabanını (yabancı anahtarlar açık, uygulamanın kullandığı ayarla) güncele taşır ve sayar.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi import gocler  # noqa: E402

TABLOLAR = ("cagrilar", "siralar", "flagler", "incelemeler", "isler")


# boşluk ve ":" içeren klasör: URL'nin metin hâli kaçışlı ("%3A"); Windows'ta ":" klasör adında olamaz ama
# yolun kendisinde ("C:\\") zaten var, orada boşluk yeter (22.12 hatası)
KACISLI_KLASOR = "ADIL CEVIK" if os.name == "nt" else "ADIL CEVIK D:"

def _motor(yol: Path):
    m = create_engine(f"sqlite:///{yol}")

    @event.listens_for(m, "connect")
    def _fk(c, _):  # uygulamadaki gibi
        k = c.cursor()
        k.execute("PRAGMA foreign_keys=ON")
        k.execute("PRAGMA journal_mode=WAL")
        k.close()
    return m


def _ekle(b, tablo: str, sabit: dict) -> None:
    deger = {}
    for c in inspect(b).get_columns(tablo):
        if c["name"] in sabit:
            deger[c["name"]] = sabit[c["name"]]
        elif not c["nullable"] and c.get("default") is None and c["name"] != "id":
            t = str(c["type"]).upper()
            deger[c["name"]] = 0 if any(x in t for x in ("INT", "FLOAT", "BOOL", "NUMERIC")) else ("{}" if "JSON" in t else "x")
    b.execute(text(f"INSERT INTO {tablo} ({','.join(deger)}) VALUES ({','.join(':' + k for k in deger)})"), deger)


def _surumler() -> list[str]:
    betik = ScriptDirectory.from_config(gocler._ayar())
    return [r.revision for r in reversed(list(betik.walk_revisions()))][:-1]  # en güncel hariç hepsi


@pytest.mark.parametrize("baslangic", _surumler())
def test_goc_satirlari_korur(tmp_path, baslangic):
    tmp_path = tmp_path / KACISLI_KLASOR  # boşluk ve ":": URL'nin metin hâli kaçışlı ("%3A"), Windows hatası 22.12
    tmp_path.mkdir()
    motor = _motor(tmp_path / "vt.db")
    cfg = gocler._ayar()
    with motor.connect() as b:
        cfg.attributes["connection"] = b
        command.upgrade(cfg, baslangic)
        b.commit()
        for i in range(3):
            _ekle(b, "cagrilar", {"id": f"c{i}", "durum": "bitti"})
            _ekle(b, "siralar", {"cagri_id": f"c{i}"})
            _ekle(b, "flagler", {"cagri_id": f"c{i}"})
            _ekle(b, "isler", {"id": f"i{i}", "cagri_id": f"c{i}"})
            _ekle(b, "incelemeler", {"cagri_id": f"c{i}"})
        b.commit()
        once = {t: b.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in TABLOLAR}
    assert all(n == 3 for n in once.values()), once

    gocler.goc_uygula(motor)  # uygulamanın açılışta yaptığı

    with motor.connect() as b:
        sonra = {t: b.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar() for t in TABLOLAR}
        assert gocler.mevcut_baglanti(b) == gocler.en_guncel()
        assert b.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1  # göçten sonra yine açık
    assert sonra == once, f"{baslangic} → güncel: satır kaybı {once} → {sonra}"
    yedekler = list((tmp_path / "yedek").glob("goc_oncesi_*.db"))
    assert len(yedekler) == 1  # göçten önce kendiliğinden yedek
    with _motor(yedekler[0]).connect() as b:
        assert b.execute(text("SELECT COUNT(*) FROM siralar")).scalar() == 3  # yedek tam (WAL dahil)
