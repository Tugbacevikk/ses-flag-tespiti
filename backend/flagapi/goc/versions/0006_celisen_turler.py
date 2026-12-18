"""Özel flag türlerine "çelişen türler" (aynı konuşma sırasında bu türlerden biri varsa özel tür flag'lenmez;
ör. Teşekkür + Şikâyet = alaycı teşekkür).

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # create_all ile kurulan yeni veritabanında sütun zaten vardır
    sutunlar = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("flag_turleri")}
    if "celisen" not in sutunlar:
        with op.batch_alter_table("flag_turleri") as t:
            t.add_column(sa.Column("celisen", sa.String(length=200), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("flag_turleri") as t:
        t.drop_column("celisen")
