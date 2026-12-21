"""Bağımsız metin testi: moganai/lavoir-dialogues-tr (CC BY 4.0; başkasının ürettiği Türkçe müşteri hizmetleri
diyalogları, 16 alan). Bizim flag modeli ile GLiNER'i bizim veri üretim zincirimizden BAĞIMSIZ metinde karşılaştırır.

    pip install datasets
    python src/lavoir_olc.py --incele                         # yalnız veri yapısı (alanlar, etiketler, örnek)
    python src/lavoir_olc.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g \\
        --gliner sevket09/GLiNER2.5-Decide-TR --en-cok 150 --rapor data/lavoir_rapor.md

Yalnız TEST içindir (eğitime girmez, repoya konmaz; NOTICE.md). Veri sentetik; rapor yalnız sayı içerir.

Etiketler bizim 4 türle bire bir aynı değildir: her diyalogda müşterinin derdi "hangi birime yönlendirilmeli"
(gold, ör. şikâyet_birimi, kart_hizmetleri) ve birkaç bilgi (sorun, ürün, para çıktı mı, tazminat isteniyor mu) var.
Bu yüzden iki tür sonuç verilir:
  1. Zayıf etiketli ölçüm: gold adında "şikayet" geçen diyalogda ŞİKAYET, "iade" geçende İADE, "iptal" geçende İPTAL
     beklenir → tür başına bulma oranı. Diğer diyaloglarda o türün konma oranı "yanlış alarm adayı"dır (müşteri yine
     de şikâyet ediyor olabilir: kesin yanlış değil).
  2. Alan × yönlendirme matrisi: her (alan, gold) grubunda iki modelin her türü koyma oranı — yorum için.
Ölçü diyalog düzeyindedir: müşterinin tüm sözlerinde en az bir kez o tür = var. Müşteri metni ses tanıma biçimine
çevrilir (küçük harf, noktalamasız; src/stt_bicimi.py), bizim sistemin gördüğü biçimle aynı.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

AD = "moganai/lavoir-dialogues-tr"
TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
ANAHTAR = {"SIKAYET": "sikayet", "IADE": "iade", "IPTAL": "iptal"}
MUSTERI_ROL = {"user", "customer", "musteri", "müşteri", "kullanici", "kullanıcı", "client", "human"}


# ---------------------------------------------------------------- saf yardımcılar (testli)

def sade(x: str) -> str:
    """Karşılaştırma için: küçük harf, Türkçe karakterler ve şapkalar düz ("şikâyet" → "sikayet")."""
    x = x.replace("İ", "i").replace("I", "ı").lower()
    x = x.translate(str.maketrans("ışğüöç", "isguoc"))
    return "".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c))


def diyalog_anahtari(satir: dict) -> str:
    """"train/banka_destek/00000/p0/a" → "banka_destek/00000/p0": aynı diyaloğun a/b/c biçimleri tek sayılır."""
    parca = str(satir.get("id", "")).split("/")
    return "/".join(parca[1:4]) if len(parca) >= 4 else str(satir.get("id"))


def musteri_sozleri(state) -> list[str]:
    """Diyalog durumundan müşterinin sözleri. Rol adı tanınmazsa ilk konuşanın rolü müşteri sayılır
    (veri kartı: ilk tur müşterinin açılış mesajı)."""
    if isinstance(state, str):
        try:
            state = json.loads(state)
        except ValueError:
            return [state]
    turlar = [t for t in (state or []) if isinstance(t, dict) and t.get("text")]
    if not turlar:
        return []
    roller = {sade(str(t.get("role", ""))) for t in turlar}
    musteri = {r for r in roller if r in {sade(x) for x in MUSTERI_ROL}} or {sade(str(turlar[0].get("role", "")))}
    return [t["text"] for t in turlar if sade(str(t.get("role", ""))) in musteri]


def beklenen(gold: str) -> set[str]:
    g = sade(gold or "")
    return {t for t, k in ANAHTAR.items() if k in g}


def stt_bicimi(metin: str) -> list[str]:
    from bilou import tokenize
    from stt_bicimi import satiri_cevir

    tok = [t for t, _, _ in tokenize(metin)]
    return satiri_cevir({"tokenler": tok, "etiketler": ["O"] * len(tok)})["tokenler"]


def diyaloglar(satirlar: list[dict], en_cok: int = 0) -> list[dict]:
    """Ham satırlar → tekil diyaloglar [{anahtar, alan, gold, profil, stil, sozler}]; alan başına en çok en_cok
    (0 = hepsi; sıra korunur, aynı komut hep aynı seçimi yapar)."""
    gorulen, out, sayac = set(), [], Counter()
    for s in satirlar:
        k = diyalog_anahtari(s)
        alan = s.get("workflow") or k.split("/")[0]
        if k in gorulen or (en_cok and sayac[alan] >= en_cok):
            continue
        sozler = musteri_sozleri(s.get("state"))
        if not sozler:
            continue
        gorulen.add(k)
        sayac[alan] += 1
        profil = s.get("profile") or {}
        if isinstance(profil, str):
            try:
                profil = json.loads(profil)
            except ValueError:
                profil = {}
        out.append({"anahtar": k, "alan": alan, "gold": str(s.get("gold") or ""), "profil": profil,
                    "stil": str(s.get("style") or ""), "sozler": sozler})
    return out


def zayif_olcum(dlar: list[dict], ad: str) -> dict:
    """Tür başına: beklenen diyalogda bulma oranı ve beklenmeyen diyalogda konma oranı (yanlış alarm adayı)."""
    out = {}
    for t in ANAHTAR:
        bek = [d for d in dlar if t in d["beklenen"]]
        diger = [d for d in dlar if t not in d["beklenen"]]
        out[t] = {"beklenen": len(bek), "bulunan": sum(t in d[ad] for d in bek),
                  "diger": len(diger), "konan": sum(t in d[ad] for d in diger)}
    return out


def yuzde(a: int, b: int) -> str:
    return f"%{100 * a / b:.0f}" if b else "—"


def rapor(dlar: list[dict], modeller: list[str], baslik: str) -> str:
    adlar = {"bizim": "bizim", "gliner": "GLiNER"}
    m = [f"# {baslik}", "", f"{len(dlar)} diyalog, {sum(len(d['sozler']) for d in dlar)} müşteri sözü, "
         f"{len({d['alan'] for d in dlar})} alan. Ölçü diyalog düzeyinde.", "",
         "## 1. Zayıf etiketli ölçüm", "",
         "Beklenen: yönlendirme etiketi (gold) adında şikâyet / iade / iptal geçen diyalog. "
         "\"Diğerlerinde konan\" yanlış alarm ADAYIDIR (müşteri yine de şikâyet ediyor olabilir).", "",
         "| Tür | Beklenen diyalog | " + " | ".join(f"{adlar[x]}: bulunan" for x in modeller) + " | Diğer diyalog | "
         + " | ".join(f"{adlar[x]}: diğerlerinde konan" for x in modeller) + " |",
         "|---" * (3 + 2 * len(modeller)) + "|"]
    z = {x: zayif_olcum(dlar, x) for x in modeller}
    for t in ANAHTAR:
        ilk = z[modeller[0]][t]
        m.append(f"| {t} | {ilk['beklenen']} | " + " | ".join(yuzde(z[x][t]["bulunan"], ilk["beklenen"]) for x in modeller)
                 + f" | {ilk['diger']} | " + " | ".join(yuzde(z[x][t]["konan"], ilk["diger"]) for x in modeller) + " |")
    m += ["", "## 2. Alan × yönlendirme: türün konduğu diyalog oranı", "",
          "| Alan | Yönlendirme (gold) | Diyalog | " + " | ".join(f"{adlar[x]} {t[:3]}" for x in modeller for t in TURLER)
          + " |", "|---" * (3 + len(modeller) * len(TURLER)) + "|"]
    grup = defaultdict(list)
    for d in dlar:
        grup[(d["alan"], d["gold"])].append(d)
    for (alan, gold), g in sorted(grup.items()):
        m.append(f"| {alan} | {gold} | {len(g)} | " + " | ".join(
            yuzde(sum(t in d[x] for d in g), len(g)) for x in modeller for t in TURLER) + " |")
    m += ["", "## 3. Bilgiye göre: tazminat / para çıktı", "",
          "| Bilgi | Diyalog | " + " | ".join(f"{adlar[x]} {t[:3]}" for x in modeller for t in TURLER) + " |",
          "|---" * (2 + len(modeller) * len(TURLER)) + "|"]
    for anahtar in ("tazminat", "para_çıktı"):
        for deger in ("evet", "hayır"):
            g = [d for d in dlar if sade(str(d["profil"].get(anahtar, ""))) == sade(deger)]
            if g:
                m.append(f"| {anahtar} = {deger} | {len(g)} | " + " | ".join(
                    yuzde(sum(t in d[x] for d in g), len(g)) for x in modeller for t in TURLER) + " |")
    return "\n".join(m) + "\n"


# ---------------------------------------------------------------- veri

def yukle() -> list[dict]:
    from datasets import get_dataset_config_names, load_dataset

    satirlar = []
    for cfg in get_dataset_config_names(AD):
        ds = load_dataset(AD, cfg)
        for bolum in ds:
            satirlar += [dict(x) for x in ds[bolum]]
    return satirlar


def incele(satirlar: list[dict]) -> None:
    print(f"satır: {len(satirlar)}")
    print("alanlar (sütunlar):", sorted({k for s in satirlar[:50] for k in s}))
    for alan in ("workflow", "split", "kind", "gold", "answer_kind"):
        print(f"{alan}: {dict(Counter(str(s.get(alan)) for s in satirlar).most_common(40))}")
    print("stil (ilk 15):", dict(Counter(str(s.get("style")) for s in satirlar).most_common(15)))
    roller = Counter(str(t.get("role")) for s in satirlar[:2000] for t in (s.get("state") or []) if isinstance(t, dict))
    print("state rolleri:", dict(roller))
    gold_alan = defaultdict(Counter)
    for s in satirlar:
        gold_alan[s.get("workflow")][str(s.get("gold"))] += 1
    for alan, c in sorted(gold_alan.items(), key=lambda x: str(x[0])):
        print(f"  {alan}: {dict(c)}")
    dl = diyaloglar(satirlar)
    print(f"tekil diyalog: {len(dl)} · müşteri sözü: {sum(len(d['sozler']) for d in dl)} · "
          f"beklenen tür: {dict(Counter(t for d in dl for t in beklenen(d['gold'])))}")
    for s in satirlar[:2]:
        print(json.dumps({k: (v if len(str(v)) < 400 else str(v)[:400] + "…") for k, v in s.items()},
                         ensure_ascii=False, default=str, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?", help="bizim flag modeli: klasör ya da klasör1+klasör2")
    ap.add_argument("--incele", action="store_true", help="yalnız veri yapısını yaz")
    ap.add_argument("--gliner", help="GLiNER2.5-Decide-TR (verilmezse yalnız bizim model)")
    ap.add_argument("--en-cok", type=int, default=150, help="alan başına en çok diyalog (0 = hepsi)")
    ap.add_argument("--toplu", type=int, default=8)
    ap.add_argument("--veri", nargs="+", help="GLiNER eşiği için doğrulama BILOU dosyaları (varsayılan: egitim_komutu)")
    ap.add_argument("--filtresiz", action="store_true", help="bizim modelde olumsuzluk filtresini kapat")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    ap.add_argument("--ornek-gold", help="yönlendirmesinde (gold) bu geçen diyalogların müşteri sözlerini ve bizim "
                                         "türleri yaz (ör. iade: iade_masası, para_iadesi)")
    ap.add_argument("--ornek-tur", help="bizim modelin bu türü koyduğu diyalogları yaz (ör. KUFUR: yanlış alarm "
                                        "adayları)")
    ap.add_argument("--ornek-adet", type=int, default=15)
    a = ap.parse_args()

    satirlar = yukle()
    if a.incele:
        incele(satirlar)
        return
    if not a.model:
        sys.exit("model gerekli (ya da --incele)")
    from benchmark import Bizim, Gliner, turler

    dlar = diyaloglar(satirlar, a.en_cok)
    for d in dlar:
        d["beklenen"] = beklenen(d["gold"])
        d["tok"] = [stt_bicimi(x) for x in d["sozler"]]
    duz = [(i, t) for i, d in enumerate(dlar) for t in d["tok"] if t]
    print(f"{len(dlar)} diyalog, {len(duz)} müşteri sözü", flush=True)

    bizim = Bizim(a.model, not a.filtresiz)
    for d in dlar:
        d["bizim"] = set()
    baglam: dict[int, list[str]] = {}
    cumle, bag = [], []
    for i, t in duz:  # bağlam: aynı diyalogda müşterinin bir önceki sözü
        cumle.append(t)
        bag.append(baglam.get(i, []))
        baglam[i] = t
    from bilou import bilou_to_spans

    for d in dlar:
        d["bizim_ifade"] = []
    for (i, t), e in zip(duz, bizim.etiketle(cumle, bag)):
        dlar[i]["bizim"] |= turler(e)
        dlar[i]["bizim_ifade"] += [(s["tur"], " ".join(t[s["bas"]: s["bit"] + 1])) for s in bilou_to_spans(t, e)]
    modeller = ["bizim"]
    if a.gliner:
        from gliner_dene import dogrulama_cumleleri

        gl = Gliner(a.gliner, a.toplu)
        dog = dogrulama_cumleleri(a.model, a.veri, 0)
        print("GLiNER eşikleri doğrulamada seçiliyor…", flush=True)
        gl.esik_sec(gl.olasilik([" ".join(s["tokenler"]) for s in dog]), [turler(s["etiketler"]) for s in dog])
        for d in dlar:
            d["gliner"] = set()
        print("GLiNER lavoir'de…", flush=True)
        for (i, _), g in zip(duz, gl.turler(gl.olasilik([" ".join(t) for _, t in duz]))):
            dlar[i]["gliner"] |= g
        modeller.append("gliner")
    for baslik, secim in ((f"gold ∋ {a.ornek_gold!r}", lambda d: sade(a.ornek_gold) in sade(d["gold"]))
                          if a.ornek_gold else (None, None),
                          (f"bizim ∋ {a.ornek_tur}", lambda d: a.ornek_tur in d["bizim"]) if a.ornek_tur else (None, None)):
        if not baslik:
            continue
        secilen = [d for d in dlar if secim(d)]
        print(f"\n=== Örnekler: {baslik} ({len(secilen)} diyalog, ilk {a.ornek_adet}) ===")
        for d in secilen[: a.ornek_adet]:
            print(f"[{d['alan']} / {d['gold']}] bizim: {', '.join(sorted(d['bizim'])) or '—'}")
            for tur, ifade in d["bizim_ifade"]:
                print(f"   → {tur}: «{ifade[:160]}»")
            for soz in d["sozler"]:
                print(f"   müşteri: {soz[:300]}")
    metin = rapor(dlar, modeller, f"Bağımsız metin testi: {AD}")
    metin += f"\nBizim: `{a.model}`" + ("" if a.filtresiz else " (olumsuzluk filtresi açık)")
    if a.gliner:
        metin += f" · GLiNER: `{a.gliner}`, eşikler (doğrulamada): " + " · ".join(f"{t} {gl.esik[t]}" for t in TURLER)
    print(metin)
    if a.rapor:
        Path(a.rapor).write_text(metin + "\n", encoding="utf-8")
        print(f"rapor: {a.rapor}")


if __name__ == "__main__":
    main()
