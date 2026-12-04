"""Gece ön eğitimi (kendi-dil-modeli-v2) bittikten sonraki bütün adımları sırayla çalıştırır ve özet yazar.

    python src/sabah_hatti.py            # hepsi (~1,5 saat, ekran kartı)
    python src/sabah_hatti.py --kuru     # yalnız ne çalışacağını göster
    python src/sabah_hatti.py --atla 1 2 # bitmiş adımları atla (numaralar aşağıdaki listede)

Adımlar:
  1 alan uyarlaması      kendi-dil-modeli-v2 → kendi-dil-modeli-v2-alan (bütün kelime maskeleme)
  2 flag modeli          v2-alan üstünde, 5 veri dosyası (şikâyet diyalogları dahil) → flag-model-kendi-v2
  3 rol modeli           v2-alan üstünde → rol-modeli-v2
  4 metinden konuşmacı   v2-alan üstünde → konusmaci-metin
  5 ONNX                 flag-model-kendi-v2
  6 karşılaştırma        kendi-alan / BERTurk v3 / kendi-sik / kendi-v2, önceki tablolarla aynı test cümleleri
Bir adım hata verirse durur (sonraki adımlar ona bağlı). Her adımın çıktısı data/raporlar/sabah_<tarih>/ içine,
son satırları özete yazılır. Backend'e dokunmaz; yeni modelleri sisteme almak ayrı karar.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).parent.parent
M = "modeller"
ESKI_VERI = ["data/bilou/gercek_v3.jsonl", "data/bilou/diyaloglar_v3.jsonl", "data/bilou/yodas_v3.jsonl",
             "data/bilou/diyaloglar_iade.jsonl"]
VERI = ESKI_VERI + ["data/bilou/diyaloglar_sikayet.jsonl"]

ADIMLAR = [
    (1, "alan uyarlaması", ["src/dil_modeli.py", "uyarla", "--baslangic", f"{M}/kendi-dil-modeli-v2",
                            "--cikti", f"{M}/kendi-dil-modeli-v2-alan", "--tam-kelime"], f"{M}/kendi-dil-modeli-v2"),
    (2, "flag modeli", ["src/egit.py", "--veri", *VERI, "--model", f"{M}/kendi-dil-modeli-v2-alan",
                        "--cikti", f"{M}/flag-model-kendi-v2", "--epok", "10", "--ogrenme-orani", "1e-4"], None),
    (3, "rol modeli", ["src/rol_egit.py", "--model", f"{M}/kendi-dil-modeli-v2-alan", "--cikti", f"{M}/rol-modeli-v2"],
     None),
    (4, "metinden konuşmacı", ["src/konusmaci_metin_egit.py", "--model", f"{M}/kendi-dil-modeli-v2-alan",
                               "--cikti", f"{M}/konusmaci-metin"], None),
    (5, "ONNX", ["src/onnx_cevir.py", f"{M}/flag-model-kendi-v2"], None),
    # ilk model test cümlelerini belirler: kendi-alan eski 4 dosyayla eğitildi (önceki tablolarla aynı 498 cümle)
    (6, "karşılaştırma", ["src/karsilastir.py", f"{M}/flag-model-kendi-alan", f"{M}/flag-model-v3",
                          f"{M}/flag-model-kendi-sik", f"{M}/flag-model-kendi-v2", "--veri", *ESKI_VERI], None),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kuru", action="store_true")
    ap.add_argument("--atla", type=int, nargs="*", default=[])
    a = ap.parse_args()
    klasor = KOK / "data" / "raporlar" / f"sabah_{datetime.now():%Y%m%d_%H%M}"
    ozet: list[str] = []
    for no, ad, komut, gerekli in ADIMLAR:
        if no in a.atla:
            print(f"[{no}] {ad}: atlandı")
            continue
        print(f"\n[{no}] {ad}: python -u {' '.join(komut)}", flush=True)
        if a.kuru:
            continue
        if gerekli and not (KOK / gerekli / "config.json").exists():
            sys.exit(f"{gerekli} yok: gece ön eğitimi bitmemiş ya da kaydedilmemiş. Önce onu bitir.")
        klasor.mkdir(parents=True, exist_ok=True)
        gunluk = klasor / f"{no}_{ad.replace(' ', '_')}.txt"
        t0 = time.time()
        with gunluk.open("w", encoding="utf-8") as f:
            # çıktı boruya gidince Windows cp1254 kullanır ve "→", "·" gibi karakterlerde çöker: UTF-8'e zorla
            ortam = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            p = subprocess.Popen([sys.executable, "-u", *komut], cwd=KOK, stdout=subprocess.PIPE, env=ortam,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            son: list[str] = []
            for satir in p.stdout:
                try:
                    sys.stdout.write(satir)
                except UnicodeEncodeError:  # bu pencere de UTF-8 değilse
                    sys.stdout.write(satir.encode("ascii", "replace").decode())
                f.write(satir)
                if "it/s]" not in satir and satir.strip():
                    son = (son + [satir.rstrip()])[-40:]
            p.wait()
        dk = (time.time() - t0) / 60
        ozet.append(f"=== [{no}] {ad} · {dk:.0f} dk · çıkış {p.returncode} ===\n" + "\n".join(son[-25:]))
        (klasor / "OZET.txt").write_text("\n\n".join(ozet), encoding="utf-8")
        if p.returncode != 0:
            sys.exit(f"\n[{no}] {ad} HATA verdi (çıkış {p.returncode}). Ayrıntı: {gunluk}")
    if not a.kuru:
        print(f"\nBitti. Özet: {klasor / 'OZET.txt'}\nSonra (backend açıkken): python src/konusmaci_olc.py "
              f"--rol-modeli {M}/rol-modeli-v2 --metin-modeli {M}/konusmaci-metin")


if __name__ == "__main__":
    main()
