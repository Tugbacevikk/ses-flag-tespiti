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
from baglam import baglam_ayari, kodla  # noqa: E402


class FlagModeli:
    def __init__(self, klasor: str, onnx: str | None = None, max_uzunluk: int = 128, cpu_is_parcacigi: int = 0,
                 toparla: bool = True, toparla_bosluk: int = 2, cihaz: str = "cpu", esikler: dict | None = None):
        """esikler: tür → logit artışı (ör. {"SIKAYET": 0.75}); o türün etiketleri "flag yok"a karşı bu kadar
        öne geçer (kaçırma azalır, yanlış alarm artabilir). Verilmezse klasördeki esikler.json okunur
        (src/esik_ayarla.py doğrulama verisinde seçer); {} = eşiksiz."""
        from transformers import AutoConfig, AutoTokenizer

        self.klasor = Path(klasor)
        self.tokenizer = AutoTokenizer.from_pretrained(klasor)
        self.id2etiket = {int(k): v for k, v in AutoConfig.from_pretrained(klasor).id2label.items()}
        self.max_uzunluk = max_uzunluk
        if esikler is None:
            e = self.klasor / "esikler.json"
            esikler = json.loads(e.read_text(encoding="utf-8-sig")) if e.exists() else {}
        self.esikler = esikler
        self._artis = np.array([esikler.get(self.id2etiket[i].split("-", 1)[-1], 0.0) if self.id2etiket[i] != "O"
                                else 0.0 for i in range(len(self.id2etiket))], dtype=np.float32)
        self.baglam_kelime = baglam_ayari(klasor)  # >0: bağlamlı model (src/baglam.py)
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
            self.cihaz = cihaz  # "cuda": ekran kartında (toplu etiketleme / damıtma için hızlı)
            self.model = AutoModelForTokenClassification.from_pretrained(klasor).eval().to(cihaz)

    def _logits(self, kod) -> np.ndarray:
        if self.oturum is not None:
            girdi = {k: np.asarray(v, dtype=np.int64) for k, v in kod.items() if k in self.girdiler}
            return self.oturum.run(None, girdi)[0]
        with self.torch.inference_mode():
            return self.model(**{k: self.torch.tensor(v, device=self.cihaz) for k, v in kod.items()}
                              ).logits.float().cpu().numpy()

    def _kodla(self, cumleler, baglamlar):
        if self.baglam_kelime:
            b = baglamlar if baglamlar is not None else [[] for _ in cumleler]
            b = [list(x)[-self.baglam_kelime:] for x in b]
        else:
            b = None
        return kodla(self.tokenizer, cumleler, b, self.max_uzunluk, padding=True)

    def kelime_olasiliklari(self, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None
                            ) -> list[np.ndarray]:
        """Her cümle için (kelime sayısı, etiket sayısı) olasılık (kelimenin ilk parçası). Kırpılan son: O."""
        kod, kelime_no = self._kodla(cumleler, baglamlar)
        logits = self._logits(dict(kod))
        e = np.exp(logits - logits.max(-1, keepdims=True))
        p = e / e.sum(-1, keepdims=True)
        o = next(i for i, x in self.id2etiket.items() if x == "O")
        out = []
        for i, kelimeler in enumerate(cumleler):
            q = np.zeros((len(kelimeler), len(self.id2etiket)), dtype=np.float32)
            q[:, o] = 1.0
            onceki = None
            for j, w in enumerate(kelime_no[i]):
                if w is not None and w != onceki:
                    q[w] = p[i][j]
                onceki = w
            out.append(q)
        return out

    def coz(self, cumleler: list[list[str]], olasiliklar: list[np.ndarray], esikler: dict | None = None) -> list[list[str]]:
        """Kelime olasılıklarından etiket: tür eşikleri (log-olasılığa ekleme) + argmax + toparla."""
        artis = self._artis if esikler is None else np.array(
            [esikler.get(self.id2etiket[i].split("-", 1)[-1], 0.0) if self.id2etiket[i] != "O" else 0.0
             for i in range(len(self.id2etiket))], dtype=np.float32)
        sonuc = []
        for kelimeler, q in zip(cumleler, olasiliklar):
            k = (np.log(np.maximum(q, 1e-9)) + artis).argmax(-1)
            et = [self.id2etiket[int(x)] for x in k]
            sonuc.append(toparla(kelimeler, et, self.toparla_bosluk) if self.toparla else et)
        return sonuc

    def etiketle(self, cumleler: list[list[str]], guven: bool = False, baglamlar: list[list[str]] | None = None):
        """Kelime listeleri → kelime başına BILOU etiketi (toplu işler).
        guven=True: (etiketler, güven) çiftleri döner; güven = cümlede modelin EN EMİN OLMADIĞI kelimedeki olasılık
        (0–1). Damıtmada öğretmenin kararsız kaldığı cümleleri elemek için."""
        if not cumleler:
            return []
        kod, kelime_no = self._kodla(cumleler, baglamlar)
        logits = self._logits(dict(kod))
        tahmin = (logits + self._artis).argmax(-1)  # tür eşikleri (yoksa sıfır)
        if guven:
            e = np.exp(logits - logits.max(-1, keepdims=True))
            olasilik = (e / e.sum(-1, keepdims=True)).max(-1)
        sonuc = []
        for i, kelimeler in enumerate(cumleler):
            et = ["O"] * len(kelimeler)  # kırpılan uzun cümlenin sonu O kalır
            en_az = 1.0
            onceki = None
            for j, w in enumerate(kelime_no[i]):
                if w is not None and w != onceki:
                    et[w] = self.id2etiket[int(tahmin[i][j])]
                    if guven:
                        en_az = min(en_az, float(olasilik[i][j]))
                onceki = w
            et = toparla(kelimeler, et, self.toparla_bosluk) if self.toparla else et
            sonuc.append((et, en_az) if guven else et)
        return sonuc

    def flagler(self, metin: str, onceki: str | None = None) -> list[dict]:
        """Ham metin → flag listesi (tür, metin, kelime aralığı, karakter aralığı). onceki: bağlamlı modelde
        önceki konuşma sırası."""
        parcalar = tokenize(metin)
        if not parcalar:
            return []
        kelimeler = [p[0] for p in parcalar]
        baglam = None
        if onceki and self.baglam_kelime:
            from baglam import normal_kelimeler

            baglam = [normal_kelimeler([p[0] for p in tokenize(onceki)], self.baglam_kelime)]
        spanlar = bilou_to_spans(kelimeler, self.etiketle([kelimeler], baglamlar=baglam)[0])
        for s in spanlar:
            s["bas_kar"], s["bit_kar"] = parcalar[s["bas"]][1], parcalar[s["bit"]][2]
            s["metin"] = metin[s["bas_kar"]: s["bit_kar"]]
        return spanlar


