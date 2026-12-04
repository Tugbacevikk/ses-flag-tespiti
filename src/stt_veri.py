"""STT-hatalı eğitim verisi: etiketli cümleleri seslendirip telefon hattından ve mihu STT'den geçirir, etiketleri
STT'nin (bozuk) çıktısına taşır. Flag modeli "amına kodumun" → "amarok odunun" gibi STT bozulmalarını da görsün.

    # Seslen TTS servisi açık olmalı (sesli-asistan-gateway: python -m sesli_asistan.tts → :5600)
    python src/stt_veri.py --veri data/bilou/diyaloglar_v3.jsonl data/bilou/diyaloglar_sikayet.jsonl ...
    → data/bilou/stt_egitim.jsonl   (sonra: egit.py ... --ek-egitim data/bilou/stt_egitim.jsonl)

Yalnız EĞİTİM bölümündeki diyaloglar kullanılır (egit.py ile aynı bölme: test/doğrulama sızmaz). Her cümle: rastgele
TTS sesi ve hız → G.711 8 kHz (çoğunlukla) + gürültü → mihu STT → kelime hizalaması (uctan_uca ile aynı Levenshtein)
→ her etiket öbeği STT çıktısında karşılık gelen kelimelere taşınır; öbeğin içine STT'nin eklediği kelimeler de
öbeğe katılır. Çok bozuk (WER yüksek) cümleler atılır. Kaldığı yerden sürer (--cikti'deki kimlikler atlanır).
İşlemcide çalışır (ekran kartı gerekmez).

Gürültülü TEST kümesi (modelleri bozuk metinde adil karşılaştırmak için; eğitimde görülmeyen diyaloglar):
    python src/stt_veri.py --bolum test --stt whisper --veri <egit.py ile aynı dosyalar>
    → data/bilou/stt_test_whisper.jsonl   (sonra: karsilastir.py ... --veri data/bilou/stt_test_whisper.jsonl)
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from bilou import bilou_to_spans  # noqa: E402
from egit import diyalog_id, kume  # noqa: E402
from ses_uret import SR, seslen_tts, telefon_boz  # noqa: E402
from uctan_uca import normal, wer  # noqa: E402

KOK = Path(__file__).parent.parent


def hizala_benzer(a: list[str], b: list[str]) -> list[int | None]:
    """Levenshtein hizalaması, değiştirme maliyeti harf benzerliğine göre (0 aynı … 1 hiç benzemez): STT
    "kodumun"u "odunun" yazınca eşit maliyetli yollar arasında benzer kelimeler eşleşsin."""
    from difflib import SequenceMatcher

    n, m = len(a), len(b)
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = float(i)
    for j in range(m + 1):
        d[0][j] = float(j)
    maliyet = [[1 - SequenceMatcher(None, x, y).ratio() for y in b] for x in a]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + maliyet[i - 1][j - 1])
    es: list[int | None] = [None] * n
    i, j = n, m
    while i > 0 and j > 0:
        if abs(d[i][j] - (d[i - 1][j - 1] + maliyet[i - 1][j - 1])) < 1e-9:
            if maliyet[i - 1][j - 1] < 0.75:  # hiç benzemeyen kelime eşleşme sayılmaz
                es[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif abs(d[i][j] - (d[i - 1][j] + 1)) < 1e-9:
            i -= 1
        else:
            j -= 1
    return es


def etiket_tasi(ref_tok: list[str], ref_et: list[str], hyp: list[str]) -> tuple[list[str], list[str]]:
    """Temiz cümlenin etiketlerini STT çıktısına taşır. Dönen: (ref normal kelimeleri, hyp etiketleri)."""
    ref, oge = [], []  # normal kelimeler ve her birinin öbek numarası (None = O)
    spans = bilou_to_spans(ref_tok, ref_et)
    tok_oge: list[int | None] = [None] * len(ref_tok)
    for n, sp in enumerate(spans):
        for i in range(sp["bas"], sp["bit"] + 1):
            tok_oge[i] = n
    for t, o in zip(ref_tok, tok_oge):
        for k in normal(t):
            ref.append(k)
            oge.append(o)
    es = hizala_benzer(ref, hyp)
    hyp_oge: list[int | None] = [None] * len(hyp)
    for i, j in enumerate(es):
        if j is not None and oge[i] is not None:
            hyp_oge[j] = oge[i]
    # öbek içine STT'nin eklediği kelimeler (en çok 2 kelime uzaktaki iki yanı aynı öbek) öbeğe katılır
    for j in range(len(hyp)):
        if hyp_oge[j] is None:
            sol = next((hyp_oge[k] for k in range(j - 1, max(-1, j - 3), -1) if hyp_oge[k] is not None), None)
            sag = next((hyp_oge[k] for k in range(j + 1, min(len(hyp), j + 3)) if hyp_oge[k] is not None), None)
            if sol is not None and sol == sag:
                hyp_oge[j] = sol
    et = ["O"] * len(hyp)
    j = 0
    while j < len(hyp):
        o = hyp_oge[j]
        if o is None:
            j += 1
            continue
        k = j
        while k + 1 < len(hyp) and hyp_oge[k + 1] == o:
            k += 1
        tur = spans[o]["tur"]
        if j == k:
            et[j] = f"U-{tur}"
        else:
            et[j], et[k] = f"B-{tur}", f"L-{tur}"
            for x in range(j + 1, k):
                et[x] = f"I-{tur}"
        j = k + 1
    return ref, et


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--veri", nargs="+", required=True, help="BILOU dosyaları (egit.py --veri ile aynı)")
    ap.add_argument("--cikti", default=None, help="varsayılan: eğitimde data/bilou/stt_egitim.jsonl, testte "
                    "data/bilou/stt_test_<stt>.jsonl")
    ap.add_argument("--bolum", choices=["egitim", "test"], default="egitim",
                    help="test: gürültülü TEST kümesi (karsilastir.py --veri ile; modeller bu cümleleri görmez)")
    ap.add_argument("--stt", choices=["mihu", "whisper"], default="mihu",
                    help="metni hangi STT yazsın (sistemde artık whisper; ölçüm için whisper önerilir)")
    ap.add_argument("--whisper-cihaz", default="auto")
    ap.add_argument("--tts", default="http://127.0.0.1:5600")
    ap.add_argument("--adet", type=int, default=0, help="en çok kaç cümle (0 = hepsi)")
    ap.add_argument("--temsilci-orani", type=float, default=0.15, help="flag'siz temsilci cümlelerinden pay")
    ap.add_argument("--en-cok-wer", type=float, default=0.7, help="bundan bozuk cümleler atılır")
    ap.add_argument("--test-orani", type=float, default=0.1)
    ap.add_argument("--dogrulama-orani", type=float, default=0.1)
    ap.add_argument("--tohum", type=int, default=7)
    ap.add_argument("--zorluk", choices=["kolay", "orta", "zor"], default="zor",
                    help="kolay: temiz ses (WER ~%%13 çıktı); zor: hızlı konuşma, düşük SNR, kırpılan ses, uğultu "
                         "(gerçek çağrılara yakın bozulma)")
    a = ap.parse_args()

    from flagapi.ayarlar import Ayarlar
    from flagapi.stt import MihuStt

    r = random.Random(a.tohum)
    g = np.random.default_rng(a.tohum)
    satirlar = []
    for yol in a.veri:
        for l in open(yol, encoding="utf-8"):
            if not l.strip():
                continue
            s = json.loads(l)
            if kume(diyalog_id(s["id"]), a.test_orani, a.dogrulama_orani) != a.bolum or not s["tokenler"]:
                continue
            if s.get("konusmaci", "MUSTERI") != "MUSTERI" and (a.bolum == "test" or r.random() > a.temsilci_orani):
                continue
            satirlar.append(s)
    r.shuffle(satirlar)
    cikti = Path(a.cikti or ("data/bilou/stt_egitim.jsonl" if a.bolum == "egitim" else f"data/bilou/stt_test_{a.stt}.jsonl"))
    yapilan = {json.loads(l)["id"] for l in cikti.open(encoding="utf-8")} if cikti.exists() else set()
    satirlar = [s for s in satirlar if s["id"] + "-stt" not in yapilan]
    if a.adet:
        satirlar = satirlar[: max(0, a.adet - len(yapilan))]
    print(f"{len(satirlar)} cümle seslendirilecek ({len(yapilan)} daha önce yapılmış)", flush=True)
    if not satirlar:
        return

    seslendir, sesler = seslen_tts(a.tts)
    ayar = Ayarlar()
    if a.stt == "whisper":
        from flagapi.stt import WhisperStt, whisper_modeli

        stt = WhisperStt(whisper_modeli(ayar.whisper_model, Path(__file__).resolve().parents[1]), a.whisper_cihaz,
                         ayar.whisper_is_parcacigi, isin=ayar.whisper_isin)
    else:
        stt = MihuStt(ayar.mihu_dir, ayar.stt_is_parcacigi)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tut = atilan = 0
    toplam_wer = [0, 0]
    with cikti.open("a", encoding="utf-8") as f:
        for n, s in enumerate(satirlar, 1):
            metin = " ".join(s["tokenler"])
            hiz = {"kolay": (0.9, 1.15), "orta": (0.8, 1.2), "zor": (0.68, 1.3)}[a.zorluk]
            try:
                x = seslendir(metin, r.choice(sesler), r.uniform(*hiz))  # length_scale küçük = hızlı
            except Exception as e:  # noqa: BLE001 — TTS bir cümlede hata verirse geç
                print(f"  TTS hatası ({s['id']}): {e}")
                continue
            x = np.concatenate([np.zeros(int(SR * 0.3), np.float32), x, np.zeros(int(SR * 0.3), np.float32)])
            arka = (lambda: seslendir(" ".join(r.choice(satirlar)["tokenler"]), r.choice(sesler), r.uniform(0.8, 1.2))) \
                if len(satirlar) > 1 else None
            x = telefon_boz(x, a.zorluk, r, g, diger=arka)
            hyp = [k for kel in stt.yaz(x) for k in normal(kel.metin)]
            if not hyp:
                atilan += 1
                continue
            ref, et = etiket_tasi(s["tokenler"], s["etiketler"], hyp)
            hata, uzun = wer(ref, hyp)
            toplam_wer[0] += hata
            toplam_wer[1] += uzun
            if uzun and hata / uzun > a.en_cok_wer:
                atilan += 1
                continue
            f.write(json.dumps({"id": s["id"] + "-stt", "konusmaci": s.get("konusmaci", "MUSTERI"),
                                "tokenler": hyp, "etiketler": et, "kaynak": "stt"}, ensure_ascii=False) + "\n")
            tut += 1
            if n % 50 == 0 or n == len(satirlar):
                f.flush()
                gecen = time.time() - t0
                print(f"  {n}/{len(satirlar)} · tutulan {tut} · atılan {atilan} · ortalama WER "
                      f"%{100 * toplam_wer[0] / max(1, toplam_wer[1]):.0f} · kalan ~{gecen / n * (len(satirlar) - n) / 60:.0f} dk",
                      flush=True)
    print(f"bitti → {cikti}: {tut} cümle eklendi, {atilan} atıldı")


if __name__ == "__main__":
    main()
