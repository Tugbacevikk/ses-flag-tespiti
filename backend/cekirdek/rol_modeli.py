"""Rol modeli: bir konuşma parçasını kimin söylediğini metinden tahmin eder (MUSTERI / TEMSILCI / SISTEM).

Konuşmacı ayırma sesi kişilere böler ama kimin müşteri olduğunu bilmez; telefon sesinde iki kişiyi de karıştırabilir.
Bu model "nasıl yardımcı olabilirim" → temsilci, "üç gündür internetim yok" → müşteri, "sıfır tuşuna basınız" → anons
gibi ayrımları kendi dil modelimizin üstünde öğrenir (eğitim: src/rol_egit.py). Kısa parçada ("evet", "tamam")
kararsızdır; o zaman sistem konuşmacı ayırmanın ve kalıpların kararını kullanır.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROLLER = ["MUSTERI", "TEMSILCI", "SISTEM"]


def stt_metni(metin: str) -> str:
    """Eğitim ve çalışma aynı biçimi görsün: küçük harf, noktalama yok (mihu çıktısı gibi)."""
    import re

    from .stt_bicimi import tr_kucuk

    return " ".join(tr_kucuk(w).replace("’", "'") for w in re.findall(r"[\w']+", metin))


class RolModeli:
    def __init__(self, klasor: str, onnx: str | None = "model-int8.onnx", max_uzunluk: int = 64):
        from transformers import AutoConfig, AutoTokenizer

        k = Path(klasor)
        self.tok = AutoTokenizer.from_pretrained(k)
        cfg = AutoConfig.from_pretrained(k)
        self.roller = [cfg.id2label[i] for i in range(len(cfg.id2label))]
        self.max_uzunluk = max_uzunluk
        self.oturum = None
        if onnx and (k / onnx).exists():
            import onnxruntime as ort

            self.oturum = ort.InferenceSession(str(k / onnx), providers=["CPUExecutionProvider"])
            self.girdiler = {i.name for i in self.oturum.get_inputs()}
        else:
            import torch
            from transformers import AutoModelForSequenceClassification

            self.torch = torch
            self.model = AutoModelForSequenceClassification.from_pretrained(k).eval()

    def olasiliklar(self, metinler: list[str]) -> np.ndarray:
        """metinler → (n, rol sayısı) olasılık."""
        if not metinler:
            return np.zeros((0, len(self.roller)))
        kod = self.tok([stt_metni(m) for m in metinler], truncation=True, max_length=self.max_uzunluk,
                       padding=True, return_tensors="np")
        if self.oturum is not None:
            logit = self.oturum.run(None, {k: v.astype(np.int64) for k, v in kod.items() if k in self.girdiler})[0]
        else:
            with self.torch.inference_mode():
                logit = self.model(**{k: self.torch.tensor(v) for k, v in kod.items()}).logits.numpy()
        e = np.exp(logit - logit.max(-1, keepdims=True))
        return e / e.sum(-1, keepdims=True)

    def tahmin(self, metinler: list[str]) -> list[tuple[str, float]]:
        p = self.olasiliklar(metinler)
        return [(self.roller[int(i)], float(x[i])) for x, i in zip(p, p.argmax(-1))]
