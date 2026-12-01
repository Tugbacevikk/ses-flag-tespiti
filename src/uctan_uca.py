"""Uçtan uca ölçüm: seslendirilmiş çağrıları (ses_uret.py) backend'e yükler, sistemin bulduğunu doğru cevapla karşılaştırır.

    python src/uctan_uca.py data/ses --api http://localhost:8001

Ölçülenler:
  WER (kelime hata oranı): mihu'nun metni doğru metne göre — müşteri ve temsilci ayrı
  Flag: tür başına kesinlik / duyarlılık. Eşleşme: aynı tür ve sistemin flag zamanı doğru flag'in geçtiği
        konuşma sırasının zaman aralığında (±0,5 sn). (Doğru cevapta kelime zamanı yok, sıra zamanı var.)
Bu sayılar modelin tek başına skorundan (egit.py) düşük olabilir: STT hataları da hesaba girer. Asıl ölçü budur.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")


def normal(metin: str) -> list[str]:
    m = metin.replace("I", "ı").replace("İ", "i").lower()
    return [k for k in re.findall(r"\w+(?:['’]\w+)*", m)]


def wer(dogru: list[str], tahmin: list[str]) -> tuple[int, int]:
    """(düzenleme sayısı, doğru kelime sayısı) — Levenshtein, kelime düzeyinde."""
    onceki = list(range(len(tahmin) + 1))
    for i, d in enumerate(dogru, 1):
        simdi = [i] + [0] * len(tahmin)
        for j, t in enumerate(tahmin, 1):
            simdi[j] = min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (d != t))
        onceki = simdi
    return onceki[-1], len(dogru)


def flag_eslestir(dogru: dict, sistem: list[dict], pay: float = 0.5) -> dict:
    """dogru: ses_uret.py json'u; sistem: /api/calls/{id}/flags. Tür başına (doğru, sistem, eşleşen) sayıları."""
    hedefler = [(f["tur"], s["bas"] - pay, s["bit"] + pay) for s in dogru["siralar"]
                if s["konusmaci"] == "MUSTERI" for f in s["flagler"] if f.get("tur") in TURLER]  # BILGI vb. yok sayılır
    sayac = {t: {"dogru": 0, "sistem": 0, "eslesen_sistem": 0, "bulunan_dogru": 0} for t in TURLER}
    for tur, b, e in hedefler:
        sayac[tur]["dogru"] += 1
        sayac[tur]["bulunan_dogru"] += any(f["tur"] == tur and f["bas"] <= e and f["bit"] >= b for f in sistem)
    for f in sistem:
        if f["tur"] not in sayac:
            continue
        sayac[f["tur"]]["sistem"] += 1
        sayac[f["tur"]]["eslesen_sistem"] += any(t == f["tur"] and f["bas"] <= e and f["bit"] >= b for t, b, e in hedefler)
    return sayac


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("klasor", help="ses_uret.py çıktısı (.wav + .json)")
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--sonuc", help="ayrıntılı sonuç json'u (varsayılan: <klasör>/uctan_uca_sonuc.json)")
    a = ap.parse_args()

    import os
    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=a.api, timeout=120, headers=basliklar)
    try:
        saglik = c.get("/api/saglik").json()
    except Exception as e:  # noqa: BLE001
        sys.exit(f"backend'e ulaşılamadı ({a.api}): {e}")
    print(f"STT: {saglik.get('stt_motoru')} · model: {saglik.get('model_surumu')}")

    toplam = {t: defaultdict(int) for t in TURLER}
    hata = {"MUSTERI": [0, 0], "TEMSILCI": [0, 0]}
    ayrinti = []
    for wav in sorted(Path(a.klasor).glob("*.wav")):
        dogru_yol = wav.with_suffix(".json")
        if not dogru_yol.exists():
            continue
        dogru = json.loads(dogru_yol.read_text(encoding="utf-8"))
        r = c.post("/api/calls", files={"dosya": (wav.name, wav.read_bytes(), "audio/wav")}).json()
        cagri, is_id = r["cagri_id"], r["is_id"]
        if r.get("tekrar"):  # aynı ses daha önce yüklenmiş: güncel modelle yeniden flag'le
            c.post(f"/api/calls/{cagri}/flagle")
        for _ in range(600):
            d = c.get(f"/api/jobs/{is_id}").json() if is_id else {"durum": "bitti"}
            if d["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.5)
        if d["durum"] != "bitti":
            print(f"{wav.name}: HATA {d.get('hata')}")
            continue
        tr = c.get(f"/api/calls/{cagri}/transcript").json()
        flagler = c.get(f"/api/calls/{cagri}/flags").json()

        satir = {"dosya": wav.name, "cagri_id": cagri}
        for rol in ("MUSTERI", "TEMSILCI"):
            d_kel = [k for s in dogru["siralar"] if s["konusmaci"] == rol for k in normal(s["metin"])]
            s_kel = [k["metin"] for s in tr["siralar"] if s["konusmaci"] == rol for k in s["kelimeler"]]
            if rol == "MUSTERI" and not any(s["konusmaci"] in ("MUSTERI", "TEMSILCI") for s in tr["siralar"]):
                s_kel = [k["metin"] for s in tr["siralar"] for k in s["kelimeler"]]  # mono kayıt
                d_kel = [k for s in dogru["siralar"] for k in normal(s["metin"])]
            h, n = wer(d_kel, [normal(k)[0] if normal(k) else k for k in s_kel])
            hata[rol][0] += h
            hata[rol][1] += n
            satir[f"wer_{rol.lower()}"] = round(h / n, 3) if n else None
        es = flag_eslestir(dogru, flagler)
        for t in TURLER:
            for k, v in es[t].items():
                toplam[t][k] += v
        satir["flag"] = {t: es[t] for t in TURLER}
        satir["sistem_flagleri"] = [(f["tur"], f["metin"]) for f in flagler]
        satir["dogru_flagler"] = [(f["tur"], f["metin"]) for s in dogru["siralar"] for f in s["flagler"]]
        ayrinti.append(satir)
        print(f"{wav.name}: WER müşteri {satir['wer_musteri']}, temsilci {satir['wer_temsilci']} · "
              f"doğru {len(satir['dogru_flagler'])} flag, sistem {len(flagler)}")

    print(f"\n{len(ayrinti)} çağrı")
    for rol, (h, n) in hata.items():
        if n:
            print(f"WER {rol.lower():9s} %{100 * h / n:.1f}  ({n} kelime)")
    print(f"\n{'tür':9s} {'doğru':>6s} {'sistem':>7s} {'kesinlik':>9s} {'duyarlılık':>11s}")
    for t in TURLER:
        x = toplam[t]
        p = x["eslesen_sistem"] / x["sistem"] if x["sistem"] else 0
        r = x["bulunan_dogru"] / x["dogru"] if x["dogru"] else 0
        print(f"{t:9s} {x['dogru']:6d} {x['sistem']:7d} {p:9.2f} {r:11.2f}")
    yol = Path(a.sonuc or Path(a.klasor) / "uctan_uca_sonuc.json")
    yol.write_text(json.dumps(ayrinti, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nAyrıntı (çağrı başına doğru/sistem flag'leri): {yol}")


if __name__ == "__main__":
    main()
