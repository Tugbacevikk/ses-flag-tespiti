"""Metinden konuşmacı modelini eğitir: art arda birleştirilmiş konuşma sıralarında her kelime → MUSTERI / TEMSILCI /
SISTEM. Kendi dil modelimizin üstünde (kelime etiketleme, flag modeliyle aynı yöntem).

    python src/konusmaci_metin_egit.py                      # data/raw/diyalog*.jsonl, temel: kendi-dil-modeli-alan
    python src/konusmaci_metin_egit.py --model modeller/kendi-dil-modeli-v2-alan --cikti modeller/konusmaci-metin

Veri: üretilen diyaloglardan 2-6 ardışık sıra noktalamasız, küçük harfle (STT gibi) birleştirilir; hangi kelimenin
kimin olduğu diyalogdan bilinir (yeni etiket gerekmez). Bazı pencerelerin başına anons eklenir. Bölme diyaloğa
göre. Ölçüm: kelime doğruluğu ve konuşmacı değişim yerlerinin bulunması (tam yerinde / ±1 kelime).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from konusmaci_metin import ROLLER  # noqa: E402
from rol_egit import anons_uret  # noqa: E402
from rol_modeli import stt_metni  # noqa: E402

KOK = Path(__file__).parent.parent


def pencereler(dosyalar: list[Path], tohum: int, anons_orani: float, en_cok: int) -> dict[str, list]:
    r = random.Random(tohum)
    kume: dict[str, list] = {"egitim": [], "test": []}
    anonslar = anons_uret(2000, r)
    for yol in dosyalar:
        for l in yol.open(encoding="utf-8"):
            if not l.strip():
                continue
            d = json.loads(l)
            ad = "test" if int(hashlib.md5(str(d.get("id", l)).encode()).hexdigest(), 16) % 10 == 0 else "egitim"
            sira = [(s["konusmaci"], stt_metni(s.get("metin", "")).split()) for s in d.get("siralar", [])
                    if s.get("konusmaci") in ROLLER]
            sira = [(k, w) for k, w in sira if w]
            i = 0
            while i < len(sira) - 1:
                kel, et = [], []
                if r.random() < anons_orani:
                    a = anonslar[r.randrange(len(anonslar))].split()
                    kel += a
                    et += ["SISTEM"] * len(a)
                for k, w in sira[i: i + r.randint(2, 6)]:
                    kel += w
                    et += [k] * len(w)
                kume[ad].append((kel[:en_cok], et[:en_cok]))
                i += r.randint(1, 3)
    for v in kume.values():
        r.shuffle(v)
    return kume


def degisimler(et: list[str]) -> set[int]:
    return {i for i in range(1, len(et)) if et[i] != et[i - 1]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--veri", nargs="*", help="ham diyalog dosyaları (varsayılan data/raw/diyalog*.jsonl)")
    ap.add_argument("--model", default=str(KOK / "modeller" / "kendi-dil-modeli-alan"))
    ap.add_argument("--cikti", default=str(KOK / "modeller" / "konusmaci-metin"))
    ap.add_argument("--epok", type=float, default=3)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--ogrenme-orani", type=float, default=1e-4)
    ap.add_argument("--anons-orani", type=float, default=0.15)
    ap.add_argument("--en-cok-kelime", type=int, default=60,
                    help="pencere başına en çok kelime (dil modelimiz en çok ~128 parça okur)")
    ap.add_argument("--tohum", type=int, default=13)
    a = ap.parse_args()

    import torch
    from transformers import (AutoModelForTokenClassification, AutoTokenizer, DataCollatorForTokenClassification,
                              Trainer, TrainingArguments)

    dosyalar = [Path(x) for x in a.veri] if a.veri else sorted((KOK / "data" / "raw").glob("diyalog*.jsonl"))
    if not dosyalar:
        sys.exit("diyalog dosyası yok (data/raw/diyalog*.jsonl)")
    kume = pencereler(dosyalar, a.tohum, a.anons_orani, a.en_cok_kelime)
    for ad, v in kume.items():
        c = Counter(e for _, et in v for e in et)
        print(f"{ad:7s} {len(v):6d} pencere · " + " · ".join(f"{r} {c[r]} kelime" for r in ROLLER))

    tok = AutoTokenizer.from_pretrained(a.model)
    from transformers import AutoConfig

    # dil modelinin okuyabildiği en uzun dizi (bizim modelimizde 130 = 128 + [CLS]/[SEP]); fazlası çöker
    sinir = min(256, AutoConfig.from_pretrained(a.model).max_position_embeddings)
    e2i = {r: i for i, r in enumerate(ROLLER)}
    model = AutoModelForTokenClassification.from_pretrained(
        a.model, num_labels=len(ROLLER), id2label=dict(enumerate(ROLLER)), label2id=e2i)

    class Veri(torch.utils.data.Dataset):
        def __init__(self, v):
            self.v = v

        def __len__(self):
            return len(self.v)

        def __getitem__(self, i):
            kel, et = self.v[i]
            kod = tok(kel, is_split_into_words=True, truncation=True, max_length=sinir)
            onceki, etiket = None, []
            for w in kod.word_ids():
                etiket.append(-100 if w is None or w == onceki else e2i[et[w]])
                onceki = w
            return {**kod, "labels": etiket}

    def olc(p):
        t, g = p.predictions.argmax(-1), p.label_ids
        m = g != -100
        return {"kelime_dogrulugu": float((t[m] == g[m]).mean())}

    cuda = torch.cuda.is_available()
    adim = len(kume["egitim"]) / a.batch * a.epok
    arg = TrainingArguments(
        output_dir=str(Path(a.cikti) / "kontrol_noktalari"), num_train_epochs=a.epok,
        per_device_train_batch_size=a.batch, per_device_eval_batch_size=32, learning_rate=a.ogrenme_orani,
        warmup_steps=max(1, int(adim * 0.06)), weight_decay=0.01, eval_strategy="epoch", save_strategy="epoch",
        save_total_limit=1, load_best_model_at_end=True, metric_for_best_model="kelime_dogrulugu",
        logging_steps=100, report_to=[], bf16=cuda and torch.cuda.is_bf16_supported(), seed=a.tohum,
        dataloader_num_workers=0)
    tr = Trainer(model=model, args=arg, train_dataset=Veri(kume["egitim"]), eval_dataset=Veri(kume["test"]),
                 data_collator=DataCollatorForTokenClassification(tok), compute_metrics=olc)
    tr.train()

    # ölçüm: kelime doğruluğu + değişim yerleri (kelime düzeyine indirip)
    tahmin = tr.predict(Veri(kume["test"])).predictions.argmax(-1)
    dogru = toplam = tam = yakin = gercek_d = bulunan_d = 0
    for (kel, et), t in zip(kume["test"], tahmin):
        kod = tok(kel, is_split_into_words=True, truncation=True, max_length=sinir)
        tk = [None] * len(kel)
        onceki = None
        for j, w in enumerate(kod.word_ids()):
            if w is not None and w != onceki:
                tk[w] = ROLLER[int(t[j])]
            onceki = w
        n = sum(x is not None for x in tk)
        et, tk = et[:n], tk[:n]
        dogru += sum(x == y for x, y in zip(tk, et))
        toplam += n
        g, b = degisimler(et), degisimler(tk)
        gercek_d += len(g)
        bulunan_d += len(b)
        tam += len(g & b)
        yakin += sum(1 for x in g if {x - 1, x, x + 1} & b)
    print("\n=== test (görülmemiş diyaloglar) ===")
    print(f"kelime doğruluğu %{100 * dogru / max(1, toplam):.1f}")
    print(f"konuşmacı değişimi: {gercek_d} gerçek, {bulunan_d} bulunan · tam yerinde %{100 * tam / max(1, gercek_d):.1f}"
          f" · ±1 kelime içinde %{100 * yakin / max(1, gercek_d):.1f} · fazladan değişim "
          f"{max(0, bulunan_d - tam)}")
    cikti = Path(a.cikti)
    tr.save_model(str(cikti))
    tok.save_pretrained(cikti)
    import shutil

    shutil.rmtree(cikti / "kontrol_noktalari", ignore_errors=True)
    subprocess.run([sys.executable, str(Path(__file__).parent / "onnx_cevir.py"), str(cikti)], check=True)
    print(f"kaydedildi → {cikti}  (backend: KONUSMACI_METIN_DIR; varsayılan modeller/konusmaci-metin)")


if __name__ == "__main__":
    main()
