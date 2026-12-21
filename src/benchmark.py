"""Benchmark: bizim flag modeli ile GLiNER2.5-Decide-TR'yi AYNI girdilerde karşılaştırır; ayrıca cümleler parça parça
geldiğinde (ses tanıma konuşmayı böldüğünde) ikisinin ne kadar etiket koruduğunu ölçer.

    pip install gliner2
    python src/benchmark.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g \\
        --gliner sevket09/GLiNER2.5-Decide-TR --veri-ek data/bilou/test2_altin.jsonl \\
        --ses data/sentetik-cagrilar --api http://localhost:8001 --rapor data/benchmark.md

Bölümler (test3 KULLANILMAZ; gerçek çağrı yok, rapor yalnız sayı):
  1. Metin: (a) modelin doğrulama cümleleri, (b) --veri-ek dosyalarının tamamı (ör. altın test2), (c) olumsuzluk
     setleri 1–4 (src/olumsuzluk_olc.py, yapay). Ölçü cümle düzeyinde: "bu cümlede hangi türler var?" — GLiNER cümle
     sınıflandırır, bizim model kelime düzeyinde bulur ve cümleye indirilir (en az bir flag = var). Bizim modelde ayrıca
     flag düzeyinde esnek F1 (karsilastir.py ile aynı).
  2. Parçalanmış metin: doğrulama cümleleri ses tanımanın böleceği gibi bölünür — 2 parça, 3 parça (sabit tohumla
     rastgele kesim) ve 4 kelimelik pencereler. Her parça AYRI etiketlenir; cümlenin türleri parçaların birleşimidir.
     "korunan" = bütün cümlede bulunan türün parçalı hâlde de bulunma oranı. Bizim modelde parça bağlamı: bir önceki
     parça (çalışan sistemdeki gibi: bir önceki konuşma sırası).
  3. Sentetik ses (--ses + --api): ornek-veri-v1/sentetik-cagrilar (TTS + telefon hattı) çalışan sisteme yüklenir.
     Ses tanımanın ürettiği her MÜŞTERİ konuşma parçası için: doğru türler (doğru metin kelime kelime hizalanır,
     parçaya düşen doğru kelimelerin etiketleri), bizim sistemin etiketleri (çalışan sistem: model + olumsuzluk
     filtresi + listeler) ve GLiNER'in o parçanın metnine kararı. Parça uzunluğuna göre (kelime) kırılım.

GLiNER eşiği tür başına doğrulama cümlelerinde seçilir (bizim modelin eşikleri de doğrulamada seçilmişti) ve tüm
bölümlerde aynen kullanılır. Bizim model çalışan sistemdeki gibi: ONNX int8 + tür eşikleri + olumsuzluk filtresi
(--filtresiz ile kapatılır).
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
ESIKLER = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
UZUNLUK = [(1, 3), (4, 7), (8, 12), (13, 10_000)]
PARCALAMA = ("2 parça", "3 parça", "4 kelime")


# ---------------------------------------------------------------- saf yardımcılar (testli)

def turler(etiketler: list[str]) -> set[str]:
    return {e.split("-", 1)[1] for e in etiketler if e != "O" and "-" in e}


def skor(gercek: list[set[str]], tahmin: list[set[str]]) -> dict:
    """Tür başına cümle düzeyi P / R / F1, yanlış alarm; ayrıca tam doğru cümle oranı."""
    s = {}
    for t in TURLER:
        dp = sum(t in g and t in h for g, h in zip(gercek, tahmin))
        yp = sum(t not in g and t in h for g, h in zip(gercek, tahmin))
        yn = sum(t in g and t not in h for g, h in zip(gercek, tahmin))
        p = dp / (dp + yp) if dp + yp else None
        r = dp / (dp + yn) if dp + yn else None
        f1 = 2 * p * r / (p + r) if p is not None and r is not None and p + r else (0.0 if dp + yn else None)
        s[t] = {"p": p, "r": r, "f1": f1, "ornek": dp + yn, "yanlis": yp}
    s["tam"] = sum(g == h for g, h in zip(gercek, tahmin)) / max(len(gercek), 1)
    s["yanlis"] = sum(s[t]["yanlis"] for t in TURLER)
    s["kacan"] = sum(len(g - h) for g, h in zip(gercek, tahmin))
    return s


def parcala(n: int, bicim: str, rng: random.Random) -> list[tuple[int, int]]:
    """n kelimelik cümlenin parçaları [(baş, son)] (son dahil değil). "2 parça" / "3 parça": rastgele kesim;
    "4 kelime": ardışık 4'lük pencereler. Parça sayısı kelime sayısını geçemez."""
    if bicim == "4 kelime":
        return [(i, min(i + 4, n)) for i in range(0, n, 4)]
    k = min(int(bicim[0]), n)
    kesim = sorted(rng.sample(range(1, n), k - 1)) if k > 1 else []
    sinir = [0] + kesim + [n]
    return list(zip(sinir, sinir[1:]))


