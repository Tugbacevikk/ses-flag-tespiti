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

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")  # --tur ile özel türler eklenir (ör. FATURA_ITIRAZ)



def flagle_bekle(c, cagri: str, sn: float = 600) -> None:
    """Yeniden flag'le; sunucu görevi uzun sürdüğü için 202 + görev kimliği dönerse bitmesini bekle (K-033)."""
    r = c.post(f"/api/calls/{cagri}/flagle")
    if r.status_code != 202:
        return
    gid, son = r.json()["gorev_id"], time.time() + sn
    while time.time() < son and c.get(f"/api/gorevler/{gid}").json()["durum"] not in ("bitti", "hata"):
        time.sleep(0.5)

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


def _hizala(a: list[str], b: list[str]) -> list[int | None]:
    """Kelime düzeyi Levenshtein hizalaması: a'nın her kelimesi için b'deki karşılığı (eşleşme ya da değiştirme)
    ya da None (silinmiş). Ses saniyesine değil metne dayanır: zaman kayması ölçümü bozmaz."""
    n, m = len(a), len(b)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    es: list[int | None] = [None] * n
    i, j = n, m
    while i > 0 and j > 0:
        if d[i][j] == d[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            es[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return es


def _dogru_kelimeler(dogru: dict) -> tuple[list[str], list[str]]:
    """Doğru cevaptaki tüm konuşma (sırayla) → (normal kelimeler, kelime başına etiket). Yalnız müşteri etiketli."""
    from bilou import bilou_cevir

    kel, et = [], []
    for s in dogru["siralar"]:
        flagler = [f for f in s.get("flagler", []) if f.get("tur") in TURLER] if s["konusmaci"] == "MUSTERI" else []
        tok, etk, _ = bilou_cevir(s["metin"], flagler)
        for t, e in zip(tok, etk):
            for k in normal(t):
                kel.append(k)
                et.append(e)
    return kel, et


def _obekler(etiketler: list[str]) -> list[tuple[str, int, int]]:
    from bilou import bilou_to_spans

    return [(sp["tur"], sp["bas"], sp["bit"]) for sp in bilou_to_spans([""] * len(etiketler), etiketler)
            if sp["tur"] in TURLER]


def hizali_eslestir(dogru: dict, transkript: dict) -> dict:
    """Doğru metin ile sistemin metnini kelime kelime hizalar; flag'leri hizalanmış kelimeler üzerinden eşler.
    Doğru flag BULUNDU: öbeğindeki bir kelimenin karşılığı sistemde aynı türden etiketli. Sistem flag'i DOĞRU:
    kelimelerinden biri doğru cevapta aynı türden etiketli bir kelimeye hizalanıyor. Ayrıca çağrı düzeyi."""
    d_kel, d_et = _dogru_kelimeler(dogru)
    s_kel, s_et = [], []
    for s in transkript["siralar"]:
        for k in s["kelimeler"]:
            for w in normal(k["metin"]) or [k["metin"]]:
                s_kel.append(w)
                s_et.append(k.get("etiket", "O"))
    es = _hizala(d_kel, s_kel)
    ters: dict[int, int] = {j: i for i, j in enumerate(es) if j is not None}
    tur = lambda e: e.split("-", 1)[1] if "-" in e else None  # noqa: E731
    sayac = {t: {"dogru": 0, "sistem": 0, "eslesen_sistem": 0, "bulunan_dogru": 0} for t in TURLER}
    d_ob, s_ob = _obekler(d_et), _obekler(s_et)
    for t, b, e in d_ob:
        sayac[t]["dogru"] += 1
        sayac[t]["bulunan_dogru"] += any(es[i] is not None and tur(s_et[es[i]]) == t for i in range(b, e + 1))
    for t, b, e in s_ob:
        sayac[t]["sistem"] += 1
        sayac[t]["eslesen_sistem"] += any(j in ters and tur(d_et[ters[j]]) == t for j in range(b, e + 1))
    sayac["_cagri"] = {"dogru": sorted({t for t, _, _ in d_ob}), "sistem": sorted({t for t, _, _ in s_ob})}
    return sayac


def main() -> None:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("klasor", help="ses_uret.py çıktısı (.wav + .json)")
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--zamanla", action="store_true",
                    help="eski yöntem: flag'leri sıra saniyesiyle eşle (varsayılan: metin hizalaması, daha doğru)")
    ap.add_argument("--sonuc", help="ayrıntılı sonuç json'u (varsayılan: <klasör>/uctan_uca_sonuc.json)")
    ap.add_argument("--tur", action="append", default=[],
                    help="ölçüme eklenecek özel tür kodu (Kelime Listeleri'ndeki), ör. --tur FATURA_ITIRAZ")
    a = ap.parse_args()
    global TURLER
    TURLER = TURLER + tuple(t.upper() for t in a.tur if t.upper() not in TURLER)
    if a.tur and not a.zamanla:
        # metin hizalamasında bir kelimenin tek etiketi olur ve özel türler bilinmez (cekirdek/bilou ONCELIK):
        # "itiraz = FATURA_ITIRAZ + SIKAYET" gibi üst üste etiketler sıra zamanıyla eşlenir
        print("  özel tür ölçülüyor (--tur): eşleştirme sıra zamanıyla (--zamanla)")
        a.zamanla = True

    import os
    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=a.api, timeout=120, headers=basliklar)
    try:
        saglik = c.get("/api/saglik").json()
    except Exception as e:  # noqa: BLE001
        sys.exit(f"backend'e ulaşılamadı ({a.api}): {e}")
    print(f"STT: {saglik.get('stt_motoru')} · model: {saglik.get('model_surumu')}")

    toplam = {t: defaultdict(int) for t in TURLER}
    cagri_say = {t: defaultdict(int) for t in TURLER}
    hata = {"MUSTERI": [0, 0], "TEMSILCI": [0, 0]}
    ayrinti = []
    sesler = sorted(p for p in Path(a.klasor).iterdir()
                    if p.suffix.lower() in {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".opus", ".amr", ".webm"})
    for wav in sesler:
        dogru_yol = wav.with_suffix(".json")
        if not dogru_yol.exists():
            continue
        dogru = json.loads(dogru_yol.read_text(encoding="utf-8"))
        r = c.post("/api/calls", files={"dosya": (wav.name, wav.read_bytes(), "application/octet-stream")}).json()
        cagri, is_id = r["cagri_id"], r["is_id"]
        if r.get("tekrar"):  # aynı ses daha önce yüklenmiş: güncel modelle yeniden flag'le
            flagle_bekle(c, cagri)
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
        es = flag_eslestir(dogru, flagler) if a.zamanla else hizali_eslestir(dogru, tr)
        cagri_ozet = es.pop("_cagri", None)
        if cagri_ozet:
            for t in TURLER:
                var_d, var_s = t in cagri_ozet["dogru"], t in cagri_ozet["sistem"]
                cagri_say[t]["tp" if var_d and var_s else "fn" if var_d else "fp" if var_s else "tn"] += 1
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
    if any(sum(v.values()) for v in cagri_say.values()):
        print(f"\nÇağrı düzeyi (bu çağrıda bu tür var mı?)\n{'tür':9s} {'doğru+':>7s} {'kaçan':>6s} {'fazla':>6s} {'doğru-':>7s}")
        for t in TURLER:
            x = cagri_say[t]
            print(f"{t:9s} {x['tp']:7d} {x['fn']:6d} {x['fp']:6d} {x['tn']:7d}")
    yol = Path(a.sonuc or Path(a.klasor) / "uctan_uca_sonuc.json")
    yol.write_text(json.dumps(ayrinti, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nAyrıntı (çağrı başına doğru/sistem flag'leri): {yol}")


if __name__ == "__main__":
    main()
