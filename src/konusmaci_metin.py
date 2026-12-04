"""Metinden konuşmacı: konuşmanın kelime dizisini okuyup her kelimeyi kimin söylediğini tahmin eder
(MUSTERI / TEMSILCI / SISTEM). Eğitim: src/konusmaci_metin_egit.py (kendi dil modelimizin üstünde).

Konuşmacı ayırma sesten "burada kişi değişti" der ama telefon sesinde sınırı 1-2 kelime kaydırabilir, iki kişiyi
karıştırabilir. Bu model aynı yeri metinden görür: "…nasıl yardımcı olabilirim | ismim ilyas faturam…" geçişi,
soru-cevap akışı. Backend iki kanıtı birleştirir (flagapi.konusmaci.metinle_birlestir).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROLLER = ["MUSTERI", "TEMSILCI", "SISTEM"]


class KonusmaciMetinModeli:
    def __init__(self, klasor: str, onnx: str | None = "model-int8.onnx", pencere: int = 50, adim: int = 25,
                 max_uzunluk: int = 256):
        from transformers import AutoConfig, AutoTokenizer

        k = Path(klasor)
        self.tok = AutoTokenizer.from_pretrained(k)
        cfg = AutoConfig.from_pretrained(k)
        max_uzunluk = min(max_uzunluk, getattr(cfg, "max_position_embeddings", max_uzunluk))
        etiketler = [cfg.id2label[i] for i in range(len(cfg.id2label))]
        self.sira = [etiketler.index(r) for r in ROLLER]  # model çıktısını ROLLER sırasına diz
        self.pencere, self.adim, self.max_uzunluk = pencere, adim, max_uzunluk
        self.oturum = None
        if onnx and (k / onnx).exists():
            import onnxruntime as ort

            self.oturum = ort.InferenceSession(str(k / onnx), providers=["CPUExecutionProvider"])
            self.girdiler = {i.name for i in self.oturum.get_inputs()}
        else:
            import torch
            from transformers import AutoModelForTokenClassification

            self.torch = torch
            self.model = AutoModelForTokenClassification.from_pretrained(k).eval()

    def _pencere(self, kelimeler: list[str]) -> np.ndarray:
        kod = self.tok([kelimeler], is_split_into_words=True, truncation=True, max_length=self.max_uzunluk,
                       return_tensors="np")
        if self.oturum is not None:
            logit = self.oturum.run(None, {k: v.astype(np.int64) for k, v in kod.items() if k in self.girdiler})[0][0]
        else:
            with self.torch.inference_mode():
                logit = self.model(**{k: self.torch.tensor(v) for k, v in kod.items()}).logits[0].float().numpy()
        e = np.exp(logit - logit.max(-1, keepdims=True))
        p = (e / e.sum(-1, keepdims=True))[:, self.sira]
        out = np.full((len(kelimeler), len(ROLLER)), 1 / len(ROLLER))  # kırpılan sona düz olasılık
        onceki = None
        for j, w in enumerate(kod.word_ids(0)):
            if w is not None and w != onceki:
                out[w] = p[j]
            onceki = w
        return out

    def olasiliklar(self, kelimeler: list[str]) -> np.ndarray:
        """kelimeler → (n, 3) olasılık (ROLLER sırası). Uzun konuşma kayan pencerelerle; örtüşen yerler ortalanır."""
        n = len(kelimeler)
        if n == 0:
            return np.zeros((0, len(ROLLER)))
        toplam = np.zeros((n, len(ROLLER)))
        sayi = np.zeros(n)
        bas = 0
        while True:
            son = min(n, bas + self.pencere)
            toplam[bas:son] += self._pencere(kelimeler[bas:son])
            sayi[bas:son] += 1
            if son == n:
                break
            bas += self.adim
        return toplam / sayi[:, None]
