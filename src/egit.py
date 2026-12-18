"""BILOU etiketli veriyle flag modelini eğitir (token sınıflandırma).

    python src/egit.py --veri data/bilou/veri_kontrollu.jsonl --cikti modeller/berturk-v1

Varsayılan temel model BERTurk. Daha küçük/hızlı bir modeli denemek için --model değiştir.
Veri, diyalog kimliğine göre eğitim / doğrulama / test olarak bölünür: aynı diyaloğun sıraları
farklı kümelere düşmez (yoksa model ezber yapıp test skoru yalancı yüksek çıkar).

Çıktı klasöründe: model + tokenizer, metrikler.json (test sonuçları), bolum.json (hangi diyalog nerede).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
from seqeval.metrics import classification_report, f1_score, precision_score, recall_score
from seqeval.scheme import BILOU
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
    EarlyStoppingCallback,
    Trainer,
    TrainingArguments,
    set_seed,
)

sys.path.insert(0, str(Path(__file__).parent))
from etiketler import ETIKET2ID, ETIKET_LISTESI, ID2ETIKET  # noqa: E402
from stt_bicimi import satiri_cevir  # noqa: E402
from baglam import baglam_ekle, baglam_yaz, kodla  # noqa: E402

VARSAYILAN_MODEL = "dbmdz/bert-base-turkish-cased"


def diyalog_id(satir_id: str) -> str:
    if satir_id.startswith("yodas_"):  # aynı videonun kesitleri metin paylaşır: video (11 karakter) birlikte bölünür
        return satir_id[:17]
    return satir_id.rsplit("_", 1)[0] if "_" in satir_id else satir_id


def kume(did: str, test_orani: float, dogrulama_orani: float) -> str:
    """Diyalog kimliğinin özetine göre sabit (her çalıştırmada aynı) bölme."""
    h = int(hashlib.md5(did.encode()).hexdigest(), 16) % 10_000 / 10_000
    if h < test_orani:
        return "test"
    if h < test_orani + dogrulama_orani:
        return "dogrulama"
    return "egitim"


def oku(yol: str) -> list[dict]:
    satirlar = []
    with open(yol, encoding="utf-8") as f:
        for i, l in enumerate(f, 1):
            if not l.strip():
                continue
            s = json.loads(l)
            if len(s["tokenler"]) != len(s["etiketler"]):
                raise ValueError(f"{yol}:{i} tokenler ve etiketler uzunluğu farklı")
            bilinmeyen = set(s["etiketler"]) - set(ETIKET_LISTESI)
            if bilinmeyen:
                raise ValueError(f"{yol}:{i} bilinmeyen etiket: {bilinmeyen}")
            satirlar.append(s)
    return satirlar


class KelimeVeriSeti(torch.utils.data.Dataset):
    """Kelime etiketlerini alt-kelime (subword) tokenlerine hizalar.
    Bir kelimenin sadece ilk parçası etiket alır; diğer parçalar -100 (kayıpta yok sayılır)."""

    def __init__(self, satirlar: list[dict], tokenizer, max_uzunluk: int, baglamli: bool = False):
        self.ornekler = []
        for s in satirlar:
            kod, kelimeler = kodla(tokenizer, [s["tokenler"]], [s.get("baglam", [])] if baglamli else None,
                                   max_uzunluk)
            kod = {k: v[0] for k, v in kod.items()}
            etiket, onceki = [], None
            for w in kelimeler[0]:
                etiket.append(-100 if w is None or w == onceki else ETIKET2ID[s["etiketler"][w]])
                onceki = w
            kod["labels"] = etiket
            self.ornekler.append(kod)

    def __len__(self):
        return len(self.ornekler)

    def __getitem__(self, i):
        return self.ornekler[i]


def tahminleri_coz(logits: np.ndarray, etiketler: np.ndarray) -> tuple[list[list[str]], list[list[str]]]:
    tahmin = logits.argmax(-1)
    gercek_liste, tahmin_liste = [], []
    for t, g in zip(tahmin, etiketler):
        maske = g != -100
        gercek_liste.append([ID2ETIKET[int(x)] for x in g[maske]])
        tahmin_liste.append([ID2ETIKET[int(x)] for x in t[maske]])
    return gercek_liste, tahmin_liste


def esnek_skor(gercek: list[list[str]], tahmin: list[list[str]]) -> dict[str, float]:
    """Aynı tür + en az bir kelime örtüşmesi yeterli. Verideki öbek sınırları tutarsız olduğu için (bkz.
    degerlendir.py) en iyi modeli seçmede katı F1'den daha güvenilir."""
    from bilou import bilou_to_spans
    from degerlendir import karsilastir

    t_say = t_dogru = g_say = g_bulunan = 0
    for g_et, t_et in zip(gercek, tahmin):
        bos = [""] * len(g_et)
        k = karsilastir(bilou_to_spans(bos, g_et), bilou_to_spans(bos, t_et))
        t_say += len(k["esnek_dogru_tahmin"]) + len(k["yanlis_alarm"])
        t_dogru += len(k["esnek_dogru_tahmin"])
        g_say += len(k["esnek_bulunan_gercek"]) + len(k["kacirilan"])
        g_bulunan += len(k["esnek_bulunan_gercek"])
    p = t_dogru / t_say if t_say else 0.0
    r = g_bulunan / g_say if g_say else 0.0
    return {"esnek_kesinlik": p, "esnek_duyarlilik": r, "esnek_f1": 2 * p * r / (p + r) if p + r else 0.0}