def korunan(butun: list[set[str]], parcali: list[set[str]], gercek: list[set[str]]) -> dict[str, float | None]:
    """Bütün cümlede DOĞRU bulunan türün, parçalı hâlde de bulunma oranı (tür başına)."""
    out = {}
    for t in TURLER:
        bulunan = [i for i, (b, g) in enumerate(zip(butun, gercek)) if t in b and t in g]
        out[t] = sum(t in parcali[i] for i in bulunan) / len(bulunan) if bulunan else None
    return out


def uzunluk_kovasi(n: int) -> str:
    for a, b in UZUNLUK:
        if a <= n <= b:
            return f"{a}+" if b >= 10_000 else f"{a}–{b}"
    return "?"


def parca_dogrulari(dogru: dict, transkript: dict) -> list[dict]:
    """Sistemin her MÜŞTERİ konuşma parçası (mono kayıtta hepsi) için: kelime sayısı, metin, doğru türler (doğru
    metinle kelime hizalaması; parçaya hizalanan doğru kelimelerin etiketleri) ve sistemin türleri."""
    from uctan_uca import _dogru_kelimeler, _hizala, normal

    d_kel, d_et = _dogru_kelimeler(dogru)
    s_kel, sahip = [], []
    for n, s in enumerate(transkript["siralar"]):
        for k in s["kelimeler"]:
            for w in normal(k["metin"]) or [k["metin"]]:
                s_kel.append(w)
                sahip.append(n)
    ters = {j: i for i, j in enumerate(_hizala(d_kel, s_kel)) if j is not None}
    rolsuz = not any(s["konusmaci"] in ("MUSTERI", "TEMSILCI") for s in transkript["siralar"])
    out = []
    for n, s in enumerate(transkript["siralar"]):
        if not s["kelimeler"] or not (rolsuz or s["konusmaci"] == "MUSTERI"):
            continue
        j_ler = [j for j, x in enumerate(sahip) if x == n]
        dogru_t = {d_et[ters[j]].split("-", 1)[1] for j in j_ler if j in ters and d_et[ters[j]] != "O"} & set(TURLER)
        sistem_t = {k["etiket"].split("-", 1)[1] for k in s["kelimeler"] if k.get("etiket", "O") != "O"} & set(TURLER)
        out.append({"uzunluk": len(s["kelimeler"]), "metin": " ".join(k["metin"] for k in s["kelimeler"]),
                    "dogru": dogru_t, "bizim": sistem_t})
    return out


# ---------------------------------------------------------------- modeller

class Bizim:
    def __init__(self, model: str, filtre: bool):
        from flagapi.flag import ModelFlagMotoru  # çalışan sistemle aynı yol: uzun sıralar pencerelere bölünür
        from olumsuzluk import filtrele

        self.m, self.filtre, self._f = ModelFlagMotoru(model, "model-int8.onnx"), filtre, filtrele
        self.sure, self.adet = 0.0, 0

    def etiketle(self, cumleler: list[list[str]], baglamlar: list[list[str]] | None = None) -> list[list[str]]:
        out = []
        t0 = time.perf_counter()
        for i in range(0, len(cumleler), 32):
            p = cumleler[i: i + 32]
            b = baglamlar[i: i + 32] if baglamlar else None
            out += self.m.etiketle(p, baglamlar=b)
        self.sure += time.perf_counter() - t0
        self.adet += len(cumleler)
        return [self._f(c, e)[0] for c, e in zip(cumleler, out)] if self.filtre else out


