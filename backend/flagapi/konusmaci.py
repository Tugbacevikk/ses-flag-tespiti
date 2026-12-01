"""Tek kanallı (mono) kayıtta konuşmacı ayırma ve rol bulma.

Stereo santral kaydında kanal = konuşmacı (K-003). Mono kayıtta kim konuştu bilinmez; temsilcinin
"iptal talebinizi aldım" sözü de flag olurdu. Bu modül:
  1) sherpa-onnx OfflineSpeakerDiarization (pyannote segmentation-3.0 + konuşmacı gömmesi, CPU) ile
     "kim ne zaman konuştu" bölütlerini çıkarır (konuşmacı sayısı benzerlik eşiğiyle bulunur; tek kişiyse bölmez);
  2) STT'den sonra hangi konuşmacının TEMSİLCİ olduğunu kalıp ifadelerden bulur
     ("nasıl yardımcı olabilirim", "kaydınızı aldım", "iyi günler dilerim" ...). Kanıt yoksa ilk konuşan temsilci
     sayılır (gelen çağrıda karşılayan temsilcidir).
Modeller verilmezse (DIARIZASYON_SEGMENT / DIARIZASYON_GOMME) mono kayıt eskisi gibi tek rol (MONO_ROL) olur.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

TEMSILCI_KALIPLARI = re.compile(
    r"nasıl yardımcı olabilirim|size nasıl yardımcı|hoş geldiniz|ben \w+ size|müşteri hizmetleri(nden|ne hoş)|"
    r"kaydınızı (aldım|oluşturdum|açtım)|talebinizi (aldım|ilet|oluştur)|bilgilerinizi (alabilir|doğrula)|"
    r"anlayışınız için|beklettiğim için|başka bir (isteğiniz|sorunuz) var mı|iyi günler dilerim|"
    r"teşekkür ederiz|kontrol ediyorum|yardımcı olayım|rica ederim efendim|hattan ayrılmayın"
)


@dataclass
class KonusmaBolutu:
    bas: float
    bit: float
    konusmaci: int

    def ornekler(self, kanal: np.ndarray, sr: int = 16000) -> np.ndarray:
        return kanal[int(self.bas * sr): int(self.bit * sr)]


class KonusmaciAyirici:
    def __init__(self, segment_model: str, gomme_model: str, is_parcacigi: int = 2, konusmaci_sayisi: int = 0,
                 esik: float = 0.2):
        """konusmaci_sayisi 0: sayı benzerlik eşiğiyle kendiliğinden bulunur (tek kişilik kayıt 2'ye bölünmesin);
        3+ küme çıkarsa temsilci yine kalıplardan seçilir, gerisi müşteri sayılır."""
        import sherpa_onnx

        for p in (segment_model, gomme_model):
            if not Path(p).exists():
                raise FileNotFoundError(f"konuşmacı ayırma modeli yok: {p}")
        config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=segment_model),
                num_threads=is_parcacigi),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=gomme_model, num_threads=is_parcacigi),
            clustering=(sherpa_onnx.FastClusteringConfig(num_clusters=konusmaci_sayisi) if konusmaci_sayisi > 0
                        else sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=esik)),
            min_duration_on=0.3, min_duration_off=0.5)
        if not config.validate():
            raise ValueError("konuşmacı ayırma ayarı geçersiz")
        self.sd = sherpa_onnx.OfflineSpeakerDiarization(config)

    def ayir(self, ornekler: np.ndarray) -> list[KonusmaBolutu]:
        sonuc = self.sd.process(np.ascontiguousarray(ornekler, dtype=np.float32)).sort_by_start_time()
        return birlestir([KonusmaBolutu(round(r.start, 3), round(r.end, 3), int(r.speaker)) for r in sonuc])


def birlestir(bolutler: list[KonusmaBolutu], bosluk: float = 0.6, en_uzun: float = 30.0) -> list[KonusmaBolutu]:
    """Aynı konuşmacının arası kısa bölütlerini birleştir (STT'ye anlamlı sıralar gitsin); çok uzunsa böl."""
    out: list[KonusmaBolutu] = []
    for b in sorted(bolutler, key=lambda x: x.bas):
        o = out[-1] if out else None
        if o and o.konusmaci == b.konusmaci and b.bas - o.bit <= bosluk and b.bit - o.bas <= en_uzun:
            o.bit = max(o.bit, b.bit)
        else:
            out.append(KonusmaBolutu(b.bas, b.bit, b.konusmaci))
    return out


def rolleri_bul(siralar: list[dict]) -> dict[int, str]:
    """siralar: [{"konusmaci_no", "metin", "bas"}] → {konusmaci_no: "TEMSILCI" | "MUSTERI"}."""
    nolar = sorted({s["konusmaci_no"] for s in siralar})
    if len(nolar) < 2:
        return {n: "BILINMIYOR" for n in nolar}
    puan = {n: 0 for n in nolar}
    for s in siralar:
        puan[s["konusmaci_no"]] += len(TEMSILCI_KALIPLARI.findall(s["metin"].lower()))
    ilk = min(siralar, key=lambda s: s["bas"])["konusmaci_no"]
    temsilci = max(nolar, key=lambda n: (puan[n], n == ilk))
    return {n: "TEMSILCI" if n == temsilci else "MUSTERI" for n in nolar}
