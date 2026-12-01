"""Eğitilmiş flag modelini çalıştırır. Hem HuggingFace klasörü hem ONNX dosyası ile çalışır.

    from tahmin import FlagModeli
    m = FlagModeli("modeller/flag-model", onnx="model-int8.onnx")   # ya da onnx=None → PyTorch
    m.flagler("aboneliğimi iptal etmek istiyorum, üç gündür internet yok")

Komut satırından deneme:
    python src/tahmin.py modeller/flag-model "faturama fazladan para yansımış, salak sistem"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans, tokenize  # noqa: E402
from toparla import toparla  # noqa: E402


class FlagModeli:
    def __init__(self, klasor: str, onnx: str | None = None, max_uzunluk: int = 128, cpu_is_parcacigi: int = 0,
                 toparla: bool = True, toparla_bosluk: int = 2):
        from transformers import AutoConfig, AutoTokenizer

        self.klasor = Path(klasor)
        self.tokenizer = AutoTokenizer.from_pretrained(klasor)
        self.id2etiket = {int(k): v for k, v in AutoConfig.from_pretrained(klasor).id2label.items()}
        self.max_uzunluk = max_uzunluk
        self.toparla_bosluk = toparla_bosluk
        self.toparla = toparla  # bölünen flag'leri birleştir, dolgu kırıntılarını at (src/toparla.py)
        self.oturum = None
        self.model = None
        if onnx:
            import onnxruntime as ort

            yol = self.klasor / onnx if not Path(onnx).is_absolute() else Path(onnx)
            ayar = ort.SessionOptions()
            if cpu_is_parcacigi:
                ayar.intra_op_num_threads = cpu_is_parcacigi
            self.oturum = ort.InferenceSession(str(yol), ayar, providers=["CPUExecutionProvider"])
            self.girdiler = {i.name for i in self.oturum.get_inputs()}
        else:
            import torch
            from transformers import AutoModelForTokenClassification

            self.torch = torch
            self.model = AutoModelForTokenClassification.from_pretrained(klasor).eval()

    def _logits(self, kod) -> np.ndarray:
        if self.oturum is not None:
            girdi = {k: np.asarray(v, dtype=np.int64) for k, v in kod.items() if k in self.girdiler}
            return self.oturum.run(None, girdi)[0]
        with self.torch.inference_mode():
            return self.model(**{k: self.torch.tensor(v) for k, v in kod.items()}).logits.numpy()

    def etiketle(self, cumleler: list[list[str]]) -> list[list[str]]:
        """Kelime listeleri → kelime başına BILOU etiketi (toplu işler)."""
        if not cumleler:
            return []
        kod = self.tokenizer(cumleler, is_split_into_words=True, truncation=True,
                             max_length=self.max_uzunluk, padding=True)
        tahmin = self._logits(dict(kod)).argmax(-1)
        sonuc = []
        for i, kelimeler in enumerate(cumleler):
            et = ["O"] * len(kelimeler)  # kırpılan uzun cümlenin sonu O kalır
            onceki = None
            for j, w in enumerate(kod.word_ids(i)):
                if w is not None and w != onceki:
                    et[w] = self.id2etiket[int(tahmin[i][j])]
                onceki = w
            sonuc.append(toparla(kelimeler, et, self.toparla_bosluk) if self.toparla else et)
        return sonuc

    def flagler(self, metin: str) -> list[dict]:
        """Ham metin → flag listesi (tür, metin, kelime aralığı, karakter aralığı)."""
        parcalar = tokenize(metin)
        if not parcalar:
            return []
        kelimeler = [p[0] for p in parcalar]
        spanlar = bilou_to_spans(kelimeler, self.etiketle([kelimeler])[0])
        for s in spanlar:
            s["bas_kar"], s["bit_kar"] = parcalar[s["bas"]][1], parcalar[s["bit"]][2]
            s["metin"] = metin[s["bas_kar"]: s["bit_kar"]]
        return spanlar


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("metin", nargs="+")
    ap.add_argument("--onnx", help="ör. model-int8.onnx (klasöre göre)")
    a = ap.parse_args()
    m = FlagModeli(a.klasor, onnx=a.onnx)
    for t in a.metin:
        print(json.dumps({"metin": t, "flagler": m.flagler(t)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
