"""Rol modelini eğitir: konuşma parçası → MUSTERI / TEMSILCI / SISTEM (anons). Kendi dil modelimizin üstünde.

    python src/rol_egit.py                                  # data/raw/diyalog*.jsonl, temel: kendi-dil-modeli-alan
    python src/rol_egit.py --model modeller/kendi-dil-modeli --cikti modeller/rol-modeli

Veri: üretilen diyalogların her sırası kimin söylediğiyle birlikte (yeni etiket gerekmez). Gerçekte konuşmacı ayırma
satırları bölebildiği için sıraların bir kısmından rastgele parça da alınır. Anons (IVR) örnekleri kalıplardan
üretilir. Bölme diyaloğa göre (aynı diyalog hem eğitimde hem testte olmaz). Sonunda ONNX + int8'e çevirir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from rol_modeli import ROLLER, stt_metni  # noqa: E402

KOK = Path(__file__).parent.parent

_ANONS = [
    "değerli müşterimiz görüşmeleriniz hizmet kalitesi amacıyla kayıt altına alınmaktadır",
    "bu görüşme hizmet kalitesinin artırılması amacıyla kayıt altına alınacaktır",
    "müşteri temsilcisiyle görüşmek için {r} tuşuna basınız",
    "{k} işlemleri için {r} tuşlayınız",
    "{k} hakkında bilgi almak için {r} tuşuna basınız",
    "ana menüye dönmek için yıldız tuşuna basınız",
    "şu anda tüm müşteri temsilcilerimiz meşgul lütfen hatta kalınız",
    "çağrınız sırayla yanıtlanacaktır lütfen hattan ayrılmayınız",
    "tahmini bekleme süreniz {r} dakikadır",
    "hattımızı aradığınız için teşekkür ederiz",
    "lütfen bekleyiniz çağrınızı müşteri temsilcimize aktarıyoruz",
    "kimlik numaranızı tuşlayıp kare tuşuna basınız",
    "tuşlamış olduğunuz numara hatalıdır lütfen tekrar deneyiniz",
    "işleminiz başarıyla gerçekleştirilmiştir",
    "kampanyalarımızı dinlemek için {r} tuşlayınız",
    "son faturanızın tutarı {r} yüz {r} liradır",
    "mesai saatlerimiz dışında aradınız",
    "{s} müşteri hizmetlerine hoş geldiniz",
]
_RAKAM = ["bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "sıfır"]
_KONU = ["fatura", "tarife", "kampanya", "arıza", "abonelik", "kart", "kredi", "teslimat", "iade", "şifre"]
_SIRKET = ["operatör", "banka", "kargo", "internet", "elektrik", "sigorta"]


def anons_uret(n: int, r: random.Random) -> list[str]:
    out = []
    for _ in range(n):
        parca = [r.choice(_ANONS).format(r=r.choice(_RAKAM), k=r.choice(_KONU), s=r.choice(_SIRKET))
                 for _ in range(r.randint(1, 3))]
        out.append(" ".join(parca))
    return out


def parca_al(kelimeler: list[str], r: random.Random) -> list[str]:
    """Konuşmacı ayırma satırı bölünce görülen parçalar: cümlenin başı, sonu ya da ortası."""
    n = len(kelimeler)
    u = r.randint(2, max(2, n - 1))
    b = r.randint(0, n - u)
    return kelimeler[b: b + u]


def veri_kur(dosyalar: list[Path], tohum: int, parca_orani: float, anons: int) -> dict[str, list[tuple[str, int]]]:
    r = random.Random(tohum)
    kume: dict[str, list[tuple[str, int]]] = {"egitim": [], "test": []}
    for yol in dosyalar:
        for l in yol.open(encoding="utf-8"):
            if not l.strip():
                continue
            d = json.loads(l)
            ad = "test" if int(hashlib.md5(str(d.get("id", l)).encode()).hexdigest(), 16) % 10 == 0 else "egitim"
            for s in d.get("siralar", []):
                if s.get("konusmaci") not in ROLLER:
                    continue
                k = stt_metni(s.get("metin", "")).split()
                if not k:
                    continue
                e = ROLLER.index(s["konusmaci"])
                kume[ad].append((" ".join(k), e))
                if len(k) >= 4 and r.random() < parca_orani:
                    kume[ad].append((" ".join(parca_al(k, r)), e))
    s = ROLLER.index("SISTEM")
    for i, m in enumerate(anons_uret(anons, r)):
        k = m.split()
        kume["test" if i % 10 == 0 else "egitim"].append((m, s))
        if r.random() < parca_orani:
            kume["test" if i % 10 == 0 else "egitim"].append((" ".join(parca_al(k, r)), s))
    for v in kume.values():
        r.shuffle(v)
    return kume


def onnx_cevir(klasor: Path) -> None:
    import onnxruntime as ort
    import torch
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(klasor)
    model = AutoModelForSequenceClassification.from_pretrained(klasor).eval()
    model.config.return_dict = False
    ornek = ["iyi günler nasıl yardımcı olabilirim", "internetim üç gündür çalışmıyor", "sıfır tuşuna basınız"]
    kod = tok(ornek, padding=True, return_tensors="pt")
    girdiler = [k for k in ("input_ids", "attention_mask", "token_type_ids") if k in kod]
    fp32 = klasor / "model.onnx"
    torch.onnx.export(model, tuple(kod[k] for k in girdiler), str(fp32), input_names=girdiler,
                      output_names=["logits"], opset_version=17, dynamo=False,
                      dynamic_axes={k: {0: "batch", 1: "uzunluk"} for k in girdiler} | {"logits": {0: "batch"}})
    int8 = klasor / "model-int8.onnx"
    quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QInt8)
    with torch.inference_mode():
        ref = model(**{k: kod[k] for k in girdiler})[0].argmax(-1).numpy()
    for yol in (fp32, int8):
        o = ort.InferenceSession(str(yol), providers=["CPUExecutionProvider"])
        t = o.run(None, {k: kod[k].numpy() for k in girdiler})[0].argmax(-1)
        print(f"{yol.name}: {yol.stat().st_size / 1e6:.1f} MB · PyTorch ile uyum %{100 * (t == ref).mean():.0f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--veri", nargs="*", help="ham diyalog dosyaları (varsayılan data/raw/diyalog*.jsonl)")
    ap.add_argument("--model", default=str(KOK / "modeller" / "kendi-dil-modeli-alan"))
    ap.add_argument("--cikti", default=str(KOK / "modeller" / "rol-modeli"))
    ap.add_argument("--epok", type=float, default=3)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--ogrenme-orani", type=float, default=1e-4)
    ap.add_argument("--parca-orani", type=float, default=0.4)
    ap.add_argument("--anons", type=int, default=3000)
    ap.add_argument("--tohum", type=int, default=13)
    a = ap.parse_args()

    import numpy as np
    import torch
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding, Trainer,
                              TrainingArguments)

    dosyalar = [Path(x) for x in a.veri] if a.veri else sorted((KOK / "data" / "raw").glob("diyalog*.jsonl"))
    if not dosyalar:
        sys.exit("diyalog dosyası yok (data/raw/diyalog*.jsonl)")
    kume = veri_kur(dosyalar, a.tohum, a.parca_orani, a.anons)
    for ad, v in kume.items():
        print(f"{ad:7s} {len(v):6d} parça · " + " · ".join(f"{ROLLER[e]} {n}" for e, n in sorted(Counter(e for _, e in v).items())))

    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForSequenceClassification.from_pretrained(
        a.model, num_labels=len(ROLLER), id2label=dict(enumerate(ROLLER)), label2id={r: i for i, r in enumerate(ROLLER)})

    class Veri(torch.utils.data.Dataset):
        def __init__(self, v):
            self.v = v

        def __len__(self):
            return len(self.v)

        def __getitem__(self, i):
            m, e = self.v[i]
            return {**tok(m, truncation=True, max_length=64), "labels": e}

    def olc(p):
        tahmin = p.predictions.argmax(-1)
        return {"dogruluk": float((tahmin == p.label_ids).mean())}

    cuda = torch.cuda.is_available()
    arg = TrainingArguments(
        output_dir=str(Path(a.cikti) / "kontrol_noktalari"), num_train_epochs=a.epok,
        per_device_train_batch_size=a.batch, per_device_eval_batch_size=64, learning_rate=a.ogrenme_orani,
        warmup_steps=max(1, int(len(kume["egitim"]) / a.batch * a.epok * 0.06)), weight_decay=0.01, eval_strategy="epoch", save_strategy="epoch", save_total_limit=1,
        load_best_model_at_end=True, metric_for_best_model="dogruluk", logging_steps=100, report_to=[],
        bf16=cuda and torch.cuda.is_bf16_supported(), seed=a.tohum, dataloader_num_workers=0)
    tr = Trainer(model=model, args=arg, train_dataset=Veri(kume["egitim"]), eval_dataset=Veri(kume["test"]),
                 data_collator=DataCollatorWithPadding(tok), compute_metrics=olc)
    tr.train()

    p = tr.predict(Veri(kume["test"]))
    tahmin = p.predictions.argmax(-1)
    print("\n=== test (görülmemiş diyaloglar) ===")
    print(f"doğruluk %{100 * (tahmin == p.label_ids).mean():.1f}")
    kisa = np.array([len(m.split()) <= 3 for m, _ in kume["test"]])
    if kisa.any():
        print(f"  3 kelime ve daha kısa parçalar: %{100 * (tahmin[kisa] == p.label_ids[kisa]).mean():.1f} "
              f"({kisa.sum()} parça; kararsızlık beklenir, sistem bunlarda konuşmacı ayırmaya güvenir)")
    for i, r in enumerate(ROLLER):
        m = p.label_ids == i
        if m.any():
            print(f"  {r:9s} %{100 * (tahmin[m] == i).mean():.1f} ({m.sum()} parça)")
    cikti = Path(a.cikti)
    tr.save_model(str(cikti))
    tok.save_pretrained(cikti)
    import shutil

    shutil.rmtree(cikti / "kontrol_noktalari", ignore_errors=True)
    onnx_cevir(cikti)
    print(f"kaydedildi → {cikti}  (backend: ROL_MODEL_DIR ile; varsayılan modeller/rol-modeli)")


if __name__ == "__main__":
    main()
