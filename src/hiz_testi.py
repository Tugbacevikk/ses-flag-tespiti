"""Flag modelinin hızını (ve istenirse doğruluğunu) PyTorch / ONNX fp32 / ONNX int8 için ölçer.

    python src/hiz_testi.py modeller/flag-model
    python src/hiz_testi.py modeller/flag-model --veri data/bilou/veri.jsonl     # + test kümesinde F1
    python src/hiz_testi.py modeller/flag-model --is-parcacigi 2                 # sunucuda az çekirdek varsa

Ölçülenler:
  tek cümle p50 / p95 (ms) : canlı kullanımda bir konuşma sırasının bekleme süresi
  toplu (32) cümle/sn      : kayıt arşivi işlerken verim
  F1                       : int8 sıkıştırmanın doğruluktan ne götürdüğü
Sonuç ayrıca <klasör>/hiz.json dosyasına yazılır.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from egit import diyalog_id, oku  # noqa: E402
from tahmin import FlagModeli  # noqa: E402

YEDEK_CUMLELER = [
    "iyi günler üç gündür internetim çekmiyor kimse de dönüş yapmadı",
    "aboneliğimi iptal etmek istiyorum artık",
    "faturam ne zaman gelir acaba",
    "böyle giderse başka firmaya geçerim haberiniz olsun",
    "modem her akşam kapanıyor rezalet bir hizmet",
    "tamam teşekkür ederim iyi günler",
]


def olc(m: FlagModeli, cumleler: list[list[str]], tekrar: int, isinma: int = 5) -> dict:
    for c in cumleler[:isinma]:
        m.etiketle([c])
    sureler = []
    for i in range(tekrar):
        c = cumleler[i % len(cumleler)]
        t = time.perf_counter()
        m.etiketle([c])
        sureler.append((time.perf_counter() - t) * 1000)
    sureler.sort()
    toplu = (cumleler * (64 // len(cumleler) + 1))[:64]
    t = time.perf_counter()
    for i in range(0, len(toplu), 32):
        m.etiketle(toplu[i: i + 32])
    verim = len(toplu) / (time.perf_counter() - t)
    return {
        "tek_p50_ms": round(statistics.median(sureler), 2),
        "tek_p95_ms": round(sureler[int(len(sureler) * 0.95) - 1], 2),
        "toplu_cumle_sn": round(verim, 1),
    }


def f1_olc(m: FlagModeli, satirlar: list[dict]) -> float:
    from seqeval.metrics import f1_score
    from seqeval.scheme import BILOU

    tahmin = []
    for i in range(0, len(satirlar), 32):
        tahmin += m.etiketle([s["tokenler"] for s in satirlar[i: i + 32]])
    return round(f1_score([s["etiketler"] for s in satirlar], tahmin, mode="strict", scheme=BILOU, zero_division=0), 4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--veri", help="BILOU jsonl; egit.py'nin test kümesindeki diyaloglarla F1 ölçülür")
    ap.add_argument("--tekrar", type=int, default=200)
    ap.add_argument("--is-parcacigi", type=int, default=0, help="CPU iş parçacığı (0 = otomatik)")
    a = ap.parse_args()
    klasor = Path(a.klasor)

    test: list[dict] = []
    if a.veri:
        bolum_yolu = klasor / "bolum.json"
        bolum = json.loads(bolum_yolu.read_text(encoding="utf-8")) if bolum_yolu.exists() else {}
        test = [s for s in oku(a.veri) if bolum.get(diyalog_id(s["id"])) == "test"] or oku(a.veri)
    cumleler = [s["tokenler"] for s in test[:200]] or [c.split() for c in YEDEK_CUMLELER]

    arka_uclar = [("pytorch", None), ("onnx-fp32", "model.onnx"), ("onnx-int8", "model-int8.onnx")]
    sonuc = {}
    for ad, onnx in arka_uclar:
        if onnx and not (klasor / onnx).exists():
            print(f"{ad}: {onnx} yok, atlandı (önce onnx_cevir.py çalıştır)")
            continue
        if ad == "pytorch" and a.is_parcacigi:
            import torch
            torch.set_num_threads(a.is_parcacigi)
        m = FlagModeli(str(klasor), onnx=onnx, cpu_is_parcacigi=a.is_parcacigi)
        r = olc(m, cumleler, a.tekrar)
        if test:
            r["f1"] = f1_olc(m, test)
        sonuc[ad] = r

    print(f"\n{'arka uç':12s} {'tek p50':>9s} {'tek p95':>9s} {'toplu':>12s} {'F1':>7s}")
    for ad, r in sonuc.items():
        f1 = f"{r['f1']:.3f}" if "f1" in r else "-"
        print(f"{ad:12s} {r['tek_p50_ms']:>7.1f}ms {r['tek_p95_ms']:>7.1f}ms {r['toplu_cumle_sn']:>8.0f} c/sn {f1:>7s}")
    (klasor / "hiz.json").write_text(json.dumps(sonuc, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
