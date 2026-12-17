"""Google FLEURS Türkçe (tr_tr) test bölümünü bağımsız ses tanıma testi için hazırlar: <ad>.wav + <ad>.txt çiftleri
(src/whisper_olc.py --gercek biçimi). Yalnız TEST içindir; eğitime girmez, repoya konmaz (NOTICE.md; CC BY 4.0).

    pip install huggingface_hub
    python src/fleurs_hazirla.py --cikti data/fleurs/tr_test
    python src/whisper_olc.py modeller/whisper-tel2-ct2 --adet 0 --gercek data/fleurs/tr_test --gercek-ad fleurs \\
        --gercek-adet 500 --cihaz cpu --jiwer

Doğru metin olarak FLEURS'un küçük harfli, noktalamasız "transcription" sütunu kullanılır (WER hesabı zaten
normalleştirir; src/uctan_uca.py normal()).
"""
from __future__ import annotations

import argparse
import csv
import io
import tarfile
from pathlib import Path

DEPO = "google/fleurs"


def tsv_oku(metin: str) -> dict[str, str]:
    """FLEURS tsv: kimlik, dosya adı, ham metin, normal metin, ... → {dosya adı: normal metin}."""
    out = {}
    for satir in csv.reader(io.StringIO(metin), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(satir) >= 4 and satir[1].endswith(".wav"):
            out[satir[1]] = satir[3].strip()
    return out


def cikar(tar_yolu: Path, metinler: dict[str, str], cikti: Path) -> int:
    """tar içindeki .wav'ları (yalnız tsv'de olanlar) cikti/<ad>.wav + <ad>.txt olarak yazar."""
    cikti.mkdir(parents=True, exist_ok=True)
    n = 0
    with tarfile.open(tar_yolu) as t:
        for uye in t.getmembers():
            ad = Path(uye.name).name
            if not uye.isfile() or ad not in metinler:
                continue
            f = t.extractfile(uye)
            if f is None:
                continue
            (cikti / ad).write_bytes(f.read())
            (cikti / ad).with_suffix(".txt").write_text(metinler[ad] + "\n", encoding="utf-8")
            n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cikti", default="data/fleurs/tr_test")
    ap.add_argument("--bolum", default="test", choices=["test", "dev"])
    a = ap.parse_args()

    from huggingface_hub import hf_hub_download

    tsv = hf_hub_download(DEPO, f"data/tr_tr/{a.bolum}.tsv", repo_type="dataset")
    tar = hf_hub_download(DEPO, f"data/tr_tr/audio/{a.bolum}.tar.gz", repo_type="dataset")
    metinler = tsv_oku(Path(tsv).read_text(encoding="utf-8"))
    n = cikar(Path(tar), metinler, Path(a.cikti))
    print(f"{n} ses + metin → {a.cikti} (tsv'de {len(metinler)} satır)")


if __name__ == "__main__":
    main()
