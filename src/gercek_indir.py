"""Gerçek insan yazısı veri setlerini HuggingFace'ten indirir ve ortak biçime çevirir.

    pip install huggingface_hub pandas pyarrow
    python src/gercek_indir.py                 # hepsini indir
    python src/gercek_indir.py --sadece nanelimon

Çıktı: data/gercek/<ad>.jsonl — her satır {"kaynak", "id", "metin", "orijinal_etiket"}
       data/gercek/<ad>_ozet.txt — dosyalar, sütunlar, örnek satırlar (kontrol için)

Bu metinlerin flag aralıkları YOKTUR; sonraki adımda LLM ile kelime kelime etiketlenip elle kontrol edilecek.
Lisanslar: README'deki "Gerçek veri kaynakları" tablosuna bak. Lisansı belirsiz olan set eğitimde kullanılmadan önce kontrol edilmeli.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

KOK = Path(__file__).parent.parent

KAYNAKLAR = {
    "nanelimon": {"repo": "nanelimon/complaint-classification-dataset", "lisans": "apache-2.0"},
    "offenseval": {"repo": "stefan-it/offenseval2020_tr", "lisans": "cc-by-2.0"},
    "turkishcomplaints": {"repo": "dcantoka/turkishComplaints", "lisans": "BELİRSİZ — kullanmadan önce kontrol et"},
}

METIN_ADAYLARI = ("text", "metin", "tweet", "complaint", "sikayet", "şikayet", "content", "review", "sentence", "body")
ETIKET_ADAYLARI = ("label", "labels", "etiket", "subtask_a", "category", "kategori", "class", "sinif")


def tablo_oku(yol: Path) -> pd.DataFrame | None:
    uz = yol.suffix.lower()
    try:
        if uz == ".parquet":
            return pd.read_parquet(yol)
        if uz in (".csv", ".tsv", ".txt"):
            sep = "\t" if uz == ".tsv" or "\t" in yol.read_text(encoding="utf-8", errors="ignore")[:2000] else ","
            return pd.read_csv(yol, sep=sep, quoting=3 if sep == "\t" else 0, on_bad_lines="skip", dtype=str)
        if uz in (".jsonl", ".json"):
            try:
                return pd.read_json(yol, lines=True, dtype=False)
            except ValueError:
                return pd.read_json(yol, dtype=False)
    except Exception as e:  # noqa: BLE001
        print(f"  ! okunamadı {yol.name}: {e}")
    return None


def sutun_sec(df: pd.DataFrame, adaylar: tuple[str, ...], metin: bool) -> str | None:
    adlar = {c.lower(): c for c in df.columns}
    for a in adaylar:
        if a in adlar:
            return adlar[a]
    if not metin:
        return None
    # isimden bulunamazsa: ortalama uzunluğu en büyük metin sütunu
    yazi = [c for c in df.columns if df[c].dtype == object]
    if not yazi:
        return None
    return max(yazi, key=lambda c: df[c].astype(str).str.len().mean())


def donustur(ad: str, klasor: Path, cikti: Path) -> int:
    dosyalar = [p for p in klasor.rglob("*") if p.is_file() and p.suffix.lower() in
                (".parquet", ".csv", ".tsv", ".jsonl", ".json", ".txt") and ".cache" not in p.parts
                and p.name.lower() not in ("readme.md",)]
    ozet, sayi, gorulen = [], 0, set()
    with cikti.open("w", encoding="utf-8") as f:
        for yol in sorted(dosyalar):
            df = tablo_oku(yol)
            if df is None or df.empty:
                continue
            m = sutun_sec(df, METIN_ADAYLARI, metin=True)
            e = sutun_sec(df, ETIKET_ADAYLARI, metin=False)
            ozet.append(f"{yol.relative_to(klasor)}: {len(df)} satır, sütunlar={list(df.columns)}, metin={m}, etiket={e}")
            for _, r in df.head(3).iterrows():
                ozet.append(f"    örnek: {str(r[m])[:150]!r}" + (f"  etiket={r[e]!r}" if e else ""))
            if m is None:
                continue
            for i, r in df.iterrows():
                metin = " ".join(str(r[m]).split())
                if len(metin) < 5 or metin in gorulen:  # boş ve tekrar eden satırları at
                    continue
                gorulen.add(metin)
                f.write(json.dumps({"kaynak": ad, "id": f"{ad}_{sayi:06d}", "metin": metin,
                                    "orijinal_etiket": None if e is None else str(r[e])}, ensure_ascii=False) + "\n")
                sayi += 1
    (cikti.parent / f"{ad}_ozet.txt").write_text("\n".join(ozet) + f"\n\nToplam (tekrarsız): {sayi}\n", encoding="utf-8")
    return sayi


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sadece", choices=list(KAYNAKLAR))
    ap.add_argument("--klasor", default=str(KOK / "data/gercek"))
    a = ap.parse_args()

    from huggingface_hub import snapshot_download

    hedef = Path(a.klasor)
    hedef.mkdir(parents=True, exist_ok=True)
    for ad, k in KAYNAKLAR.items():
        if a.sadece and ad != a.sadece:
            continue
        print(f"\n=== {ad}  ({k['repo']}, lisans: {k['lisans']})")
        try:
            yol = Path(snapshot_download(repo_id=k["repo"], repo_type="dataset", local_dir=hedef / "ham" / ad))
        except Exception as e:  # noqa: BLE001
            print(f"  ! indirilemedi: {e}")
            continue
        n = donustur(ad, yol, hedef / f"{ad}.jsonl")
        print(f"  {n} metin → {hedef / f'{ad}.jsonl'}")
        print((hedef / f"{ad}_ozet.txt").read_text(encoding="utf-8")[:1500])


if __name__ == "__main__":
    main()
