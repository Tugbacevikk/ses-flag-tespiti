"""Var olan ham veriyi (metinler aynı kalır) GÜNCEL etiket kurallarıyla (v2: cümlecik sınırı) yeniden etiketler.

    python src/yeniden_etiketle.py --girdi data/raw/gercek.jsonl     --cikti data/raw/gercek_v2.jsonl
    python src/yeniden_etiketle.py --girdi data/raw/diyaloglar.jsonl --cikti data/raw/diyaloglar_v2.jsonl

- Kaldığı yerden devam eder (çıktıdaki kimlikler atlanır); günlük kota dolunca durur, yarın aynı komut.
- Bir istekte birden çok kayıt (müşteri sırası toplamı ~--toplu) etiketlenir; kayıt bölünmez.
- Elenir (çıktıya yazılmaz): ilk qwen denemesi (eski biçim), kişisel veri, bahis/kumar içeriği
  (gerçek veride kaynak metnin TAMAMINA da bakılır: cümle temiz olsa bile metin bahis şikâyetiyse elenir).
- Gerçek veride sözlük güvenlik ağı (açık küfür → KUFUR) yeniden uygulanır.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from donustur import eski_bicim  # noqa: E402
from gercek_etiketle import DISLA, GERCEK, sozluk_agi  # noqa: E402
from uret import KISISEL_VERI, GunlukKotaDoldu, openai_llm, tekrarla, toplu_etiketle  # noqa: E402

KURAL_SURUMU = "v4"  # v3: IADE türü; v4: sorun açılışı, koşullu tehdit, rezalet→ŞİK, dolaylı iade/değişim

# offenseval (tweet) verisinin siyaset/spor kısmı çağrı merkezi diline benzemiyor ve etiketleri tartışmalı
# («teröristler» KÜFÜR mü?): eğitimden çıkarılır. Yalnız offenseval kaynağına uygulanır.
import re as _re  # noqa: E402

KONU_DISI = _re.compile(
    r"\b(seçim\w*|oy(lar\w*|u|unu|umu)?|parti\w*|chp|akp|ak parti|mhp|hdp|iyi parti|cumhurbaşkan\w*|başbakan\w*|"
    r"milletvekil\w*|meclis\w*|terör\w*|pkk|fetö|erdoğan\w*|kılıçdaroğlu\w*|imamoğlu\w*|bahçeli\w*|"
    r"maç\w*|gol\w*|hakem\w*|taraftar\w*|galatasaray\w*|fenerbahçe\w*|beşiktaş\w*|trabzon\w*|"
    r"şampiyon\w*|teknik direktör\w*|\w*spor\b)", _re.I)


def kaynak_metinleri() -> dict[str, str]:
    """gercek_indir.py çıktılarından kaynak_id → tam metin (bahis kontrolü için)."""
    metin = {}
    for yol in GERCEK.glob("*.jsonl"):
        if yol.name == "havuz.jsonl":
            continue
        for l in yol.open(encoding="utf-8"):
            x = json.loads(l)
            if "id" in x and "metin" in x:
                metin[f"{yol.stem}:{x['id']}"] = x["metin"]
    return metin


def ele(kayit: dict, kaynaklar: dict[str, str]) -> str | None:
    """Elenme sebebi ya da None."""
    if eski_bicim(kayit):
        return "eski_bicim"
    if kayit.get("kisisel_veri") or any(KISISEL_VERI.search(s["metin"]) for s in kayit["siralar"]):
        return "kisisel_veri"
    if any(DISLA.search(s["metin"]) for s in kayit["siralar"]):
        return "bahis_vb"
    if kayit.get("kaynak", "").startswith("offenseval") and any(
            KONU_DISI.search(s["metin"].replace("İ", "i").replace("I", "ı").lower()) for s in kayit["siralar"]):
        return "siyaset_spor"
    if "kaynak_id" in kayit:
        tam = kaynaklar.get(f"{kayit['kaynak'].split('_')[0]}:{kayit['kaynak_id']}", "")
        if DISLA.search(tam):
            return "bahis_vb_kaynak"
    return None


def ogeler(kayit: dict) -> list[tuple[int, str | None, str]]:
    """(sıra indeksi, önceki temsilci cümlesi, metin) — yalnız müşteri sıraları."""
    sonuc, onceki = [], None
    for i, s in enumerate(kayit["siralar"]):
        if s["konusmaci"] == "MUSTERI":
            sonuc.append((i, onceki, s["metin"]))
        else:
            onceki = s["metin"]
    return sonuc


def gruplar(kayitlar: list[dict], toplu: int) -> list[list[dict]]:
    gs, g, n = [], [], 0
    for k in kayitlar:
        m = len(ogeler(k))
        if g and n + m > toplu:
            gs.append(g)
            g, n = [], 0
        g.append(k)
        n += m
    if g:
        gs.append(g)
    return gs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--girdi", required=True)
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--toplu", type=int, default=12, help="bir istekteki müşteri cümlesi (yaklaşık)")
    ap.add_argument("--gunluk-istek", type=int, default=400)
    ap.add_argument("--istek-arasi", type=float, default=4.0)
    a = ap.parse_args()

    girdi, cikti = Path(a.girdi), Path(a.cikti)
    if girdi.resolve() == cikti.resolve():
        sys.exit("Çıktı girdinin üstüne yazılamaz; ör. --cikti data/raw/gercek_v2.jsonl")
    kayitlar = [json.loads(l) for l in girdi.open(encoding="utf-8") if l.strip()]
    yapilan = {json.loads(l)["id"] for l in cikti.open(encoding="utf-8")} if cikti.exists() else set()
    kaynaklar = kaynak_metinleri()

    elenen: dict[str, int] = {}
    kalan = []
    for k in kayitlar:
        sebep = ele(k, kaynaklar)
        if sebep:
            elenen[sebep] = elenen.get(sebep, 0) + 1
        elif k["id"] not in yapilan:
            kalan.append(k)
    print(f"{girdi}: {len(kayitlar)} kayıt · elenen {elenen or 0} · daha önce yapılan {len(yapilan)} · kalan {len(kalan)}")

    model = os.getenv("LLM_ETIKET_MODEL") or os.getenv("LLM_MODEL", "qwen2.5:7b")
    llm = openai_llm(0.2)
    istek = degisen = toplam = 0
    cikti.parent.mkdir(parents=True, exist_ok=True)
    with cikti.open("a", encoding="utf-8") as f:
        for grup in gruplar(kalan, a.toplu):
            if istek >= a.gunluk_istek:
                print(f"İstek sınırı ({a.gunluk_istek}) doldu. Aynı komutla kaldığı yerden devam.")
                break
            liste = [(k, o) for k in grup for o in ogeler(k)]
            try:
                sonuc = tekrarla(lambda: toplu_etiketle(llm, model, [(o[1], o[2]) for _, o in liste]))
            except GunlukKotaDoldu as e:
                print(f"\nGÜNLÜK KOTA DOLDU ({e}). Yarın aynı komutla devam.")
                break
            istek += 1
            if sonuc is None:
                print(f"  ! {grup[0]['id']}… grubu etiketlenemedi, sonraki çalıştırmada yeniden denenecek")
                continue
            for (k, (i, _, _)), (flagler, gecersiz) in zip(liste, sonuc):
                degisen += k["siralar"][i].get("flagler") != flagler
                toplam += 1
                k["siralar"][i]["flagler"] = flagler
                k["gecersiz_etiket"] = gecersiz
            for k in grup:
                for s in k["siralar"]:
                    if s["konusmaci"] != "MUSTERI":
                        s["flagler"] = []
                if "kaynak_id" in k:  # gerçek veri: tek sıra; açık küfür kaçmasın
                    k.pop("kufur_sozlukten", None)
                    sozluk_agi(k)
                k["etiket_modeli"], k["etiket_kurali"] = model, KURAL_SURUMU
                k.pop("yeniden_etiketlendi", None)
                f.write(json.dumps(k, ensure_ascii=False) + "\n")
            f.flush()
            print(f"istek {istek}: {len(grup)} kayıt, {len(liste)} müşteri cümlesi · "
                  f"şimdiye dek değişen {degisen}/{toplam} cümle")
            time.sleep(a.istek_arasi)
    print(f"\nBitti/durdu → {cikti}. Sonra: python src/donustur.py --girdi {cikti} --cikti data/bilou/{cikti.stem}.jsonl")


if __name__ == "__main__":
    sys.exit(main())
