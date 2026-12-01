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
    r"teşekkür ederiz|kontrol ediyorum|yardımcı olayım|rica ederim efendim|hattan ayrılmayın|"
    r"(ekrandan|sistemden) (bilgilerinizi|kontrol)|bilgilerinize ulaş|probleminiz nedir|dinliyorum (beyefendi|hanımefendi)|"
    r"(beyefendi|hanımefendi) (ben|size)|hatta kalın|aktarıyorum|"
    # sesli yanıt sistemi (IVR) anonsları: müşteri değil
    r"tuşuna bas|tuşlayın|kayıt altına alın|değerli müşterimiz|müşteri temsilcisiyle görüşmek için|"
    r"hizmet kalitesi|bilgi almak için"
)
AJAN_YOGUNLUK = 2.0  # 100 kelimede en az bu kadar temsilci/IVR kalıbı → temsilci


@dataclass
class KonusmaBolutu:
    bas: float
    bit: float
    konusmaci: int

    def ornekler(self, kanal: np.ndarray, sr: int = 16000) -> np.ndarray:
        return kanal[int(self.bas * sr): int(self.bit * sr)]


class KonusmaciAyirici:
    def __init__(self, segment_model: str, gomme_model: str, is_parcacigi: int = 2, konusmaci_sayisi: int = 0,
                 esik: float = 0.3):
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


def birlestir(bolutler: list[KonusmaBolutu], bosluk: float = 1.5, en_uzun: float = 30.0) -> list[KonusmaBolutu]:
    """Aynı konuşmacının arası kısa (<=1,5 sn) bölütlerini birleştir: flag modeli tek tek 2-3 kelimelik
    parçalar yerine bütün cümleyi görsün («tutmuşlar kendi kafalarına göre … yapmışlar»). Çok uzunsa böl."""
    out: list[KonusmaBolutu] = []
    for b in sorted(bolutler, key=lambda x: x.bas):
        o = out[-1] if out else None
        if o and o.konusmaci == b.konusmaci and b.bas - o.bit <= bosluk and b.bit - o.bas <= en_uzun:
            o.bit = max(o.bit, b.bit)
        else:
            out.append(KonusmaBolutu(b.bas, b.bit, b.konusmaci))
    return out


def rolleri_bul(siralar: list[dict]) -> dict[int, str]:
    """siralar: [{"konusmaci_no", "metin", "bas"}] → {konusmaci_no: "TEMSILCI" | "MUSTERI" | "BILINMIYOR"}.

    Gerçek çağrıda tek müşteri, ama birden çok "temsilci" sesi olabilir: sesli yanıt sistemi (IVR), aktarılan ikinci
    temsilci. Konuşmacı ayırma da bir kişiyi birkaç kümeye bölebilir. Kural:
      - kalıp yoğunluğu yüksek (ya da en az 2 kalıp) kümeler TEMSİLCİ (IVR dahil);
      - kalanların en çok konuşanı MÜŞTERİ; kalıpsız diğer kümeler de MÜŞTERİ sayılır (bölünmüş müşteri olabilir:
        müşteri sözünü temsilciye verip flag kaçırmaktansa);
      - hiç kalıp yoksa (kanıt yok) ilk konuşan temsilci, gerisi müşteri.
    """
    nolar = sorted({s["konusmaci_no"] for s in siralar})
    if len(nolar) < 2:
        return {n: "BILINMIYOR" for n in nolar}
    kelime = {n: 0 for n in nolar}
    isabet = {n: 0 for n in nolar}
    for s in siralar:
        m = s["metin"].lower()
        kelime[s["konusmaci_no"]] += len(m.split())
        isabet[s["konusmaci_no"]] += len(TEMSILCI_KALIPLARI.findall(m))
    ajan = {n for n in nolar if isabet[n] >= 2 or 100 * isabet[n] / max(kelime[n], 1) >= AJAN_YOGUNLUK}
    if not ajan:
        ilk = min(siralar, key=lambda s: s["bas"])["konusmaci_no"]
        if not any(isabet.values()):
            return {n: "TEMSILCI" if n == ilk else "MUSTERI" for n in nolar}
        ajan = {max(nolar, key=lambda n: (isabet[n], n == ilk))}
    if ajan == set(nolar):  # herkes kalıp kullanmış: en az kullanan (yoğunluk) müşteri
        ajan.discard(min(nolar, key=lambda n: (isabet[n] / max(kelime[n], 1), -kelime[n])))
    return {n: "TEMSILCI" if n in ajan else "MUSTERI" for n in nolar}
