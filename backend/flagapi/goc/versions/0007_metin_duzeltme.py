"""Konuşma sırasının insan düzeltmesi (ses tanımanın yanlış yazdığı metin). Firma içi Whisper eğitiminin verisi
(K-041): düzeltilen sıranın sesi + düzeltilmiş metni firmanın sunucusunda eğitimde kullanılır.

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sutunlar = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("siralar")}
    if "duzeltme" not in sutunlar:
        with op.batch_alter_table("siralar") as t:
            t.add_column(sa.Column("duzeltme", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("siralar") as t:
        t.drop_column("duzeltme")
