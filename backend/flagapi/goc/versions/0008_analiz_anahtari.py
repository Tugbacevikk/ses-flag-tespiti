"""Çağrıya benzersiz analiz anahtarı (sha256 + STT modeli): aynı dosyanın eşzamanlı yüklenmesinde mükerrer analiz
oluşmasın. Eski kayıtlarda boş kalır (benzersiz kısıt boş değerleri saymaz); onlar için eski arama sürer.

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


INDEX = "uq_cagrilar_analiz_anahtari"


def upgrade() -> None:
    # Tablo YENİDEN KURULMAZ: sütun ALTER TABLE ADD COLUMN ile, benzersizlik ayrı bir benzersiz index ile eklenir.
    # (İlk sürüm SQLite'ta batch modda tabloyu yeniden kuruyordu; yabancı anahtarlar açıkken cagrilar tablosunun
    # silinmesi bağlı siralar/flagler/incelemeler/isler satırlarını CASCADE ile siliyordu. K-051.)
    insp = sa.inspect(op.get_bind())
    sutunlar = {c["name"] for c in insp.get_columns("cagrilar")}
    if "analiz_anahtari" not in sutunlar:
        op.add_column("cagrilar", sa.Column("analiz_anahtari", sa.String(200), nullable=True))
    benzersiz = [i for i in insp.get_indexes("cagrilar") if i.get("unique")] + insp.get_unique_constraints("cagrilar")
    if not any(list(x.get("column_names") or []) == ["analiz_anahtari"] for x in benzersiz):
        op.create_index(INDEX, "cagrilar", ["analiz_anahtari"], unique=True)


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if INDEX in {i["name"] for i in insp.get_indexes("cagrilar")}:
        op.drop_index(INDEX, table_name="cagrilar")
    op.drop_column("cagrilar", "analiz_anahtari")
