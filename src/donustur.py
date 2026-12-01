"""Ham LLM diyaloglarını BILOU etiketli eğitim verisine çevirir ve kalite raporu verir.

    python src/donustur.py --girdi data/raw/diyaloglar.jsonl --cikti data/bilou/veri.jsonl

Çıktıda her satır bir konuşma sırasıdır:
    {"id": "dlg_00001_03", "konusmaci": "MUSTERI", "tokenler": [...], "etiketler": [...]}
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_cevir  # noqa: E402
from toparla import bitisikleri_birlestir  # noqa: E402


def eski_bicim(dlg: dict) -> bool:
    """İlk (metin kopyalamalı) üretim denemesinin kaydı mı? Yeni kayıtlarda 'diyalog_modeli' (uret.py)
    ya da 'kaynak' (gercek_etiketle.py) alanı vardır."""
    return "diyalog_modeli" not in dlg and "kaynak" not in dlg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--girdi", default="data/raw/diyaloglar.jsonl")
    ap.add_argument("--cikti", default="data/bilou/veri.jsonl")
    ap.add_argument("--sorunlu", default="data/bilou/sorunlu.jsonl",
                    help="flag'i metinde bulunamayan sıralar buraya yazılır (elle kontrol için)")
    ap.add_argument("--eksik-atla", action="store_true",
                    help="senaryoda istenip etiketlenmemiş tür olan diyalogları atla (gözden kaçmış flag riski)")
    args = ap.parse_args()

    Path(args.cikti).parent.mkdir(parents=True, exist_ok=True)
    sayac, flag_sayac = Counter(), Counter()

    with open(args.girdi, encoding="utf-8") as gf, \
         open(args.cikti, "w", encoding="utf-8") as cf, \
         open(args.sorunlu, "w", encoding="utf-8") as sf:
        for satir in gf:
            dlg = json.loads(satir)
            sayac["diyalog"] += 1
            if eski_bicim(dlg):
                sayac["eski_bicim_atlandi"] += 1  # ilk qwen denemesi: kekeleme, BILGI türü, tutarsız etiket
                continue
            if dlg.get("kisisel_veri"):
                sayac["kisisel_veri_atlandi"] += 1  # kimlik/telefon benzeri numara: eğitime alma
                continue
            for tur in dlg.get("eksik_flagler", []):
                sayac[f"eksik_{tur}"] += 1
            if args.eksik_atla and dlg.get("eksik_flagler"):
                sayac["eksik_diyalog_atlandi"] += 1
                continue
            sayac["kufur_eklendi"] += bool(dlg.get("kufur_eklendi"))
            sayac["gecersiz_etiket_atildi"] += dlg.get("gecersiz_etiket", 0)
            for n, sira in enumerate(dlg["siralar"]):
                konusmaci = sira.get("konusmaci", "").upper()
                flagler = sira.get("flagler") or []
                if konusmaci != "MUSTERI" and flagler:
                    sayac["temsilci_flag_atildi"] += len(flagler)
                    flagler = []  # kural: temsilci asla etiketlenmez

                tokenler, etiketler, uyarilar = bilou_cevir(sira.get("metin", ""), flagler)
                if not tokenler:
                    continue
                sid = f"{dlg['id']}_{n:02d}"
                if uyarilar:
                    sayac["sorunlu_sira"] += 1
                    sf.write(json.dumps({"id": sid, "metin": sira.get("metin"), "flagler": flagler,
                                         "uyarilar": uyarilar}, ensure_ascii=False) + "\n")
                    continue  # şüpheli örneği eğitime sokma

                birlesik = bitisikleri_birlestir(tokenler, etiketler)  # kural v2: art arda aynı tür tek öbek
                sayac["bitisik_birlestirildi"] += (sum(e[:2] in ("B-", "U-") for e in etiketler)
                                                   - sum(e[:2] in ("B-", "U-") for e in birlesik))
                etiketler = birlesik
                for e in etiketler:
                    if e[:2] in ("B-", "U-"):
                        flag_sayac[e[2:]] += 1
                sayac["sira"] += 1
                cf.write(json.dumps({"id": sid, "konusmaci": konusmaci, "tokenler": tokenler,
                                     "etiketler": etiketler}, ensure_ascii=False) + "\n")

    print("=== Rapor ===")
    for k, v in sayac.items():
        print(f"{k:25s} {v}")
    print("--- flag dağılımı ---")
    for k, v in flag_sayac.most_common():
        print(f"{k:25s} {v}")


if __name__ == "__main__":
    main()
