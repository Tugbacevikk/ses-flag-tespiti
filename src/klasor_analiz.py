"""Bir klasördeki ses dosyalarını backend'e yükler; metni, flag'leri ve (varsa) altyazıyla farkı yazar.
Doğru cevabı (.json) olmayan gerçek kayıtlar için (ör. data/yodas): tarayıcıya tek tek sürüklemek yerine.

    python src/klasor_analiz.py data/yodas --adet 10
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from uctan_uca import flagle_bekle, normal, wer  # noqa: E402

UZANTI = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}



def main() -> None:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("klasor")
    ap.add_argument("--api", default="http://localhost:8001")
    ap.add_argument("--adet", type=int, default=10)
    ap.add_argument("--inceleme", help="ör. data/bilou/gercek_ses.jsonl: sistemin metni + model etiketleri Veri İnceleme "
                    "dosyası olarak yazılır; elle düzeltilince gerçek ses test kümesi olur (degerlendir.py --hepsi)")
    ap.add_argument("--atla", type=int, default=0, help="ilk N dosyayı atla (sonraki grubu analiz etmek için)")
    a = ap.parse_args()
    klasor = Path(a.klasor)
    altyazi = {}
    if (klasor / "bulunan.jsonl").exists():  # yodas_ara.py çıktısı
        for l in (klasor / "bulunan.jsonl").open(encoding="utf-8"):
            x = json.loads(l)
            altyazi[x["dosya"]] = x["baglam_metni"]
    import os
    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=a.api, timeout=300, headers=basliklar)
    s = c.get("/api/saglik").json()
    print(f"STT: {s.get('stt_motoru')} · model: {s.get('model_surumu')}\n")
    dosyalar = sorted(p for p in klasor.iterdir() if p.suffix.lower() in UZANTI)
    if altyazi:  # yodas: en yüksek puanlı adaylar önce; aynı videodan en çok 2 kesit
        sira = {ad: i for i, ad in enumerate(altyazi)}
        dosyalar.sort(key=lambda p: sira.get(p.name, 1 << 30))
        video: dict[str, int] = {}
        secilen = []
        for p in dosyalar:
            v = p.name[:11]
            if video.get(v, 0) < 2:
                secilen.append(p)
                video[v] = video.get(v, 0) + 1
        dosyalar = secilen
    dosyalar = dosyalar[a.atla: a.atla + a.adet]
    hata = n = 0
    sayac: dict[str, int] = {}
    sonuc, inceleme = [], []
    for f in dosyalar:
        r = c.post("/api/calls", files={"dosya": (f.name, f.read_bytes(), "application/octet-stream")}).json()
        cagri, is_id = r["cagri_id"], r["is_id"]
        if r.get("tekrar"):
            flagle_bekle(c, cagri)
        for _ in range(1200):
            d = c.get(f"/api/jobs/{is_id}").json() if is_id else {"durum": "bitti"}
            if d["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.5)
        if d["durum"] != "bitti":
            print(f"{f.name}: HATA {d.get('hata')}\n")
            continue
        tr = c.get(f"/api/calls/{cagri}/transcript").json()
        flagler = c.get(f"/api/calls/{cagri}/flags").json()
        metin = " ".join(k["metin"] for x in tr["siralar"] for k in x["kelimeler"])
        print(f"=== {f.name} ({tr['sure']:.0f} sn)")
        if f.name in altyazi:
            d_kel, s_kel = normal(altyazi[f.name]), normal(metin)
            h, m = wer(d_kel, s_kel)
            hata, n = hata + h, n + m
            print(f"  altyazı: {altyazi[f.name][:300]}")
            print(f"  (altyazıya göre fark %{100 * h / max(m, 1):.0f}; altyazı da hatalı olabilir)")
        print(f"  sistem : {metin[:300]}")
        for fl in flagler:
            sayac[fl["tur"]] = sayac.get(fl["tur"], 0) + 1
            print(f"  [{fl['tur']}] {fl['metin']}  ({fl['bas']:.1f}–{fl['bit']:.1f} sn)")
        if not flagler:
            print("  (flag yok)")
        print()
        for x in tr["siralar"]:
            if x["konusmaci"] == "TEMSILCI" or not x["kelimeler"]:
                continue
            inceleme.append({"id": f"{f.stem}_{x['no']:02d}", "konusmaci": "MUSTERI", "kaynak": "ses:" + f.name,
                             "tokenler": [k["metin"] for k in x["kelimeler"]],
                             "etiketler": [k.get("etiket", "O") for k in x["kelimeler"]]})
        sonuc.append({"dosya": f.name, "cagri_id": cagri, "metin": metin, "altyazi": altyazi.get(f.name),
                      "flagler": [(x["tur"], x["metin"]) for x in flagler]})
    (klasor / "analiz_sonuc.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(sonuc)} dosya · flag sayıları {sayac}" + (f" · altyazıya göre toplam fark %{100 * hata / n:.1f}" if n else ""))
    if a.inceleme:
        yol = Path(a.inceleme)
        eski = {}
        if yol.exists():
            eski = {json.loads(l)["id"]: l for l in yol.open(encoding="utf-8") if l.strip()}
        for x in inceleme:
            eski.setdefault(x["id"], json.dumps(x, ensure_ascii=False) + "\n")  # var olanı ezme
        yol.write_text("".join(eski.values()), encoding="utf-8")
        print(f"Veri İnceleme dosyası: {yol} ({len(eski)} satır; ön etiketler modelden, elle düzelt)")
    print(f"Ayrıntı: {klasor / 'analiz_sonuc.json'} · arayüzde de 'Çağrılar' listesinde görünür")


if __name__ == "__main__":
    sys.exit(main())
