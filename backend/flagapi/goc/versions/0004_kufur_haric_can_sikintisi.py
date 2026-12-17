"""KÜFÜR hariç listesine "canımı sık-" ifadeleri (17.12.2026, lavoir testi).

Flag modeli "bu durum canımı sıktı" cümlesinde "sıktı"yı KÜFÜR sanıyor (sık- kökü). Eğitimle düzeltilene kadar
(şablon v8 "can sıkıntısı") hariç listesi bu flag'i kaldırır. Eşleşme katlanmış hâlle yapıldığı için yalnız "can"
ile birlikte geçen biçimler eklendi: tek başına "sıktı" eklenmez (katlanınca "sikti" ile aynı). Firma arayüzden
silebilir. Listede zaten olan eklenmez.

Revision ID: 0004
Revises: 0003
"""
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

YAZILIS = ["canımı sıkt", "canımı sıkıyor", "canımı sıkma", "canımızı sıkt", "canımı sıkan"]
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _normal(s: str) -> str:
    return " ".join(s.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA).split())


def upgrade() -> None:
    b = op.get_bind()
    t = sa.table("liste_ifadeleri", sa.column("tur"), sa.column("tip"), sa.column("ifade"), sa.column("yazilis"),
                 sa.column("ekleyen"), sa.column("zaman"))
    var = {r[0] for r in b.execute(sa.select(t.c.ifade).where(t.c.tur == "KUFUR", t.c.tip == "haric"))}
    simdi = datetime.now(timezone.utc)
    yeni = [{"tur": "KUFUR", "tip": "haric", "ifade": _normal(y), "yazilis": y, "ekleyen": "sistem", "zaman": simdi}
            for y in YAZILIS if _normal(y) not in var]
    if yeni:
        op.bulk_insert(t, yeni)


def downgrade() -> None:
    t = sa.table("liste_ifadeleri", sa.column("tur"), sa.column("tip"), sa.column("ifade"), sa.column("ekleyen"))
    op.execute(t.delete().where(t.c.tur == "KUFUR", t.c.tip == "haric", t.c.ekleyen == "sistem",
                                t.c.ifade.in_([_normal(y) for y in YAZILIS])))
