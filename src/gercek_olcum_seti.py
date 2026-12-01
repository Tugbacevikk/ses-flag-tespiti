"""Kimsenin konuşup kayıt yapmasına gerek kalmadan GERÇEK İNSAN SESİYLE ölçüm seti kurar.

Kaynak: YODAS'tan indirilmiş gerçek konuşma kesitleri (data/yodas/*.wav) + Veri İnceleme'de kontrol edilmiş
etiketleri (data/bilou/gercek_ses_kontrollu.jsonl). Her ses telefon hattından geçmiş gibi bozulur
(8 kHz, G.711 A-law, isteğe bağlı gürültü) ve yanına doğru cevap (.json) yazılır; uctan_uca.py ile ölçülür.

    python src/gercek_olcum_seti.py                      # → data/gercek_olcum/
    python src/gercek_olcum_seti.py --gurultu 15         # gürültülü hat
    python src/uctan_uca.py data/gercek_olcum --api http://localhost:8001

Doğru cevap, kontrol edilmiş satırların metni ve etiketleridir (sesin temiz hâlinden çıkan, insanın onayladığı
metin). Telefon hattı bozulmasıyla STT daha çok hata yaparsa ve flag kaçarsa ölçüm bunu gösterir.
Yalnız TÜM satırları kontrol edilmiş kayıtlar alınır.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from ses_uret import SR, gurultu_ekle, hat, wav_yaz, yeniden_ornekle  # noqa: E402

KOK = Path(__file__).parent.parent


def main() -> None:
    import soundfile as sf

    ap = argparse.ArgumentParser()
    ap.add_argument("--etiketler", default=str(KOK / "data" / "bilou" / "gercek_ses_kontrollu.jsonl"))
    ap.add_argument("--ses", default=str(KOK / "data" / "yodas"))
    ap.add_argument("--cikti", default=str(KOK / "data" / "gercek_olcum"))
    ap.add_argument("--hat", default="g711", help="g711 (telefon) | genis (bozmadan)")
    ap.add_argument("--gurultu", type=float, default=None, help="SNR dB; boş: gürültü yok")
    a = ap.parse_args()

    satirlar = [json.loads(l) for l in Path(a.etiketler).open(encoding="utf-8") if l.strip()]
    kayit: dict[str, list[dict]] = defaultdict(list)
    for s in satirlar:
        kayit[s["id"].rsplit("_", 1)[0]].append(s)
    cikti = Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(5)
    yazilan, atlanan, flag = 0, 0, defaultdict(int)
    for ad, ss in sorted(kayit.items()):
        wav = Path(a.ses) / f"{ad}.wav"
        if not wav.exists() or not all(s.get("kontrol") for s in ss):
            atlanan += 1
            continue
        ss.sort(key=lambda s: s["id"])
        siralar = []
        for s in ss:
            sp = bilou_to_spans(s["tokenler"], s["etiketler"])
            for x in sp:
                flag[x["tur"]] += 1
            siralar.append({"konusmaci": "MUSTERI", "metin": " ".join(s["tokenler"]),
                            "flagler": [{"tur": x["tur"], "bas": x["bas"], "bit": x["bit"],
                                         "metin": " ".join(s["tokenler"][x["bas"]: x["bit"] + 1])} for x in sp]})
        x, oran = sf.read(wav, dtype="float32", always_2d=True)
        x = yeniden_ornekle(x.mean(axis=1), oran, SR)
        y, oran2 = hat(x, a.hat)
        if a.gurultu is not None:
            y = gurultu_ekle(y, a.gurultu, rng)
        wav_yaz(cikti / f"{ad}.wav", y, oran2)
        (cikti / f"{ad}.json").write_text(json.dumps({"id": ad, "kaynak": "yodas+inceleme", "hat": a.hat,
                                                      "gurultu_snr": a.gurultu, "siralar": siralar},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
        yazilan += 1
    print(f"{yazilan} kayıt → {cikti} (flag: {dict(flag)}); {atlanan} kayıt atlandı (ses yok ya da kontrol eksik)")
    print(f"ölç: python src/uctan_uca.py {cikti} --api http://localhost:8001")


if __name__ == "__main__":
    sys.exit(main())
