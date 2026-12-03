"""Damıtma: öğretmen flag modeli (ör. BERTurk v3) etiketsiz metni etiketler; kendi modelimiz bu "öğretmen
etiketleriyle" ek eğitim görür. Kendi modelimize öğretmenden TEK AĞIRLIK geçmez: yalnız öğretmenin cevaplarından
öğrenir (Gemini etiketlerinden öğrendiği gibi). Çalışırken öğretmene ihtiyaç yoktur.

    python src/damit.py --ogretmen modeller/flag-model-v3 \\
        --veri data/bilou/gercek_v3.jsonl data/bilou/diyaloglar_v3.jsonl data/bilou/yodas_v3.jsonl data/bilou/diyaloglar_iade.jsonl
    → data/bilou/damitma.jsonl  (sonra: egit.py ... --ek-egitim data/bilou/damitma.jsonl)

Metin: data/metin/derlem.txt (dil modeli derlemi: altyazılar, konuşmalar). Satırlar ikiye ayrılır:
  - kalıplı: şikâyet / iptal / iade / küfür kalıbı geçenler (yodas_ara.puanla). Flag'li örnek bol olsun diye.
  - rastgele: geri kalanlardan rastgele. Model "her şey flag" demeyi öğrenmesin diye (çoğu O çıkar).
Etiket verisindeki (--veri) cümleler çıkarılır: test cümleleri öğretmen etiketiyle eğitime sızmasın.
Öğretmenin kararsız kaldığı cümleler (--guven altı) atılır.

Derlemde kalıplı cümle az çıkarsa flag'siz satırlar baskın olur; dengelemek için (yeniden etiketlemeden):
    python src/damit.py --dengele data/bilou/damitma.jsonl --flagsiz-kat 1.5   → data/bilou/damitma_dengeli.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans, tokenize  # noqa: E402
from stt_bicimi import stt_bicimine_cevir, tr_kucuk  # noqa: E402

KOK = Path(__file__).parent.parent
DERLEM = KOK / "data" / "metin" / "derlem.txt"


def _anahtar(kelimeler: list[str]) -> str:
    return " ".join(re.sub(r"[^\w]", "", tr_kucuk(k)) for k in kelimeler if re.search(r"\w", k))


def altin_cumleler(dosyalar: list[str]) -> set[str]:
    s = set()
    for yol in dosyalar:
        for l in open(yol, encoding="utf-8"):
            if l.strip():
                s.add(_anahtar(json.loads(l)["tokenler"]))
    return s


def sec(derlem: Path, kalipli: int, rastgele: int, disla: set[str], tohum: int) -> tuple[list[str], list[str]]:
    """Derlemden (rezervuar örnekleme, bellekte tutmadan) kalıplı ve rastgele satırlar."""
    from yodas_ara import puanla

    r = random.Random(tohum)
    k_secim: list[str] = []
    r_secim: list[str] = []
    nk = nr = 0
    for i, l in enumerate(derlem.open(encoding="utf-8")):
        m = l.strip()
        n = len(m.split())
        if not 3 <= n <= 60 or _anahtar(m.split()) in disla:
            continue
        if puanla(m):
            nk += 1
            if len(k_secim) < kalipli:
                k_secim.append(m)
            elif (j := r.randrange(nk)) < kalipli:
                k_secim[j] = m
        else:
            nr += 1
            if len(r_secim) < rastgele:
                r_secim.append(m)
            elif (j := r.randrange(nr)) < rastgele:
                r_secim[j] = m
        if i % 500000 == 0 and i:
            print(f"  derlem {i} satır tarandı · kalıplı aday {nk} · diğer {nr}", flush=True)
    print(f"derlem: kalıplı {nk} adaydan {len(k_secim)}, diğer {nr} adaydan {len(r_secim)} satır seçildi")
    return k_secim, r_secim


def dengele(girdi: str, cikti: str, flagsiz_kat: float, tohum: int) -> None:
    """Var olan damıtma dosyasında flag'siz cümleleri flag'li sayısının en çok flagsiz_kat katına indirir.
    Derlemde kalıplı cümle azsa rastgele satırlar (çoğu O) baskın çıkar ve model "flag yok" demeye kayar."""
    flagli, flagsiz = [], []
    for l in open(girdi, encoding="utf-8"):
        if l.strip():
            (flagli if any(e != "O" for e in json.loads(l)["etiketler"]) else flagsiz).append(l)
    r = random.Random(tohum)
    secilen = r.sample(flagsiz, min(len(flagsiz), int(len(flagli) * flagsiz_kat)))
    satirlar = flagli + secilen
    r.shuffle(satirlar)
    Path(cikti).write_text("".join(satirlar), encoding="utf-8")
    print(f"dengelendi → {cikti}: {len(flagli)} flag'li + {len(secilen)} flag'siz (önce {len(flagsiz)}) = {len(satirlar)}")


def main() -> None:
    if "--dengele" in sys.argv:
        b = argparse.ArgumentParser(description="damıtma dosyasını dengele")
        b.add_argument("--dengele", required=True, help="girdi, ör. data/bilou/damitma.jsonl")
        b.add_argument("--cikti", default="data/bilou/damitma_dengeli.jsonl")
        b.add_argument("--flagsiz-kat", type=float, default=1.5)
        b.add_argument("--tohum", type=int, default=13)
        x = b.parse_args()
        return dengele(x.dengele, x.cikti, x.flagsiz_kat, x.tohum)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ogretmen", required=True)
    ap.add_argument("--onnx", default="", help="öğretmenin ONNX dosyası (işlemcide); boş: PyTorch, ekran kartı "
                                           "varsa onda (çok daha hızlı)")
    ap.add_argument("--veri", nargs="+", required=True, help="etiket verisi (bu cümleler damıtmaya alınmaz)")
    ap.add_argument("--derlem", default=str(DERLEM))
    ap.add_argument("--kalipli", type=int, default=120000)
    ap.add_argument("--rastgele", type=int, default=120000)
    ap.add_argument("--guven", type=float, default=0.6, help="öğretmenin en kararsız kelimesinde en az bu olasılık")
    ap.add_argument("--toplu", type=int, default=64)
    ap.add_argument("--cikti", default="data/bilou/damitma.jsonl")
    ap.add_argument("--tohum", type=int, default=13)
    a = ap.parse_args()

    from tahmin import FlagModeli

    import torch

    cihaz = "cuda" if not a.onnx and torch.cuda.is_available() else "cpu"
    ogretmen = FlagModeli(a.ogretmen, onnx=a.onnx or None, cihaz=cihaz)
    print(f"öğretmen: {a.ogretmen} · {a.onnx or 'PyTorch'} · {cihaz}")
    disla = altin_cumleler(a.veri)
    kalipli, rastgele = sec(Path(a.derlem), a.kalipli, a.rastgele, disla, a.tohum)
    satirlar = [(m, "k") for m in kalipli] + [(m, "r") for m in rastgele]
    random.Random(a.tohum).shuffle(satirlar)

    sayac: Counter = Counter()
    t0 = time.time()
    Path(a.cikti).parent.mkdir(parents=True, exist_ok=True)
    with open(a.cikti, "w", encoding="utf-8") as f:
        for b in range(0, len(satirlar), a.toplu):
            parca = satirlar[b: b + a.toplu]
            kelimeler = []
            for m, _ in parca:
                tok = [x[0] for x in tokenize(m)]
                kelimeler.append(stt_bicimine_cevir(tok, ["O"] * len(tok))[0])  # sistemin gördüğü biçim
            for (m, tur), kel, (et, gv) in zip(parca, kelimeler, ogretmen.etiketle(kelimeler, guven=True)):
                if not kel:
                    continue
                if gv < a.guven:
                    sayac["kararsız_atıldı"] += 1
                    continue
                spans = bilou_to_spans(kel, et)
                for sp in spans:
                    sayac[sp["tur"]] += 1
                sayac["flagli_cumle" if spans else "flagsiz_cumle"] += 1
                f.write(json.dumps({"id": f"dmt_{sayac['flagli_cumle'] + sayac['flagsiz_cumle']:07d}_00",
                                    "konusmaci": "MUSTERI", "tokenler": kel, "etiketler": et,
                                    "kaynak": "kalipli" if tur == "k" else "rastgele"}, ensure_ascii=False) + "\n")
            if (b // a.toplu) % 200 == 0:
                gecen = time.time() - t0
                kalan = gecen / max(1, b + len(parca)) * (len(satirlar) - b - len(parca))
                print(f"  {b + len(parca)}/{len(satirlar)} · {dict(sayac)} · kalan ~{kalan / 60:.0f} dk", flush=True)
    print(f"bitti → {a.cikti}\n" + "\n".join(f"  {k:16s} {v}" for k, v in sayac.most_common()))


if __name__ == "__main__":
    main()
