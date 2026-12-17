"""Küfür sözlüğü kelime listesine taşındı (K-035): yerleşik kökler KÜFÜR türünün "aranacaklar" listesine eklenir.

Önceden ayrı bir katmandı (src/kufur_sozluk.py, KUFUR_SOZLUK=1); aynı işi kelime listesi yaptığı için tek katmana
indirildi. Firma bu ifadeleri artık arayüzde görür, siler ya da çoğaltır. Ekleyen "sistem". Listede zaten olan ifade
tekrar eklenmez. KUFUR_SOZLUK=0 ile kurulmuş sistemlerde (sözlük kapalıydı) eklenmez: davranış aynı kalır.

Liste bu göçe dondurulmuştur (yerleşik kök listesi sonradan değişse de göç aynı kalır).

Revision ID: 0002
Revises: 0001
"""
import os
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# yazılış (arayüzde görünen). Eşleşme katlanmış hâlle yapılır; 4+ harfli kelime ekli hâliyle de eşleşir.
YAZILIS = [
    "siktir", "sikeyim", "sikim", "sikik", "sikerim", "sikicem", "amk", "aq", "amına", "amuna", "amınakoyim",
    "orospu", "orospu çocu", "piç", "yarrak", "yarak", "göt", "götveren", "götünü", "bok", "boktan", "ibne",
    "pezevenk", "kahpe", "kaltak", "puşt", "gavat", "dangalak", "gerizekalı", "salak", "aptal", "embesil",
    "beyinsiz", "şerefsiz", "haysiyetsiz", "ahlaksız", "pislik", "rezilsiniz", "geber", "defol", "avanak", "ananı",
    "ananın", "manyak", "ahmak", "hıyar", "hayvan herif", "it oğlu", "köpek oğlu", "ulan", "lan", "belanı versin",
    "belasını versin", "belasında versin", "belanızı versin", "belalarını versin", "kahretsin",
]
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _normal(s: str) -> str:
    return " ".join(s.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA).split())


def upgrade() -> None:
    if os.getenv("KUFUR_SOZLUK", "1") in ("0", "hayir", "false"):
        return
    b = op.get_bind()
    t = sa.table("liste_ifadeleri", sa.column("tur"), sa.column("tip"), sa.column("ifade"), sa.column("yazilis"),
                 sa.column("ekleyen"), sa.column("zaman"))
    var = {r[0] for r in b.execute(sa.select(t.c.ifade).where(t.c.tur == "KUFUR", t.c.tip == "ara"))}
    simdi = datetime.now(timezone.utc)
    yeni = [{"tur": "KUFUR", "tip": "ara", "ifade": _normal(y), "yazilis": y, "ekleyen": "sistem", "zaman": simdi}
            for y in YAZILIS if _normal(y) not in var]
    if yeni:
        op.bulk_insert(t, yeni)


def downgrade() -> None:
    t = sa.table("liste_ifadeleri", sa.column("tur"), sa.column("tip"), sa.column("ekleyen"))
    op.execute(t.delete().where(t.c.tur == "KUFUR", t.c.tip == "ara", t.c.ekleyen == "sistem"))