class Gliner:
    def __init__(self, kimlik: str, toplu: int):
        from gliner2 import AutoExtractor

        from gliner_dene import TANIMLAR

        self.m, self.toplu, self.tanim = AutoExtractor.from_pretrained(kimlik, map_location="cpu"), toplu, TANIMLAR
        self.esik = dict.fromkeys(TURLER, 0.5)
        self.sure, self.adet = 0.0, 0

    def olasilik(self, metinler: list[str]) -> list[dict[str, float]]:
        from gliner_dene import gliner_olasiliklari

        o, s = gliner_olasiliklari(self.m, metinler, self.tanim, self.toplu, "coklu")
        self.sure += s
        self.adet += len(metinler)
        return o

    def esik_sec(self, olas: list[dict], gercek: list[set[str]]) -> None:
        for t in TURLER:
            def f1(e, t=t):
                return skor(gercek, [{t} if o.get(t, 0) >= e else set() for o in olas])[t]["f1"] or 0.0
            self.esik[t] = max(ESIKLER, key=f1)

    def turler(self, olas: list[dict]) -> list[set[str]]:
        return [{t for t in TURLER if o.get(t, 0) >= self.esik[t]} for o in olas]


# ---------------------------------------------------------------- bölümler

def tablo(baslik: str, skorlar: dict[str, dict], aciklama: str = "") -> list[str]:
    f = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    adlar = list(skorlar)
    m = [f"### {baslik}", ""] + ([aciklama, ""] if aciklama else [])
    m += ["| | " + " | ".join(adlar) + " |", "|---" * (len(adlar) + 1) + "|"]
    ilk = skorlar[adlar[0]]
    for t in TURLER:
        if ilk[t]["ornek"] or any(s[t]["yanlis"] for s in skorlar.values()):
            m.append(f"| F1 {t} (örnek {ilk[t]['ornek']}) | " + " | ".join(f(s[t]["f1"]) for s in skorlar.values()) + " |")
    m.append("| tam doğru cümle | " + " | ".join(f"%{100 * s['tam']:.0f}" for s in skorlar.values()) + " |")
    m.append("| yanlış alarm | " + " | ".join(str(s["yanlis"]) for s in skorlar.values()) + " |")
    m.append("| kaçırılan | " + " | ".join(str(s["kacan"]) for s in skorlar.values()) + " |")
    return m + [""]


def metin_bolumu(bizim: Bizim, gl: Gliner, satirlar: list[dict], ad: str, esik_sec: bool = False) -> list[str]:
    from karsilastir import skorla

    gercek = [turler(s["etiketler"]) for s in satirlar]
    et = bizim.etiketle([s["tokenler"] for s in satirlar], [s.get("baglam", []) for s in satirlar])
    olas = gl.olasilik([" ".join(s["tokenler"]) for s in satirlar])
    if esik_sec:
        gl.esik_sec(olas, gercek)
    sk = {"bizim": skor(gercek, [turler(e) for e in et]), "GLiNER": skor(gercek, gl.turler(olas))}
    esnek = skorla(satirlar, et)
    ek = "Bizim model flag düzeyinde esnek F1: " + " · ".join(
        f"{t} {esnek['f1'][t]:.2f}" for t in TURLER if esnek["f1"].get(t) is not None)
    return tablo(f"{ad} ({len(satirlar)} cümle)", sk, ek)


