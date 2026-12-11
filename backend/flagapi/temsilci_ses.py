"""Temsilci sesini tanıma (mono kayıtta rolü TAHMİN yerine TANIMA ile bulmak).

Çağrı merkezinde temsilciler hep aynı kişilerdir. Her temsilciden kısa bir ses örneği (15–60 sn, telefon sesi
olabilir) alınır; sistem her çağrıda konuşmacı ayırmanın bulduğu kümelerin ses parmak izini (konuşmacı gömmesi,
konuşmacı ayırmadaki WeSpeaker modelinin aynısı) bu örneklerle karşılaştırır. Bir temsilciye yeterince benzeyen
küme TEMSİLCİ, diğerleri MÜŞTERİ olur; hangi temsilcinin konuştuğu da çağrıya yazılır (temsilci bazında rapor).
Hiçbir küme benzemezse (tanınmayan temsilci, kayıtsız ses) eski yol çalışır: kalıp + rol modeli + metin modeli.

    TEMSILCI_SESLERI=D:\\temsilci_sesleri          klasörde: ayse.wav, mehmet.wav  ya da  ayse\\1.wav, ayse\\2.wav
    TEMSILCI_SES_ESIK=0.5                          kosinüs benzerliği eşiği (aynı kişi ~0.6–0.8, farklı kişi ~0.0–0.4)

KVKK: ses örneği biyometrik veridir; temsilcinin açık rızası ve şirketin onayıyla toplanmalı, repoya GİRMEZ.
Örnek klasörde yalnız gömmeler bellekte tutulur, ses dosyası işlenmez/saklanmaz.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
SR = 16000
UZANTI = (".wav", ".flac", ".mp3", ".ogg", ".m4a")


def normal(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / max(float(np.linalg.norm(v)), 1e-9)


class Gommeci:
    """sherpa-onnx konuşmacı gömmesi (16 kHz mono float32 → birim vektör)."""

    def __init__(self, model: str, is_parcacigi: int = 2):
        import sherpa_onnx

        self.e = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=model, num_threads=is_parcacigi))

    def gomme(self, x: np.ndarray) -> np.ndarray | None:
        if x.size < SR * 1.0:  # 1 sn'den kısa seste parmak izi güvenilmez
            return None
        s = self.e.create_stream()
        s.accept_waveform(SR, np.ascontiguousarray(x, dtype=np.float32))
        s.input_finished()
        if not self.e.is_ready(s):
            return None
        return normal(np.array(self.e.compute(s)))


class TemsilciTanima:
    def __init__(self, gommeci, ornekler: dict[str, np.ndarray], esik: float = 0.5):
        """ornekler: {temsilci adı: birim gömme}."""
        self.gommeci, self.ornekler, self.esik = gommeci, ornekler, esik
        self._adlar = list(ornekler)
        self._matris = np.stack([ornekler[a] for a in self._adlar]) if ornekler else np.zeros((0, 1), np.float32)

    @classmethod
    def klasorden(cls, klasor: str, gomme_model: str, esik: float = 0.5, is_parcacigi: int = 2) -> TemsilciTanima:
        from .ses import oku

        gommeci = Gommeci(gomme_model, is_parcacigi)
        k = Path(klasor)
        dosyalar: dict[str, list[Path]] = {}
        for p in sorted(k.rglob("*")):
            if p.suffix.lower() in UZANTI:
                ad = p.parent.name if p.parent != k else p.stem
                dosyalar.setdefault(ad, []).append(p)
        ornekler = {}
        for ad, liste in dosyalar.items():
            g = [x for x in (gommeci.gomme(oku(str(p)).mean(axis=0)) for p in liste) if x is not None]
            if g:
                ornekler[ad] = normal(np.mean(g, axis=0))
            else:
                log.warning("temsilci sesi çok kısa ya da okunamadı: %s", ad)
        log.info("temsilci sesi tanıma: %d temsilci (%s)", len(ornekler), ", ".join(sorted(ornekler)))
        return cls(gommeci, ornekler, esik)

    def benzerlik(self, g: np.ndarray) -> tuple[str | None, float]:
        if not self._adlar:
            return None, 0.0
        s = self._matris @ g
        i = int(np.argmax(s))
        return self._adlar[i], float(s[i])

    def kumeleri_tani(self, ornekler: np.ndarray, bolutler, en_cok_sn: float = 40.0) -> dict[int, tuple[str | None, float]]:
        """Her konuşmacı kümesi için (en benzer temsilci, benzerlik). Kümenin en uzun bölütlerinden en çok
        en_cok_sn ses birleştirilir (kısa "evet"ler parmak izini bozmasın: 1 sn altı bölüt alınmaz)."""
        kumeler: dict[int, list] = {}
        for b in bolutler:
            kumeler.setdefault(b.konusmaci, []).append(b)
        out = {}
        for no, liste in kumeler.items():
            parca, toplam = [], 0.0
            for b in sorted(liste, key=lambda x: x.bit - x.bas, reverse=True):
                if b.bit - b.bas < 1.0 or toplam >= en_cok_sn:
                    continue
                parca.append(ornekler[int(b.bas * SR): int(b.bit * SR)])
                toplam += b.bit - b.bas
            g = self.gommeci.gomme(np.concatenate(parca)) if parca else None
            out[no] = self.benzerlik(g) if g is not None else (None, 0.0)
        return out

    def roller(self, tanima: dict[int, tuple[str | None, float]]) -> tuple[dict[int, str], dict | None]:
        """Küme → rol. Eşiği geçen en benzer küme TEMSİLCİ (birden çok temsilci kümesi: hepsi), gerisi MÜŞTERİ.
        Hiçbiri eşiği geçmezse ({}, None): eski yol (kalıp + modeller) karar verir."""
        tanınan = {no: (ad, s) for no, (ad, s) in tanima.items() if ad is not None and s >= self.esik}
        if not tanınan:
            return {}, None
        en = max(tanınan.items(), key=lambda x: x[1][1])
        if len(tanınan) == len(tanima) > 1:  # her küme "temsilci" çıktıysa müşteri de benziyor: yalnız açık farkla öndekiler
            tanınan = {no: v for no, v in tanınan.items() if v[1] >= en[1][1] - 0.1}
            if len(tanınan) == len(tanima):
                return {}, None  # ayırt edilemiyor: eski yol
        bilgi = {"ad": en[1][0], "benzerlik": round(en[1][1], 3),
                 "kumeler": {str(no): {"ad": ad, "benzerlik": round(s, 3)} for no, (ad, s) in tanima.items()}}
        return {no: "TEMSILCI" if no in tanınan else "MUSTERI" for no in tanima}, bilgi
