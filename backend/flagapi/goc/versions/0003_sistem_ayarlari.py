"""Canlı sistem ayarları tablosu (arayüzden değiştirilen eşik ve anahtarlar, flagapi/canli_ayar.py).

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # göçten önceki kurulum (gocler.goc_uygula): tablolar create_all ile kurulup taban olarak işaretlenir, sonra
    # yükseltilir; tablo o sırada kurulmuş olabilir
    if "sistem_ayarlari" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "sistem_ayarlari",
        sa.Column("anahtar", sa.String(length=48), nullable=False),
        sa.Column("deger", sa.String(length=200), nullable=False),
        sa.Column("degistiren", sa.String(length=64), nullable=True),
        sa.Column("zaman", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("anahtar"),
    )


def downgrade() -> None:
    op.drop_table("sistem_ayarlari")