def parca_bolumu(bizim: Bizim, gl: Gliner, satirlar: list[dict], tohum: int) -> list[str]:
    satirlar = [s for s in satirlar if len(s["tokenler"]) >= 4]
    gercek = [turler(s["etiketler"]) for s in satirlar]
    b_butun = [turler(e) for e in bizim.etiketle([s["tokenler"] for s in satirlar],
                                                   [s.get("baglam", []) for s in satirlar])]
    g_butun = gl.turler(gl.olasilik([" ".join(s["tokenler"]) for s in satirlar]))
    sk = {"bizim · bütün": skor(gercek, b_butun), "GLiNER · bütün": skor(gercek, g_butun)}
    koru = {}
    for bicim in PARCALAMA:
        rng = random.Random(tohum)
        parcalar, sahip, baglam = [], [], []
        for n, s in enumerate(satirlar):
            onceki = s.get("baglam", [])
            for b, e in parcala(len(s["tokenler"]), bicim, rng):
                parcalar.append(s["tokenler"][b:e])
                sahip.append(n)
                baglam.append(onceki)
                onceki = s["tokenler"][b:e]
        b_et = bizim.etiketle(parcalar, baglam)
        g_t = gl.turler(gl.olasilik([" ".join(p) for p in parcalar]))
        b_cumle, g_cumle = [set() for _ in satirlar], [set() for _ in satirlar]
        for n, e, g in zip(sahip, b_et, g_t):
            b_cumle[n] |= turler(e)
            g_cumle[n] |= g
        sk[f"bizim · {bicim}"] = skor(gercek, b_cumle)
        sk[f"GLiNER · {bicim}"] = skor(gercek, g_cumle)
        koru[bicim] = (korunan(b_butun, b_cumle, gercek), korunan(g_butun, g_cumle, gercek))
    m = tablo(f"Parçalanmış metin ({len(satirlar)} doğrulama cümlesi, 4+ kelime)", sk,
              "Her parça ayrı etiketlenir; cümlenin türleri parçaların birleşimidir.")
    f = lambda x: "—" if x is None else f"%{100 * x:.0f}"  # noqa: E731
    m += ["Bütün cümlede doğru bulunan türün parçalı hâlde de bulunma oranı (korunan):", "",
          "| Parçalama | " + " | ".join(f"bizim {t}" for t in TURLER) + " | " + " | ".join(f"GLiNER {t}" for t in TURLER)
          + " |", "|---" * (2 * len(TURLER) + 1) + "|"]
    for bicim, (b, g) in koru.items():
        m.append(f"| {bicim} | " + " | ".join(f(b[t]) for t in TURLER) + " | " + " | ".join(f(g[t]) for t in TURLER)
                 + " |")
    return m + [""]


def dayanikli(c, yontem: str, yol: str, deneme: int = 6, **kw):
    """Bağlantı koparsa (uzun ölçümde keep-alive soketi düşebilir) birkaç kez yeniden dener."""
    import httpx

    for i in range(deneme):
        try:
            r = c.request(yontem, yol, **kw)
            r.raise_for_status()
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500 or i == deneme - 1:
                raise
            time.sleep(2 * (i + 1))


