"""Eğitilmiş modeli ONNX'e çevirir ve int8'e sıkıştırır (GPU'suz hızlı çalışma için).

    python src/onnx_cevir.py modeller/flag-model

Çıktı (aynı klasöre): model.onnx (fp32) ve model-int8.onnx (dinamik int8 kuantizasyon).
Sonunda iki dosyanın PyTorch ile aynı etiketleri verip vermediğini kontrol eder.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))

ORNEKLER = [
    ["aboneliğimi", "iptal", "etmek", "istiyorum"],
    ["üç", "gündür", "internetim", "çekmiyor", ",", "rezalet", "bir", "hizmet"],
    ["faturam", "ne", "zaman", "gelir", "?"],
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--opset", type=int, default=17)
    a = ap.parse_args()
    klasor = Path(a.klasor)

    tokenizer = AutoTokenizer.from_pretrained(klasor)
    model = AutoModelForTokenClassification.from_pretrained(klasor).eval()
    model.config.return_dict = False

    kod = tokenizer(ORNEKLER, is_split_into_words=True, padding=True, return_tensors="pt")
    girdiler = [k for k in ("input_ids", "attention_mask", "token_type_ids") if k in kod]
    dinamik = {k: {0: "batch", 1: "uzunluk"} for k in girdiler} | {"logits": {0: "batch", 1: "uzunluk"}}

    fp32 = klasor / "model.onnx"
    torch.onnx.export(
        model, tuple(kod[k] for k in girdiler), str(fp32),
        input_names=girdiler, output_names=["logits"], dynamic_axes=dinamik,
        opset_version=a.opset, dynamo=False,
    )
    print(f"ONNX (fp32) → {fp32}  {fp32.stat().st_size / 1e6:.1f} MB")

    from onnxruntime.quantization import QuantType, quantize_dynamic

    int8 = klasor / "model-int8.onnx"
    quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QInt8)
    print(f"ONNX (int8) → {int8}  {int8.stat().st_size / 1e6:.1f} MB")

    # Doğrulama: aynı girdide PyTorch / fp32 / int8 etiketleri ne kadar tutuyor?
    import onnxruntime as ort

    with torch.inference_mode():
        referans = model(**{k: kod[k] for k in girdiler})[0].argmax(-1).numpy()
    maske = kod["attention_mask"].numpy().astype(bool)
    for yol in (fp32, int8):
        oturum = ort.InferenceSession(str(yol), providers=["CPUExecutionProvider"])
        t = oturum.run(None, {k: kod[k].numpy() for k in girdiler})[0].argmax(-1)
        uyum = (t == referans)[maske].mean()
        print(f"{yol.name:18s} PyTorch ile token uyumu: %{uyum * 100:.1f}")
        if yol == fp32 and uyum < 0.999:
            sys.exit("fp32 ONNX PyTorch ile uyuşmuyor, dönüşümde sorun var.")
    print("int8'de küçük farklar normaldir; asıl karşılaştırmayı hiz_testi.py --veri ile F1 üzerinden yap.")


if __name__ == "__main__":
    main()
