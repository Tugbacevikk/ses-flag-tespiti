"""Veritabanı tabloları (SQLAlchemy). SQLite ile başlar, aynı kodla PostgreSQL'e geçer.

cagrilar   : yüklenen çağrı dosyası ve durumu
isler      : bir çağrının analiz işi (deneme sayısı, hata)
siralar    : konuşma sıraları (konuşmacı, zaman, kelimeler + BILOU etiketleri)
flagler    : tespit edilen flag'ler (hangi model sürümü buldu)
incelemeler: insan incelemesi (flag doğru mu / yanlış mı / türü ne olmalı) — gerçek etiketli verinin kaynağı
flag_turleri, liste_ifadeleri: arayüzden tanımlanan özel flag türleri ve kelime listeleri (flagapi/listeler.py)
gorevler   : arka plan görevleri (yeniden flag'leme, listeleri uygulama, anlam önizleme); işçide çalışır (gorevler.py)
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine,
                        event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def simdi() -> datetime:
    return datetime.now(UTC)


def yeni_id() -> str:
    return uuid.uuid4().hex


class Taban(DeclarativeBase):
    pass


class Cagri(Taban):
    __tablename__ = "cagrilar"
    # analiz anahtarı benzersiz index ile (göç 0008 ile aynı ad): tablo yeniden kurulmadan eklenebilsin (K-051)
    __table_args__ = (Index("uq_cagrilar_analiz_anahtari", "analiz_anahtari", unique=True),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=yeni_id)
    dosya_adi: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    # "<sha256>:<STT modeli>": aynı ses aynı modelle bir kez işlenir. Eşzamanlı iki yüklemede ikinci kayıt veritabanı
    # kısıtına takılır (yarış yok). Hata ile biten çağrıda boşaltılır ki aynı dosya yeniden yüklenebilsin.
    analiz_anahtari: Mapped[str | None] = mapped_column(String(200))
    yol: Mapped[str] = mapped_column(Text)
    sure: Mapped[float | None] = mapped_column(Float)
    kanal_sayisi: Mapped[int | None] = mapped_column(Integer)
    # sirada | isleniyor | bitti | hata
    durum: Mapped[str] = mapped_column(String(16), default="sirada", index=True)
    hata: Mapped[str | None] = mapped_column(Text)
    stt_motoru: Mapped[str | None] = mapped_column(String(64))
    # topluluk sürümü uzun olabilir (altılı: ~210 karakter, K-047): sınırsız metin
    model_surumu: Mapped[str | None] = mapped_column(Text)
    ek_bilgi: Mapped[dict] = mapped_column(JSON, default=dict)  # santral/CRM metadata'sı
    olusturma: Mapped[datetime] = mapped_column(default=simdi, index=True)
    bitis: Mapped[datetime | None] = mapped_column()
    siralar: Mapped[list[Sira]] = relationship(back_populates="cagri", order_by="Sira.no",
                                                cascade="all, delete-orphan")
    flagler: Mapped[list[Flag]] = relationship(back_populates="cagri", order_by="Flag.bas",
                                                cascade="all, delete-orphan")


class Is(Taban):
    __tablename__ = "isler"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=yeni_id)
    cagri_id: Mapped[str] = mapped_column(ForeignKey("cagrilar.id", ondelete="CASCADE"), index=True)
    durum: Mapped[str] = mapped_column(String(16), default="sirada")
    deneme: Mapped[int] = mapped_column(Integer, default=0)
    hata: Mapped[str | None] = mapped_column(Text)
    olusturma: Mapped[datetime] = mapped_column(default=simdi)
    baslangic: Mapped[datetime | None] = mapped_column()
    bitis: Mapped[datetime | None] = mapped_column()
    sureler: Mapped[dict] = mapped_column(JSON, default=dict)  # adım başına saniye (ölçüm için)
    oncelik: Mapped[str | None] = mapped_column(String(8), nullable=True)  # "yuksek" | "normal"


class Sira(Taban):
    __tablename__ = "siralar"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cagri_id: Mapped[str] = mapped_column(ForeignKey("cagrilar.id", ondelete="CASCADE"), index=True)
    no: Mapped[int] = mapped_column(Integer)
    konusmaci: Mapped[str] = mapped_column(String(32))
    kanal: Mapped[int | None] = mapped_column(Integer)
    bas: Mapped[float] = mapped_column(Float)
    bit: Mapped[float] = mapped_column(Float)
    kelimeler: Mapped[list] = mapped_column(JSON)  # [{metin, bas, bit, etiket}]
    # insan düzeltmesi (K-041): {"metin": düzeltilmiş (maskeli), "stt": ses tanımanın yazdığı, "inceleyen", "zaman"}.
    # Kelime sayısı aynıysa kelimeler de güncellenir (flag'ler yeni metinle); değilse yalnız burada durur.
    duzeltme: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cagri: Mapped[Cagri] = relationship(back_populates="siralar")


class Flag(Taban):
    __tablename__ = "flagler"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cagri_id: Mapped[str] = mapped_column(ForeignKey("cagrilar.id", ondelete="CASCADE"), index=True)
    sira_no: Mapped[int] = mapped_column(Integer)
    tur: Mapped[str] = mapped_column(String(16), index=True)
    metin: Mapped[str] = mapped_column(Text)
    kelime_bas: Mapped[int] = mapped_column(Integer)
    kelime_bit: Mapped[int] = mapped_column(Integer)
    bas: Mapped[float] = mapped_column(Float)
    bit: Mapped[float] = mapped_column(Float)
    konusmaci: Mapped[str] = mapped_column(String(32))
    model_surumu: Mapped[str] = mapped_column(Text)
    # modelin bu flag'e güveni (0–1, kelimelerin ortalaması); sözlük/elle eklenen flag'de yok
    guven: Mapped[float | None] = mapped_column(Float, nullable=True)
    # konu (kural tabanlı, flagapi/altkategori.py): urun/hizmet/personel/fiyat/gecikme/kalite, abonelik/siparis/…
    alt_kategori: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    cagri: Mapped[Cagri] = relationship(back_populates="flagler")


class Inceleme(Taban):
    __tablename__ = "incelemeler"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cagri_id: Mapped[str] = mapped_column(ForeignKey("cagrilar.id", ondelete="CASCADE"), index=True)
    flag_id: Mapped[int | None] = mapped_column(ForeignKey("flagler.id", ondelete="SET NULL"))
    # dogru | yanlis | eksik (model kaçırdı, inceleyen ekledi) | tur_degisti
    karar: Mapped[str] = mapped_column(String(16))
    dogru_tur: Mapped[str | None] = mapped_column(String(16))
    sira_no: Mapped[int | None] = mapped_column(Integer)
    kelime_bas: Mapped[int | None] = mapped_column(Integer)
    kelime_bit: Mapped[int | None] = mapped_column(Integer)
    not_: Mapped[str | None] = mapped_column("not", Text)
    inceleyen: Mapped[str | None] = mapped_column(String(64))
    zaman: Mapped[datetime] = mapped_column(default=simdi)


class FlagTuruKaydi(Taban):
    """Şirketin arayüzden tanımladığı özel flag türü (yalnız kelime listesiyle bulunur; model eğitimi gerekmez)."""
    __tablename__ = "flag_turleri"
    kod: Mapped[str] = mapped_column(String(16), primary_key=True)  # BILOU'da kullanılan ad: "RAKIP_FIRMA"
    ad: Mapped[str] = mapped_column(String(64))
    renk: Mapped[str | None] = mapped_column(String(16), nullable=True)  # "#7c3aed"
    kimde: Mapped[str] = mapped_column(String(16), default="MUSTERI")  # MUSTERI | TEMSILCI | HEPSI
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturan: Mapped[str | None] = mapped_column(String(64), nullable=True)
    olusturma: Mapped[datetime] = mapped_column(default=simdi)
    # Anlamdan bul (K-031): türün Türkçe tanımı; doluysa ve ANLAM_MODELI açıksa liste dışı söyleyişler de aranır
    tanim: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # ipucu kelimeleri (virgülle): doluysa anlam flag'i yalnız bunlardan biri geçen cümlede konur (kesinlik, K-031)
    ipucu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # türe özel anlam eşiği (boşsa ANLAM_ESIK); önizlemede eşik dağılımına bakılarak seçilir
    anlam_esik: Mapped[float | None] = mapped_column(Float, nullable=True)
    # çelişen türler (virgülle kod): aynı konuşma sırasında bunlardan biri varsa bu türün flag'i konmaz
    # (Teşekkür + Şikâyet = alaycı teşekkür; 18.12 ölçümü)
    celisen: Mapped[str | None] = mapped_column(String(200), nullable=True)


class ListeIfadesi(Taban):
    """Bir türün kelime listesindeki ifade: tip "ara" (bulunca flag ekle) ya da "haric" (bulunca flag'i kaldır)."""
    __tablename__ = "liste_ifadeleri"
    __table_args__ = (UniqueConstraint("tur", "tip", "ifade"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tur: Mapped[str] = mapped_column(String(16), index=True)
    tip: Mapped[str] = mapped_column(String(8))
    ifade: Mapped[str] = mapped_column(String(200))  # katlanmış, noktalamasız (listeler.ifade_normal)
    yazilis: Mapped[str] = mapped_column(String(200))  # kullanıcının yazdığı hâli (arayüzde gösterilir)
    ekleyen: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zaman: Mapped[datetime] = mapped_column(default=simdi)


class Gorev(Taban):
    """Çağrı analizi dışındaki ağır işler (flagapi/gorevler.py). API yalnız kaydı açıp kuyruğa koyar; işi işçi
    yapar ve ilerlemeyi buraya yazar. Böylece API model yüklemez, ilerleme yeniden başlatmaya dayanır ve birden çok
    API kopyası aynı durumu görür."""
    __tablename__ = "gorevler"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=yeni_id)
    tur: Mapped[str] = mapped_column(String(32), index=True)  # yeniden_flagle | hepsini_flagle | liste_uygula | anlam_onizle
    durum: Mapped[str] = mapped_column(String(16), default="sirada", index=True)  # sirada | calisiyor | bitti | hata
    parametre: Mapped[dict] = mapped_column(JSON, default=dict)
    ilerleme: Mapped[dict] = mapped_column(JSON, default=dict)
    sonuc: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    hata: Mapped[str | None] = mapped_column(Text, nullable=True)
    deneme: Mapped[int] = mapped_column(Integer, default=0)
    baslatan: Mapped[str | None] = mapped_column(String(64), nullable=True)
    olusturma: Mapped[datetime] = mapped_column(default=simdi, index=True)
    baslangic: Mapped[datetime | None] = mapped_column(nullable=True)
    bitis: Mapped[datetime | None] = mapped_column(nullable=True)


class SistemAyari(Taban):
    """Arayüzden değiştirilen canlı ayar (flagapi/canli_ayar.py): ortam değişkenindeki değeri ezer, yeniden başlatma
    gerekmez. Satır yoksa ortam değişkeni/varsayılan geçerlidir."""
    __tablename__ = "sistem_ayarlari"
    anahtar: Mapped[str] = mapped_column(String(48), primary_key=True)
    deger: Mapped[str] = mapped_column(String(200))  # JSON
    degistiren: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zaman: Mapped[datetime] = mapped_column(default=simdi)


class IslemGecmisi(Taban):
    """Audit log: kim, ne zaman, hangi değiştirme isteğini yaptı (okuma istekleri yazılmaz); reddedilen girişler de."""
    __tablename__ = "islem_gecmisi"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zaman: Mapped[datetime] = mapped_column(default=simdi, index=True)
    kullanici: Mapped[str | None] = mapped_column(String(64), index=True)
    rol: Mapped[str | None] = mapped_column(String(16))
    yontem: Mapped[str] = mapped_column(String(8))
    yol: Mapped[str] = mapped_column(String(255))
    durum_kodu: Mapped[int] = mapped_column(Integer)
    ip: Mapped[str | None] = mapped_column(String(64))
    cagri_id: Mapped[str | None] = mapped_column(String(32), index=True)


def baglan(db_url: str):
    """(engine, oturum fabrikası) döner ve tabloları oluşturur."""
    # PostgreSQL: oturum saat dilimi UTC'ye sabit. Zamanlar UTC yazılıp okunur; sunucu yerel saatteyse (ör. Europe/Istanbul)
    # TIMESTAMP sütununa yerel saat yazılır ve yaş hesapları (bayat görev, saklama süresi) saat farkı kadar kayardı.
    kw = ({"connect_args": {"check_same_thread": False}} if db_url.startswith("sqlite")
          else {"pool_pre_ping": True, "connect_args": {"options": "-c timezone=UTC"}})
    motor = create_engine(db_url, **kw)
    if db_url.startswith("sqlite"):
        @event.listens_for(motor, "connect")
        def _sqlite_ayar(baglanti, _):  # yabancı anahtarlar + eşzamanlı okuma
            c = baglanti.cursor()
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            c.close()
    from .gocler import goc_uygula

    goc_uygula(motor)  # sürümlü göç (Alembic): yeni kurulum, eski kurulum ve yükseltme (gocler.py)
    return motor, sessionmaker(motor, expire_on_commit=False)


def eksik_sutunlari_ekle(baglanti) -> list[str]:
    """Göç öncesi (sürüm bilgisi olmayan) kurulumu taban şemaya tamamlarken: modelde olup veritabanında olmayan boş
    bırakılabilir sütunları ALTER TABLE ile ekler (SQLite ve PostgreSQL). Eklenenleri döner. Yalnız gocler.py kullanır;
    yeni değişiklikler göç dosyasıyla gelir."""
    from contextlib import nullcontext

    from sqlalchemy import inspect

    denetci, eklenen = inspect(baglanti), []
    with (baglanti.begin() if hasattr(baglanti, "dispose") else nullcontext(baglanti)) as b:
        for tablo in Taban.metadata.sorted_tables:
            if not denetci.has_table(tablo.name):
                continue
            var = {s["name"] for s in denetci.get_columns(tablo.name)}
            for sutun in tablo.columns:
                if sutun.name in var or not sutun.nullable:
                    continue
                tur = sutun.type.compile(dialect=b.dialect)
                b.exec_driver_sql(f'ALTER TABLE {tablo.name} ADD COLUMN {sutun.name} {tur}')
                eklenen.append(f"{tablo.name}.{sutun.name}")
    return eklenen