def topluluk_adi(klasorler: list[str]) -> str:
    return "+".join(Path(x).name for x in klasorler)


class Topluluk:
    """Birden çok flag modelinin (aynı etiket listesi) kelime olasılıklarının ortalaması. Eşikler ilk modelin
    klasöründeki toplu_esikler.json'dan (yoksa eşiksiz)."""

    def __init__(self, klasorler: list[str], onnx: str | None = None, esikler: dict | None = None, **k):
        self.modeller = [FlagModeli(x, onnx=onnx, esikler={}, **k) for x in klasorler]
        ilk = self.modeller[0]
        if esikler is None:
            e = ilk.klasor / "toplu_esikler.json"
            esikler = json.loads(e.read_text(encoding="utf-8-sig")).get(topluluk_adi(klasorler), {}) if e.exists() else {}
        self.esikler = esikler
        self.baglam_kelime = max(m.baglam_kelime for m in self.modeller)

    flagler = FlagModeli.flagler  # ham metin → flag listesi (etiketle + baglam_kelime ile çalışır)

    def kelime_olasiliklari(self, cumleler, baglamlar=None):
        hepsi = [m.kelime_olasiliklari(cumleler, baglamlar) for m in self.modeller]
        return [sum(x) / len(x) for x in zip(*hepsi)]

    def coz(self, cumleler, olasiliklar, esikler=None):
        return self.modeller[0].coz(cumleler, olasiliklar, self.esikler if esikler is None else esikler)

    def etiketle(self, cumleler, baglamlar=None):
        return self.coz(cumleler, self.kelime_olasiliklari(cumleler, baglamlar))


def model_ac(ad: str, onnx: str | None = None, **k):
    """"a+b" → Topluluk, tek klasör → FlagModeli."""
    return Topluluk(ad.split("+"), onnx=onnx, **k) if "+" in ad else FlagModeli(ad, onnx=onnx, **k)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("metin", nargs="+")
    ap.add_argument("--onnx", help="ör. model-int8.onnx (klasöre göre)")
    ap.add_argument("--onceki", help="bağlamlı model için önceki konuşma sırası (ör. \"memnun kaldınız mı\")")
    a = ap.parse_args()
    m = model_ac(a.klasor, onnx=a.onnx)  # "a+b": iki modelin ortalaması
    for t in a.metin:
        print(json.dumps({"metin": t, "flagler": m.flagler(t, onceki=a.onceki)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
