"""API uçları, alanlara bölünmüş (her modül bir APIRouter kurar):

    cagrilar.py  çağrı yükleme, transkript, düzeltme, inceleme, yeniden flag'leme, iş durumu
    arama.py     Flag Arama ve özet rapor
    listeler.py  özel flag türleri, kelime listeleri, listeleri uygulama, anlamdan bul önizleme
    veri.py      Veri İnceleme dosyaları
    sistem.py    sağlık, metrikler, işlem geçmişi, bakım, arka plan görevleri

Ortak durum ve yardımcılar Baglam'da (uygulama_kur bir kez kurar). Uçlar model yüklemez: ağır işler
gorevler.py üzerinden kuyruğa gider ve işçide çalışır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from ..ayarlar import Ayarlar
from ..db import Cagri, Flag, FlagTuruKaydi, Gorev
from ..gorevler import gorev_ac, gorev_bekle, gorev_ozet
from ..listeler import YERLESIK
from ..yetki import aktif_kullanici


def motor_turu(stt_ad: str) -> str:
    """Kayıttaki STT adı ("whisper:large-v3-turbo", "mihu-turkish-stt-66m-v2") → ayardaki motor adı."""
    return stt_ad.split(":")[0].split("-")[0]


def cagri_ozet(c: Cagri, sayilar: dict[str, int] | None = None) -> dict:
    return {"id": c.id, "dosya": c.dosya_adi, "durum": c.durum, "hata": c.hata, "sure": c.sure,
            "kanal_sayisi": c.kanal_sayisi, "stt_motoru": c.stt_motoru, "model_surumu": c.model_surumu,
            "olusturma": c.olusturma.isoformat(), "bitis": c.bitis.isoformat() if c.bitis else None,
            "flag_sayilari": sayilar if sayilar is not None else {}, "ek_bilgi": c.ek_bilgi}


@dataclass
class Baglam:
    a: Ayarlar
    Oturum: object
    kuyruk: object
    isleyici: object | None  # yalnız yerel (thread) modda; Redis modunda modeller işçide
    sayac: object
    kullanicilar: list = field(default_factory=list)

    @property
    def simdiki_stt(self) -> str | None:
        return self.isleyici.stt.ad if self.isleyici is not None else None

    def ayni_stt(self, kayit: str | None) -> bool:
        if kayit is None:
            return True
        return kayit == self.simdiki_stt if self.simdiki_stt else motor_turu(kayit) == self.a.stt

    def anlam_acik(self) -> bool:
        return self.isleyici.anlam.acik if self.isleyici is not None else bool(self.a.anlam_modeli)

    def turler(self, s) -> set[str]:
        return set(YERLESIK) | set(s.scalars(select(FlagTuruKaydi.kod)))

    def cagri(self, s, cagri_id: str) -> Cagri:
        c = s.get(Cagri, cagri_id)
        if c is None:
            raise HTTPException(404, "çağrı bulunamadı")
        return c

    def flag_sayilari(self, s, cagri_ids: list[str]) -> dict[str, dict[str, int]]:
        sonuc: dict[str, dict[str, int]] = {i: {} for i in cagri_ids}
        if cagri_ids:
            for cid, tur, n in s.execute(select(Flag.cagri_id, Flag.tur, func.count())
                                         .where(Flag.cagri_id.in_(cagri_ids)).group_by(Flag.cagri_id, Flag.tur)):
                sonuc[cid][tur] = n
        return sonuc

    # ------------------------------------------------------------ arka plan görevleri
    def gorev(self, tur: str, parametre: dict | None = None, ilerleme: dict | None = None) -> str:
        return gorev_ac(self.Oturum, self.kuyruk, tur, parametre, aktif_kullanici.get(), ilerleme)

    def gorev_sonucu(self, gorev_id: str, bekle_sn: float, hata_kodu: int = 500):
        """Görevi en çok bekle_sn bekler: bittiyse sonucu, hata verdiyse HTTP hatası, sürüyorsa 202 + görev kimliği
        (arayüz GET /api/gorevler/{id} ile izler). Kısa işler eskisi gibi tek istekte cevaplanır."""
        g: Gorev | None = gorev_bekle(self.Oturum, gorev_id, bekle_sn)
        if g is not None and g.durum == "bitti":
            return g.sonuc
        if g is not None and g.durum == "hata":
            raise HTTPException(hata_kodu, g.hata or "görev başarısız")
        return JSONResponse({"gorev_id": gorev_id, "durum": g.durum if g else "sirada",
                             "gorev": gorev_ozet(g) if g else None}, status_code=202)
