"""API uçları, alanlara bölünmüş (her modül bir APIRouter kurar):

    cagrilar.py     çağrı yükleme, liste, transkript, ses, silme, iş durumu
    duzeltmeler.py  insan düzeltmeleri: konuşmacı/rol, satır böl/birleştir, metin, flag, inceleme, yeniden flag'leme
    arama.py     Flag Arama ve özet rapor
    listeler.py  özel flag türleri, kelime listeleri, listeleri uygulama, anlamdan bul önizleme
    veri.py      Veri İnceleme dosyaları
    sistem.py    sağlık, metrikler, işlem geçmişi, bakım, arka plan görevleri

Ortak durum ve yardımcılar Baglam'da (uygulama_kur bir kez kurar). Uçlar model yüklemez: ağır işler
gorevler.py üzerinden kuyruğa gider ve işçide çalışır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from ..ayarlar import Ayarlar
from ..db import Cagri, Flag, FlagTuruKaydi, Gorev, Inceleme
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

    def transkript(self, cagri_id: str) -> dict:
        """Çağrının konuşma sıraları (düzeltilmiş metin dahil) ve yapılan düzeltmeler; analiz bitmediyse 409.
        Transkript ucu ve düzeltme uçları (düzeltmeden sonraki hâli döndürmek için) kullanır."""
        with self.Oturum() as s:
            c = self.cagri(s, cagri_id)
            if c.durum != "bitti":
                raise HTTPException(409, f"analiz bitmedi (durum: {c.durum})")
            return {"dosya": c.dosya_adi, "sure": c.sure or 0, "stt_motoru": c.stt_motoru,
                    "ses_var": Path(c.yol).exists(),
                    "model_surumu": c.model_surumu,
                    "siralar": [{"no": x.no, "konusmaci": x.konusmaci, "kanal": x.kanal, "bas": x.bas,
                                 "bit": x.bit, "kelimeler": x.kelimeler,
                                 **({"duzeltme": x.duzeltme} if x.duzeltme else {})} for x in c.siralar],
                    "duzeltmeler": [{"karar": i.karar, "sira_no": i.sira_no, "kelime_bas": i.kelime_bas,
                                     "kelime_bit": i.kelime_bit, "dogru_tur": i.dogru_tur}
                                    for i in s.scalars(select(Inceleme).where(Inceleme.cagri_id == c.id)
                                                       .order_by(Inceleme.id))]}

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
