"""Hazır küfür listesinde "defol" kökü "defolu" (kusurlu ürün) kelimesini de yakalıyordu (17.12.2026, lavoir).

Liste 4+ harfli ifadeyi ekli hâliyle de eşleştirir: "defol" → "defolu ürün" KÜFÜR olurdu. Sistemin eklediği "defol"
yerine "defol git", "defolun", "defolsun", "defolup" eklenir; modelin "defolu"ya koyduğu KÜFÜR için hariç listesine
"defolu ürün/çıktı/geldi/mal" eklenir. Firmanın kendi eklediği "defol" (ekleyen ≠ sistem) silinmez.

Revision ID: 0005
Revises: 0004
"""
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

ARA = ["defol git", "defolun", "defolsun", "defolup"]
HARIC = ["defolu ürün", "defolu çıktı", "defolu geldi", "defolu mal", "defolu gönder"]
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _normal(s: str) -> str:
    return " ".join(s.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA).split())


def _tablo():
    return sa.table("liste_ifadeleri", sa.column("tur"), sa.column("tip"), sa.column("ifade"), sa.column("yazilis"),
                    sa.column("ekleyen"), sa.column("zaman"))


def upgrade() -> None:
    b, t = op.get_bind(), _tablo()
    sistem_defol = b.execute(sa.select(t.c.ifade).where(t.c.tur == "KUFUR", t.c.tip == "ara", t.c.ifade == "defol",
                                                        t.c.ekleyen == "sistem")).first()
    if sistem_defol is None:  # sözlük hiç eklenmemiş (KUFUR_SOZLUK=0) ya da firma kaldırmış: ara listesine dokunma
        ara = []
    else:
        op.execute(t.delete().where(t.c.tur == "KUFUR", t.c.tip == "ara", t.c.ifade == "defol",
                                    t.c.ekleyen == "sistem"))
        ara = ARA
    simdi = datetime.now(timezone.utc)
    for tip, liste in (("ara", ara), ("haric", HARIC)):
        var = {r[0] for r in b.execute(sa.select(t.c.ifade).where(t.c.tur == "KUFUR", t.c.tip == tip))}
        yeni = [{"tur": "KUFUR", "tip": tip, "ifade": _normal(y), "yazilis": y, "ekleyen": "sistem", "zaman": simdi}
                for y in liste if _normal(y) not in var]
        if yeni:
            op.bulk_insert(t, yeni)


def downgrade() -> None:
    t = _tablo()
    op.execute(t.delete().where(t.c.tur == "KUFUR", t.c.ekleyen == "sistem",
                                t.c.ifade.in_([_normal(y) for y in ARA + HARIC])))
