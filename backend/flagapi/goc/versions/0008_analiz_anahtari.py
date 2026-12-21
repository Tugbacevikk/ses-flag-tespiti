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


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    sutunlar = {c["name"] for c in insp.get_columns("cagrilar")}
    if "analiz_anahtari" not in sutunlar:
        with op.batch_alter_table("cagrilar") as t:
            t.add_column(sa.Column("analiz_anahtari", sa.String(200), nullable=True))
            t.create_unique_constraint("uq_cagrilar_analiz_anahtari", ["analiz_anahtari"])


def downgrade() -> None:
    with op.batch_alter_table("cagrilar") as t:
        t.drop_constraint("uq_cagrilar_analiz_anahtari", type_="unique")
        t.drop_column("analiz_anahtari")
