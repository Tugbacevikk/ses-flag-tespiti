"""GERÇEK Türkçe konuşmada STT ölçüm seti: YODAS kesitleri (yodas_ara.py indir çıktısı) + elle yazılmış altyazıları.

    python src/stt_gercek_hazirla.py
    python src/whisper_olc.py large-v3-turbo modeller/whisper-tel-ct2 --adet 0 --gercek data/stt_gercek/telefon --cihaz cpu

Çıktı (yalnız yerel; repoya girmez):
  data/stt_gercek/temiz/<ad>.wav + <ad>.txt     kesitin kendisi + altyazı metni (doğru cevap)
  data/stt_gercek/telefon/<ad>.wav + <ad>.txt   aynı ses, telefon hattından geçmiş gibi (telefon_boz, "orta", sabit tohum)
Altyazı kusursuz değildir (elle yüklenmiş olsa da); modelleri KARŞILAŞTIRMAK için yeterli, mutlak WER için yaklaşık.
Common Voice okunmuş cümledir; bu set gerçek, doğal konuşmadır (devrik, yarım cümle, ağız).
Bu videolar ileride Whisper eğitimine YODAS'tan veri alınırsa dışlanır (whisper_egit.py bulunan.jsonl'u okur).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ses_uret import SR, telefon_boz, yeniden_ornekle  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


def kayitlari_oku(bulunan: Path, en_az_kelime: int = 3) -> list[tuple[str, str]]:
    """[(wav dosya adı, doğru metin)]. Wav, kesit ve komşularının birleşimi; metin de komşuların altyazısı."""
    out = []
    for satir in bulunan.read_text(encoding="utf-8").splitlines():
        if not satir.strip():
            continue
        k = json.loads(satir)
        metin = " ".join((k.get("baglam_metni") or k.get("metin") or "").split())
        if k.get("dosya") and len(metin.split()) >= en_az_kelime:
            out.append((k["dosya"], metin))
    return out


def main() -> None:
    import soundfile as sf

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yodas", type=Path, default=KOK / "data" / "yodas")
    ap.add_argument("--cikti", type=Path, default=KOK / "data" / "stt_gercek")
    ap.add_argument("--zorluk", default="orta", help="telefon bozması: kolay | orta | zor")
    a = ap.parse_args()

    bulunan = a.yodas / "bulunan.jsonl"
    if not bulunan.exists():
        sys.exit(f"{bulunan} yok: önce python src/yodas_ara.py ara / indir")
    temiz, tel = a.cikti / "temiz", a.cikti / "telefon"
    temiz.mkdir(parents=True, exist_ok=True)
    tel.mkdir(parents=True, exist_ok=True)
    adet, toplam_sn = 0, 0.0
    for i, (dosya, metin) in enumerate(kayitlari_oku(bulunan)):
        wav = a.yodas / dosya
        if not wav.exists():
            continue
        x, oran = sf.read(str(wav), dtype="float32", always_2d=True)
        x = yeniden_ornekle(x.mean(axis=1), oran, SR)
        ad = Path(dosya).stem
        sf.write(temiz / f"{ad}.wav", x, SR)
        y = telefon_boz(x, a.zorluk, random.Random(i), np.random.default_rng(i))
        sf.write(tel / f"{ad}.wav", y, SR)
        for k in (temiz, tel):
            (k / f"{ad}.txt").write_text(metin, encoding="utf-8")
        adet += 1
        toplam_sn += len(x) / SR
    print(f"{adet} kesit, toplam {toplam_sn / 60:.1f} dk → {temiz} ve {tel}")


if __name__ == "__main__":
    main()
