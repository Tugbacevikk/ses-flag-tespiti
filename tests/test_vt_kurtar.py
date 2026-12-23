"""vt_kurtar.py: 21.12 göç kazasını (SQLite, yabancı anahtar açık, cagrilar yeniden kurulurken bağlı satırların
CASCADE ile silinmesi) canlandırır ve konuşma satırlarının kurtarıldığını doğrular (K-051)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, text

KOK = Path(__file__).parents[1]
sys.path.insert(0, str(KOK / "backend"))
sys.path.insert(0, str(KOK / "src"))
from flagapi import gocler  # noqa: E402
from vt_kurtar import kurtar  # noqa: E402


import pytest  # noqa: E402


@pytest.mark.parametrize("wal_birikir", [False, True])
def test_silinen_konusma_satirlari_kurtarilir(tmp_path, wal_birikir):
    """wal_birikir: sayfaların kazadan önceki hâlleri WAL günlüğünde kalmış (gerçek kurulumdaki gibi)."""
    m = create_engine(f"sqlite:///{tmp_path / 'vt.db'}")

    @event.listens_for(m, "connect")
    def _fk(c, _):
        k = c.cursor()
        k.execute("PRAGMA foreign_keys=ON")
        # Windows'taki Python'un SQLite'ında silinen satırlar sayfada kalır (secure_delete kapalı); Debian/Ubuntu
        # SQLite'ı (CI) silineni sıfırlar ve WAL'sız durumda kazılacak bir şey kalmaz. Kullanıcı ortamı taklit edilir.
        k.execute("PRAGMA secure_delete=OFF")
        k.execute("PRAGMA journal_mode=WAL")
        if wal_birikir:
            k.execute("PRAGMA wal_autocheckpoint=0")
        k.close()

    cfg = gocler._ayar()
    with m.connect() as b:
        cfg.attributes["connection"] = b
        command.upgrade(cfg, "0007")
        b.commit()
        for i in range(30):
            cid = f"{i:032x}"
            b.execute(text("INSERT INTO cagrilar (id,dosya_adi,sha256,yol,durum,ek_bilgi,olusturma) "
                           "VALUES (:i,'d','s','y','bitti','{}',CURRENT_TIMESTAMP)"), {"i": cid})
            for n in range(10):
                kel = [{"metin": f"kelime{j}", "bas": j * 0.4, "bit": j * 0.4 + 0.3,
                        "etiket": "B-SIKAYET" if (n == 1 and j == 0) else "L-SIKAYET" if (n == 1 and j == 1) else "O"}
                       for j in range(14)]
                b.execute(text("INSERT INTO siralar (cagri_id,no,konusmaci,kanal,bas,bit,kelimeler) "
                               "VALUES (:c,:n,'MUSTERI',0,:b,:e,:k)"), {"c": cid, "n": n, "b": n * 5.0, "e": n * 5 + 4.0, "k": json.dumps(kel)})
            for n in range(20):  # yeterince satır: bazı sayfaları göçte yeniden kullanılmasın, "not" sütunu da denensin
                b.execute(text('INSERT INTO incelemeler (cagri_id,karar,sira_no,kelime_bas,kelime_bit,"not",zaman) '
                               "VALUES (:c,'dogru',:n,0,1,'açıklama',CURRENT_TIMESTAMP)"), {"c": cid, "n": n})
        b.commit()
        # 0008'in ilk (hatalı) hâli: tabloyu yeniden kuran batch işlemi, yabancı anahtarlar açıkken
        op = Operations(MigrationContext.configure(b))
        with op.batch_alter_table("cagrilar") as t:
            t.add_column(sa.Column("analiz_anahtari", sa.String(200), nullable=True))
            t.create_unique_constraint("uq_x", ["analiz_anahtari"])
        b.commit()
        assert b.execute(text("SELECT COUNT(*) FROM siralar")).scalar() == 0  # kaza
    if not wal_birikir:
        m.dispose()

    if wal_birikir:  # gerçek kurulumda olduğu gibi: kapanışta WAL birleştirilmeden kopyalanmış dosyalar
        import shutil
        for ek in ("", "-wal"):
            shutil.copy2(f"{tmp_path / 'vt.db'}{ek}", f"{tmp_path / 'kopya.db'}{ek}")
        m.dispose()
        kaynak = tmp_path / "kopya.db"
    else:
        kaynak = tmp_path / "vt.db"
    r = kurtar(kaynak, tmp_path / "kurtarilan.db")
    assert r["butunluk"] == "ok"
    if wal_birikir:
        assert r["wal_cerceve"] > 0 and r["siralar"] == 300 and r["incelemeler"] == 600, r  # eski çerçevelerden tamamı
    assert r["siralar"] >= 0.8 * 300, r
    assert r["incelemeler"] > 0, r  # "not" sütunlu tabloya yazma da denendi
    assert r["siralari_olan_cagri"] >= 28 and r["flag_yeniden"] + r["flagler"] >= 25, r
    with create_engine(f"sqlite:///{tmp_path / 'kurtarilan.db'}").connect() as b:
        assert b.execute(text("SELECT COUNT(*) FROM flagler WHERE tur='SIKAYET'")).scalar() >= 25
    assert (tmp_path / "vt.db").exists()  # kaynak yerinde
