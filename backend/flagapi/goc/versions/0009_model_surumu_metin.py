"""model_surumu sütunları sınırsız metin: altılı topluluğun sürüm adı (6 klasör adı + 6 özet) 207 karakter,
eski sınır 128'di. SQLite sınırı uygulamaz; PostgreSQL'de çağrı kaydı "value too long" ile düşüyordu (K-047).

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SUTUNLAR = (("cagrilar", True), ("flagler", False))


def upgrade() -> None:
    for tablo, bos_olabilir in SUTUNLAR:
        with op.batch_alter_table(tablo) as t:
            t.alter_column("model_surumu", type_=sa.Text(), existing_nullable=bos_olabilir)


def downgrade() -> None:
    for tablo, bos_olabilir in SUTUNLAR:
        with op.batch_alter_table(tablo) as t:
            t.alter_column("model_surumu", type_=sa.String(128), existing_nullable=bos_olabilir)
