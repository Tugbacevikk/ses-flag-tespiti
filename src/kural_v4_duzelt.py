"""Etiketli BILOU verisine v4 kurallarının KESİN (kelimeye bakarak güvenle yapılabilen) kısmını uygular.

K-020: hizmeti/ürünü kötüleme («rezalet», «berbat», «dandik», «iki paralık», «rezil» hizmet) KÜFÜR değil ŞİKAYET'tir.
Eski veride bunlar KÜFÜR etiketliyse ŞİKAYET'e çevrilir; bitişik ŞİKAYET öbekleriyle birleştirilir.
Diğer v4 kuralları (sorun açılışı, koşullu tehdit, dolaylı iade) kelimeyle güvenle bulunamaz: onları şablon verisi
(sablon_veri.py) ve LLM ile yeniden etiketleme (yeniden_etiketle.py) öğretir.

    python src/kural_v4_duzelt.py data/bilou/a.jsonl data/bilou/b.jsonl      # → a_v4.jsonl, b_v4.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from toparla import _bilou, _sade, bitisikleri_birlestir  # noqa: E402

KOTULEME = {"rezalet", "rezaletsiniz", "berbat", "dandik", "çürük", "kalitesiz", "iki", "paralık", "rezil", "rezillik",
            "felaket", "saçmalık", "skandal", "bu", "ne", "bir", "tam", "hizmet", "hizmetiniz"}
CEKIRDEK = {"rezalet", "berbat", "dandik", "çürük", "kalitesiz", "paralık", "rezil", "rezillik", "felaket",
            "saçmalık", "skandal", "rezaletsiniz"}


def duzelt(satir: dict) -> tuple[dict, int]:
    k, et = satir["tokenler"], satir["etiketler"]
    spanlar, n = bilou_to_spans(k, et), 0
    for s in spanlar:
        sozler = {_sade(x) for x in k[s["bas"]: s["bit"] + 1]}
        if s["tur"] == "KUFUR" and sozler <= KOTULEME and sozler & CEKIRDEK:
            s["tur"], n = "SIKAYET", n + 1
    if not n:
        return satir, 0
    return {**satir, "etiketler": bitisikleri_birlestir(k, _bilou(len(k), spanlar))}, n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosyalar", nargs="+", type=Path)
    a = ap.parse_args()
    for yol in a.dosyalar:
        cikti, toplam = yol.with_name(yol.stem + "_v4.jsonl"), 0
        with yol.open(encoding="utf-8") as g, cikti.open("w", encoding="utf-8") as c:
            for l in g:
                if not l.strip():
                    continue
                s, n = duzelt(json.loads(l))
                toplam += n
                c.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"{yol.name}: {toplam} KÜFÜR → ŞİKAYET → {cikti.name}")


if __name__ == "__main__":
    main()