def ses_bolumu(gl: Gliner, klasor: Path, api: str) -> list[str]:
    import json
    import os

    import httpx

    from uctan_uca import flagle_bekle

    basliklar = {"Authorization": f"Bearer {os.environ['API_ANAHTARI']}"} if os.getenv("API_ANAHTARI") else {}
    c = httpx.Client(base_url=api, timeout=120, headers=basliklar)
    saglik = dayanikli(c, "GET", "/api/saglik").json()
    parcalar = []
    sesler = sorted(p for p in klasor.iterdir() if p.suffix.lower() in {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
                    and p.with_suffix(".json").exists())
    for i, wav in enumerate(sesler, 1):
        r = dayanikli(c, "POST", "/api/calls",
                      files={"dosya": (wav.name, wav.read_bytes(), "application/octet-stream")}).json()
        if r.get("tekrar"):
            flagle_bekle(c, r["cagri_id"])
        for _ in range(1200):
            d = dayanikli(c, "GET", f"/api/jobs/{r['is_id']}").json() if r.get("is_id") else {"durum": "bitti"}
            if d["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.5)
        if d["durum"] != "bitti":
            continue
        tr = dayanikli(c, "GET", f"/api/calls/{r['cagri_id']}/transcript").json()
        parcalar += parca_dogrulari(json.loads(wav.with_suffix(".json").read_text(encoding="utf-8")), tr)
        print(f"\r  ses {i}/{len(sesler)}", end="", flush=True)
    print()
    if not parcalar:
        return [f"### Sentetik ses — {klasor.name}", "", "İşlenen çağrı yok.", ""]
    g_t = gl.turler(gl.olasilik([p["metin"] for p in parcalar]))
    for p, g in zip(parcalar, g_t):
        p["gliner"] = g
    gercek = [p["dogru"] for p in parcalar]
    sk = {"bizim sistem": skor(gercek, [p["bizim"] for p in parcalar]), "GLiNER": skor(gercek, g_t)}
    m = tablo(f"Sentetik ses — {klasor.name}: ses tanımanın ürettiği müşteri parçaları ({len(sesler)} çağrı, "
              f"{len(parcalar)} parça)",
              sk, f"Sistem: {saglik.get('stt_motoru')} · {saglik.get('model_surumu')}. Doğru türler doğru metnin "
                  "parçaya hizalanan kelimelerinden.")
    f = lambda x: "—" if x is None else f"%{100 * x:.0f}"  # noqa: E731
    m += ["Parça uzunluğuna göre (kelime): flag'li parçada doğru türün bulunma oranı ve flag'siz parçada yanlış alarm:",
          "", "| Uzunluk | Parça | Flag'li parça | Bizim: bulunan | GLiNER: bulunan | Bizim: yanlış alarm | "
          "GLiNER: yanlış alarm |", "|---|---|---|---|---|---|---|"]
    for a, b in UZUNLUK:
        k = [p for p in parcalar if a <= p["uzunluk"] <= b]
        if not k:
            continue
        flagli = [p for p in k if p["dogru"]]
        bul = lambda ad: (sum(len(p["dogru"] & p[ad]) for p in flagli)  # noqa: E731
                          / max(sum(len(p["dogru"]) for p in flagli), 1)) if flagli else None
        yanlis = lambda ad: sum(len(p[ad] - p["dogru"]) for p in k)  # noqa: E731
        m.append(f"| {uzunluk_kovasi(a)} | {len(k)} | {len(flagli)} | {f(bul('bizim'))} | {f(bul('gliner'))} | "
                 f"{yanlis('bizim')} | {yanlis('gliner')} |")
    return m + [""]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="bizim flag modeli: klasör ya da klasör1+klasör2")
    ap.add_argument("--gliner", required=True, help="GLiNER2.5-Decide-TR: Hugging Face kimliği ya da yerel klasör")
    ap.add_argument("--veri", nargs="+", help="doğrulama cümleleri için BILOU dosyaları (varsayılan: egitim_komutu.json)")
    ap.add_argument("--veri-ek", nargs="*", default=[], help="tamamı ölçülecek ek BILOU dosyaları (ör. altın test2)")
    ap.add_argument("--ses", nargs="+", help="sentetik çağrı klasör(ler)i (.wav + doğru .json; ornek-veri-v1/"
                                                "sentetik-cagrilar alt klasörleri, ör. ses_gurultu ses_mono); her biri ayrı tablo")
    ap.add_argument("--api", default="http://localhost:8001", help="--ses için çalışan backend")
    ap.add_argument("--en-cok", type=int, default=0, help="en çok kaç doğrulama cümlesi (0 = hepsi)")
    ap.add_argument("--toplu", type=int, default=8)
    ap.add_argument("--tohum", type=int, default=7)
    ap.add_argument("--filtresiz", action="store_true", help="bizim modelde olumsuzluk filtresini kapat")
    ap.add_argument("--bolum", default="1,2,3", help="çalışacak bölümler (ör. 3: yalnız sentetik ses; GLiNER eşiği "
                                                        "yine doğrulamada seçilir)")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz (her bölümden sonra güncellenir)")
    a = ap.parse_args()
    bolumler = {x.strip() for x in a.bolum.split(",")}

    def kaydet() -> None:
        if a.rapor:
            Path(a.rapor).write_text("\n".join(rapor) + "\n", encoding="utf-8")

    from firma_guncelle import test_satirlari
    from gliner_dene import dogrulama_cumleleri
    from olumsuzluk_olc import BEKLENEN, SETLER

    bizim, gl = Bizim(a.model, not a.filtresiz), Gliner(a.gliner, a.toplu)
    rapor = ["# Benchmark: bizim flag modeli ve GLiNER2.5-Decide-TR", "",
             f"Bizim: `{a.model}` (ONNX int8, tür eşikleri{'' if a.filtresiz else ', olumsuzluk filtresi'}) · "
             f"GLiNER: `{a.gliner}` (çoklu etiket sorusu, işlemci)", ""]

    print("1) metin: doğrulama cümleleri…", flush=True)
    dog = dogrulama_cumleleri(a.model, a.veri, a.en_cok)
    bolum1 = metin_bolumu(bizim, gl, dog, "Doğrulama cümleleri", esik_sec=True)  # GLiNER eşiği her durumda
    if "1" in bolumler:
        rapor += ["## 1. Metin", ""] + bolum1
    rapor += ["GLiNER eşikleri (doğrulamada seçildi): " + " · ".join(f"{t} {gl.esik[t]}" for t in TURLER), ""]
    kaydet()
    for y in (a.veri_ek if "1" in bolumler else []):
        print(f"1) metin: {y}…", flush=True)
        rapor += metin_bolumu(bizim, gl, test_satirlari([y]), Path(y).name)
    if "1" in bolumler:
        # olumsuzluk setleri: yapay cümleler, beklenen tür kümesi grubundan
        sat = []
        for set_ in SETLER.values():
            for (grup, tur), cumleler in set_.items():
                if grup not in BEKLENEN:
                    continue
                for c in cumleler:
                    tok = c.split()
                    sat.append({"tokenler": tok, "etiketler": ["O"] * len(tok), "_beklenen": {tur} if BEKLENEN[grup] else set(),
                                "_tur": tur})
        b_et = bizim.etiketle([s["tokenler"] for s in sat])
        g_t = gl.turler(gl.olasilik([" ".join(s["tokenler"]) for s in sat]))
        # yalnız hedef türe bakılır (olumsuzluk_olc.py ile aynı): cümlede başka tür olması sayılmaz
        gercek = [s["_beklenen"] for s in sat]
        sk = {"bizim": skor(gercek, [turler(e) & {s["_tur"]} for e, s in zip(b_et, sat)]),
              "GLiNER": skor(gercek, [g & {s["_tur"]} for g, s in zip(g_t, sat)])}
        rapor += tablo(f"Olumsuzluk setleri 1–3 ({len(sat)} yapay cümle; olumsuz, koşullu, olumsuz biçimli gerçek flag, "
                       "kontrol)", sk, "Yalnız cümlenin hedef türüne bakılır. Yanlış alarm burada büyük ölçüde olumsuz "
                       "cümleye konan flag'dir.")
    kaydet()

    if "2" in bolumler:
        print("2) parçalanmış metin…", flush=True)
        rapor += ["## 2. Parçalanmış metin", ""] + parca_bolumu(bizim, gl, dog, a.tohum)
        kaydet()

    if a.ses and "3" in bolumler:
        rapor += ["## 3. Sentetik ses", ""]
        for klasor in a.ses:
            print(f"3) sentetik ses: {klasor}…", flush=True)
            try:
                rapor += ses_bolumu(gl, Path(klasor), a.api)
            except Exception as e:  # noqa: BLE001 — bir klasörün hatası ötekileri ve raporu durdurmasın
                rapor += [f"### Sentetik ses — {Path(klasor).name}", "", f"HATA: {type(e).__name__}: {e}", ""]
            kaydet()

    hiz = lambda x: 1000 * x.sure / max(x.adet, 1)  # noqa: E731
    rapor += ["## Hız (işlemci)", "", f"Bizim: {hiz(bizim):.1f} ms/cümle · GLiNER: {hiz(gl):.1f} ms/cümle "
              f"(toplu {a.toplu}; {bizim.adet} / {gl.adet} cümle)", ""]
    kaydet()
    print("\n" + "\n".join(rapor))
    if a.rapor:
        print(f"rapor: {a.rapor}")


if __name__ == "__main__":
    main()