def metrik_hesapla(cikti) -> dict:
    gercek, tahmin = tahminleri_coz(cikti.predictions, cikti.label_ids)
    ortak = dict(mode="strict", scheme=BILOU, zero_division=0)
    return {
        "f1": f1_score(gercek, tahmin, **ortak),
        "kesinlik": precision_score(gercek, tahmin, **ortak),
        "duyarlilik": recall_score(gercek, tahmin, **ortak),
        **esnek_skor(gercek, tahmin),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--veri", nargs="+", default=["data/bilou/veri.jsonl"],
                    help="bir ya da birden çok BILOU dosyası (ör. gercek_kontrollu.jsonl diyaloglar.jsonl)")
    ap.add_argument("--ek-egitim", nargs="*", default=[],
                    help="YALNIZ eğitime eklenen satırlar (ör. damıtma: data/bilou/damitma.jsonl). Bölmeye girmez, "
                         "doğrulama/test hep --veri'den gelir; zaten STT biçiminde olmalı")
    ap.add_argument("--test-veri", help="ayrı test seti (ör. elle etiketlenmiş gerçek kayıtlar); verilirse bölmede test kümesi kullanılmaz")
    ap.add_argument("--model", default=VARSAYILAN_MODEL)
    ap.add_argument("--cikti", default="modeller/flag-model")
    ap.add_argument("--epok", type=float, default=5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--ogrenme-orani", type=float, default=5e-5)
    ap.add_argument("--max-uzunluk", type=int, default=128)
    ap.add_argument("--test-orani", type=float, default=0.1)
    ap.add_argument("--dogrulama-orani", type=float, default=0.1)
    ap.add_argument("--sabir", type=int, default=3, help="F1 bu kadar epok artmazsa eğitim durur (erken durdurma)")
    ap.add_argument("--stt-bicimi", choices=["ikisi", "stt", "orijinal"], default="ikisi",
                    help="ikisi: eğitimde hem orijinal hem STT biçimi (küçük harf, noktalamasız); doğrulama/test "
                         "STT biçiminde (sistem mihu çıktısı görür). stt: hep STT biçimi. orijinal: dönüştürme yok")
    ap.add_argument("--stt-bozma", type=float, default=0.0,
                    help="eğitim kümesine satırların bu oranı kadar ses tanıma hatası taklidi kopyası ekle (öneri 0.3; "
                         "src/stt_bozma.py). Doğrulama/test değişmez")
    ap.add_argument("--tohum", type=int, default=42)
    ap.add_argument("--baglam", type=int, default=0,
                    help="bağlamlı model: önceki konuşma sırasının son N kelimesi de okunur (öneri 15; 0 = kapalı)")
    ap.add_argument("--sadece-musteri", action="store_true",
                    help="temsilci sıralarını eğitime alma (varsayılan: alınır, hepsi O; mono kayıtlar için faydalı)")
    args = ap.parse_args()

    set_seed(args.tohum)
    cikti = Path(args.cikti)
    cikti.mkdir(parents=True, exist_ok=True)

    satirlar = []
    for yol in args.veri:
        parca = oku(yol)
        print(f"{yol}: {len(parca)} sıra")
        satirlar += parca
    kimlikler = [s["id"] for s in satirlar]
    if len(kimlikler) != len(set(kimlikler)):
        sys.exit("Aynı kimlik birden çok dosyada var (ör. bir dosya ve onun _kontrollu kopyası birlikte verilmiş).")
    if args.baglam:  # bağlam, temsilci sıraları elenmeden ÖNCE: müşteri cevabının bağlamı genelde temsilcinin sorusu
        baglam_ekle(satirlar, args.baglam)
    if args.sadece_musteri:
        satirlar = [s for s in satirlar if s.get("konusmaci", "MUSTERI") == "MUSTERI"]

    test_orani = 0.0 if args.test_veri else args.test_orani
    kumeler: dict[str, list[dict]] = {"egitim": [], "dogrulama": [], "test": []}
    bolum: dict[str, str] = {}
    for s in satirlar:
        did = diyalog_id(s["id"])
        k = kume(did, test_orani, args.dogrulama_orani)
        kumeler[k].append(s)
        bolum[did] = k
    if args.test_veri:
        kumeler["test"] = oku(args.test_veri)
    # bölme diyaloğa göre YAPILDIKTAN sonra biçim çevrilir: aynı cümlenin iki biçimi farklı kümelere düşmez
    if args.stt_bicimi != "orijinal":
        for k in ("dogrulama", "test"):
            kumeler[k] = [satiri_cevir(s) for s in kumeler[k]]
        stt = [satiri_cevir(s) for s in kumeler["egitim"]]
        kumeler["egitim"] = (kumeler["egitim"] + stt) if args.stt_bicimi == "ikisi" else stt
        kumeler = {k: [s for s in v if s["tokenler"]] for k, v in kumeler.items()}  # sadece noktalamalı satır kalmasın
    for yol in args.ek_egitim:
        ek = oku(yol)
        if args.baglam:  # "-stt" kopyalarının bağlamı asıl diyalogdan
            baglam_ekle(ek, args.baglam, kaynak=satirlar + ek)  # şablon gibi kendi diyaloğu olan ek veri de
        print(f"+ {yol}: {len(ek)} sıra yalnız eğitime eklendi")
        kumeler["egitim"] += [s for s in ek if s["tokenler"]]
    if args.stt_bozma > 0:
        from stt_bozma import bozuk_kopyalar

        bozuk = bozuk_kopyalar(kumeler["egitim"], args.stt_bozma, args.tohum)
        print(f"+ ses tanıma hatası taklidi: {len(bozuk)} bozuk kopya yalnız eğitime eklendi")
        kumeler["egitim"] += bozuk
    for k, v in kumeler.items():
        print(f"{k:10s} {len(v):6d} sıra  ({'STT biçimi' if args.stt_bicimi != 'orijinal' and k != 'egitim' else args.stt_bicimi})")
    if not kumeler["egitim"] or not kumeler["dogrulama"]:
        sys.exit("Eğitim ya da doğrulama kümesi boş: daha fazla veri gerekli.")
    (cikti / "bolum.json").write_text(json.dumps(bolum, ensure_ascii=False, indent=1), encoding="utf-8")
    # yeniden üretilebilirlik: modelin hangi komut ve veriyle eğitildiği model klasöründe kalır
    (cikti / "egitim_komutu.json").write_text(json.dumps(
        {"komut": "python " + " ".join(sys.argv), "ayarlar": vars(args),
         "sira_sayisi": {k: len(v) for k, v in kumeler.items()}}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForTokenClassification.from_pretrained(
        args.model, num_labels=len(ETIKET_LISTESI), id2label=ID2ETIKET, label2id=ETIKET2ID,
        ignore_mismatched_sizes=True,
    )
    veri = {k: KelimeVeriSeti(v, tokenizer, args.max_uzunluk, baglamli=bool(args.baglam))
            for k, v in kumeler.items() if v}

    adim = math.ceil(len(veri["egitim"]) / args.batch) * args.epok
    egitim_args = TrainingArguments(
        output_dir=str(cikti / "kontrol_noktalari"),
        num_train_epochs=args.epok,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch * 2,
        learning_rate=args.ogrenme_orani,
        weight_decay=0.01,
        warmup_steps=int(adim * 0.1),  # ilk %10 adımda öğrenme oranı yavaşça artar
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="esnek_f1",
        greater_is_better=True,
        fp16=torch.cuda.is_available(),
        logging_steps=50,
        report_to=[],
        seed=args.tohum,
    )
    trainer = Trainer(
        model=model,
        args=egitim_args,
        train_dataset=veri["egitim"],
        eval_dataset=veri["dogrulama"],
        data_collator=DataCollatorForTokenClassification(tokenizer),
        compute_metrics=metrik_hesapla,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=args.sabir)],
    )
    trainer.train()
    trainer.save_model(str(cikti))
    tokenizer.save_pretrained(str(cikti))
    if args.baglam:
        baglam_yaz(cikti, args.baglam)

    sonuc: dict = {"temel_model": args.model, "veri": args.veri,
                   "sira_sayisi": {k: len(v) for k, v in kumeler.items()}}
    hedef = "test" if "test" in veri else "dogrulama"
    cikti_tahmin = trainer.predict(veri[hedef])
    gercek, tahmin = tahminleri_coz(cikti_tahmin.predictions, cikti_tahmin.label_ids)
    rapor = classification_report(gercek, tahmin, mode="strict", scheme=BILOU, output_dict=True, zero_division=0)
    sonuc[hedef] = {k: {m: round(float(x), 4) for m, x in v.items()} for k, v in rapor.items()}
    sonuc[hedef + "_esnek"] = {k: round(v, 4) for k, v in esnek_skor(gercek, tahmin).items()}
    print("Esnek (aynı tür, örtüşen öbek): " + "  ".join(f"{k}={v:.3f}" for k, v in sonuc[hedef + "_esnek"].items()))
    print(f"\n=== {hedef} kümesi ===")
    print(classification_report(gercek, tahmin, mode="strict", scheme=BILOU, digits=3, zero_division=0))
    (cikti / "metrikler.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Model kaydedildi → {cikti}")


if __name__ == "__main__":
    main()
