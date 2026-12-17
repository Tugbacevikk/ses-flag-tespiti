"""Taban: v1.0 şeması (16.12.2026 modelinden otomatik üretildi). Bundan sonra her model değişikliği yeni bir göç ister.

Revision ID: 0001
Revises: 
Create Date: 2026-12-17 10:21:39.448966
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table('cagrilar',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('dosya_adi', sa.String(length=255), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('yol', sa.Text(), nullable=False),
    sa.Column('sure', sa.Float(), nullable=True),
    sa.Column('kanal_sayisi', sa.Integer(), nullable=True),
    sa.Column('durum', sa.String(length=16), nullable=False),
    sa.Column('hata', sa.Text(), nullable=True),
    sa.Column('stt_motoru', sa.String(length=64), nullable=True),
    sa.Column('model_surumu', sa.String(length=128), nullable=True),
    sa.Column('ek_bilgi', sa.JSON(), nullable=False),
    sa.Column('olusturma', sa.DateTime(), nullable=False),
    sa.Column('bitis', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('cagrilar', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cagrilar_durum'), ['durum'], unique=False)
        batch_op.create_index(batch_op.f('ix_cagrilar_olusturma'), ['olusturma'], unique=False)
        batch_op.create_index(batch_op.f('ix_cagrilar_sha256'), ['sha256'], unique=False)

    op.create_table('flag_turleri',
    sa.Column('kod', sa.String(length=16), nullable=False),
    sa.Column('ad', sa.String(length=64), nullable=False),
    sa.Column('renk', sa.String(length=16), nullable=True),
    sa.Column('kimde', sa.String(length=16), nullable=False),
    sa.Column('aktif', sa.Boolean(), nullable=False),
    sa.Column('olusturan', sa.String(length=64), nullable=True),
    sa.Column('olusturma', sa.DateTime(), nullable=False),
    sa.Column('tanim', sa.String(length=300), nullable=True),
    sa.Column('ipucu', sa.String(length=500), nullable=True),
    sa.Column('anlam_esik', sa.Float(), nullable=True),
    sa.PrimaryKeyConstraint('kod')
    )
    op.create_table('gorevler',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('tur', sa.String(length=32), nullable=False),
    sa.Column('durum', sa.String(length=16), nullable=False),
    sa.Column('parametre', sa.JSON(), nullable=False),
    sa.Column('ilerleme', sa.JSON(), nullable=False),
    sa.Column('sonuc', sa.JSON(), nullable=True),
    sa.Column('hata', sa.Text(), nullable=True),
    sa.Column('deneme', sa.Integer(), nullable=False),
    sa.Column('baslatan', sa.String(length=64), nullable=True),
    sa.Column('olusturma', sa.DateTime(), nullable=False),
    sa.Column('baslangic', sa.DateTime(), nullable=True),
    sa.Column('bitis', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('gorevler', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_gorevler_durum'), ['durum'], unique=False)
        batch_op.create_index(batch_op.f('ix_gorevler_olusturma'), ['olusturma'], unique=False)
        batch_op.create_index(batch_op.f('ix_gorevler_tur'), ['tur'], unique=False)

    op.create_table('islem_gecmisi',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('zaman', sa.DateTime(), nullable=False),
    sa.Column('kullanici', sa.String(length=64), nullable=True),
    sa.Column('rol', sa.String(length=16), nullable=True),
    sa.Column('yontem', sa.String(length=8), nullable=False),
    sa.Column('yol', sa.String(length=255), nullable=False),
    sa.Column('durum_kodu', sa.Integer(), nullable=False),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('cagri_id', sa.String(length=32), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('islem_gecmisi', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_islem_gecmisi_cagri_id'), ['cagri_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_islem_gecmisi_kullanici'), ['kullanici'], unique=False)
        batch_op.create_index(batch_op.f('ix_islem_gecmisi_zaman'), ['zaman'], unique=False)

    op.create_table('liste_ifadeleri',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('tur', sa.String(length=16), nullable=False),
    sa.Column('tip', sa.String(length=8), nullable=False),
    sa.Column('ifade', sa.String(length=200), nullable=False),
    sa.Column('yazilis', sa.String(length=200), nullable=False),
    sa.Column('ekleyen', sa.String(length=64), nullable=True),
    sa.Column('zaman', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tur', 'tip', 'ifade')
    )
    with op.batch_alter_table('liste_ifadeleri', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_liste_ifadeleri_tur'), ['tur'], unique=False)

    op.create_table('flagler',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('cagri_id', sa.String(length=32), nullable=False),
    sa.Column('sira_no', sa.Integer(), nullable=False),
    sa.Column('tur', sa.String(length=16), nullable=False),
    sa.Column('metin', sa.Text(), nullable=False),
    sa.Column('kelime_bas', sa.Integer(), nullable=False),
    sa.Column('kelime_bit', sa.Integer(), nullable=False),
    sa.Column('bas', sa.Float(), nullable=False),
    sa.Column('bit', sa.Float(), nullable=False),
    sa.Column('konusmaci', sa.String(length=32), nullable=False),
    sa.Column('model_surumu', sa.String(length=128), nullable=False),
    sa.Column('guven', sa.Float(), nullable=True),
    sa.Column('alt_kategori', sa.String(length=16), nullable=True),
    sa.ForeignKeyConstraint(['cagri_id'], ['cagrilar.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('flagler', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_flagler_alt_kategori'), ['alt_kategori'], unique=False)
        batch_op.create_index(batch_op.f('ix_flagler_cagri_id'), ['cagri_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_flagler_tur'), ['tur'], unique=False)

    op.create_table('isler',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('cagri_id', sa.String(length=32), nullable=False),
    sa.Column('durum', sa.String(length=16), nullable=False),
    sa.Column('deneme', sa.Integer(), nullable=False),
    sa.Column('hata', sa.Text(), nullable=True),
    sa.Column('olusturma', sa.DateTime(), nullable=False),
    sa.Column('baslangic', sa.DateTime(), nullable=True),
    sa.Column('bitis', sa.DateTime(), nullable=True),
    sa.Column('sureler', sa.JSON(), nullable=False),
    sa.Column('oncelik', sa.String(length=8), nullable=True),
    sa.ForeignKeyConstraint(['cagri_id'], ['cagrilar.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('isler', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_isler_cagri_id'), ['cagri_id'], unique=False)

    op.create_table('siralar',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('cagri_id', sa.String(length=32), nullable=False),
    sa.Column('no', sa.Integer(), nullable=False),
    sa.Column('konusmaci', sa.String(length=32), nullable=False),
    sa.Column('kanal', sa.Integer(), nullable=True),
    sa.Column('bas', sa.Float(), nullable=False),
    sa.Column('bit', sa.Float(), nullable=False),
    sa.Column('kelimeler', sa.JSON(), nullable=False),
    sa.ForeignKeyConstraint(['cagri_id'], ['cagrilar.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('siralar', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_siralar_cagri_id'), ['cagri_id'], unique=False)

    op.create_table('incelemeler',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('cagri_id', sa.String(length=32), nullable=False),
    sa.Column('flag_id', sa.Integer(), nullable=True),
    sa.Column('karar', sa.String(length=16), nullable=False),
    sa.Column('dogru_tur', sa.String(length=16), nullable=True),
    sa.Column('sira_no', sa.Integer(), nullable=True),
    sa.Column('kelime_bas', sa.Integer(), nullable=True),
    sa.Column('kelime_bit', sa.Integer(), nullable=True),
    sa.Column('not', sa.Text(), nullable=True),
    sa.Column('inceleyen', sa.String(length=64), nullable=True),
    sa.Column('zaman', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['cagri_id'], ['cagrilar.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['flag_id'], ['flagler.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('incelemeler', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_incelemeler_cagri_id'), ['cagri_id'], unique=False)




def downgrade() -> None:

    with op.batch_alter_table('incelemeler', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_incelemeler_cagri_id'))

    op.drop_table('incelemeler')
    with op.batch_alter_table('siralar', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_siralar_cagri_id'))

    op.drop_table('siralar')
    with op.batch_alter_table('isler', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_isler_cagri_id'))

    op.drop_table('isler')
    with op.batch_alter_table('flagler', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_flagler_tur'))
        batch_op.drop_index(batch_op.f('ix_flagler_cagri_id'))
        batch_op.drop_index(batch_op.f('ix_flagler_alt_kategori'))

    op.drop_table('flagler')
    with op.batch_alter_table('liste_ifadeleri', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_liste_ifadeleri_tur'))

    op.drop_table('liste_ifadeleri')
    with op.batch_alter_table('islem_gecmisi', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_islem_gecmisi_zaman'))
        batch_op.drop_index(batch_op.f('ix_islem_gecmisi_kullanici'))
        batch_op.drop_index(batch_op.f('ix_islem_gecmisi_cagri_id'))

    op.drop_table('islem_gecmisi')
    with op.batch_alter_table('gorevler', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_gorevler_tur'))
        batch_op.drop_index(batch_op.f('ix_gorevler_olusturma'))
        batch_op.drop_index(batch_op.f('ix_gorevler_durum'))

    op.drop_table('gorevler')
    op.drop_table('flag_turleri')
    with op.batch_alter_table('cagrilar', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_cagrilar_sha256'))
        batch_op.drop_index(batch_op.f('ix_cagrilar_olusturma'))
        batch_op.drop_index(batch_op.f('ix_cagrilar_durum'))

    op.drop_table('cagrilar')

