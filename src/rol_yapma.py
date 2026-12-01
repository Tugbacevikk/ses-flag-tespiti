"""Gerçek insan sesiyle ÖLÇÜM için rol yapma senaryoları hazırlar.

    python src/rol_yapma.py --girdi data/raw/diyaloglar_v2.jsonl --bolum modeller/flag-model-v2/bolum.json --adet 8

Çıktı (data/rol_yapma/):
  senaryolar.md        yazdırılıp okunacak metinler (flag'ler GÖSTERİLMEZ: okuyan doğal konuşsun)
  <id>.json            doğru cevap (konuşmacı, metin, flag'ler) — kaydı bu klasöre AYNI ADLA koy: <id>.m4a / .wav / .mp3
  cevap_anahtari.md    hangi cümlede hangi flag var (ölçümden sonra bakmak için)

Ölçüm: python src/uctan_uca.py data/rol_yapma --api http://localhost:8001
uctan_uca metni HİZALAYARAK ölçer (saniye gerekmez): okurken küçük sapmalar sorun olmaz; ama doğaçlama eklenen
cümleler doğru cevapta olmadığı için ölçümü bozar. Senaryolar EĞİTİMDE GÖRÜLMEMİŞ (test kümesi) diyaloglardan seçilir.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from donustur import eski_bicim  # noqa: E402

KOK = Path(__file__).parent.parent
TUR_AD = {"SIKAYET": "ŞİKAYET", "IPTAL": "İPTAL", "KUFUR": "KÜFÜR", "IADE": "İADE"}


def _flag_metni(sira: dict, f: dict) -> str:
    if f.get("metin"):
        return f["metin"]
    from bilou import tokenize
    kel = [t[0] for t in tokenize(sira["metin"])]
    return " ".join(kel[f["bas"]: f["bit"] + 1])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--girdi", default=str(KOK / "data" / "raw" / "diyaloglar_v2.jsonl"))
    ap.add_argument("--bolum", help="egit.py bolum.json: yalnız test kümesi (önerilir)")
    ap.add_argument("--adet", type=int, default=8)
    ap.add_argument("--en-cok-sira", type=int, default=12, help="çok uzun diyalogları atla (okuması yorucu)")
    ap.add_argument("--cikti", default=str(KOK / "data" / "rol_yapma"))
    ap.add_argument("--tohum", type=int, default=11)
    a = ap.parse_args()

    dlg = [json.loads(l) for l in Path(a.girdi).open(encoding="utf-8") if l.strip()]
    dlg = [d for d in dlg if not eski_bicim(d) and not d.get("kisisel_veri") and len(d["siralar"]) <= a.en_cok_sira]
    if a.bolum:
        bolum = json.loads(Path(a.bolum).read_text(encoding="utf-8"))
        dlg = [d for d in dlg if bolum.get(d["id"]) == "test"]
    # çeşitlilik: flag'li ve flag'siz karışık; her türden en az birkaç tane
    rnd = random.Random(a.tohum)
    rnd.shuffle(dlg)
    turler = lambda d: {f["tur"] for s in d["siralar"] for f in s.get("flagler", [])}  # noqa: E731
    secilen, gorulen = [], set()
    for d in dlg:  # önce yeni tür getirenler
        if turler(d) - gorulen and len(secilen) < a.adet:
            secilen.append(d)
            gorulen |= turler(d)
    flagsiz = [d for d in dlg if not turler(d) and d not in secilen][:max(1, a.adet // 5)]
    secilen += flagsiz[: a.adet - len(secilen)]
    secilen += [d for d in dlg if d not in secilen][: a.adet - len(secilen)]
    if not secilen:
        sys.exit("uygun diyalog yok")

    cikti = Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    senaryo = ["# Rol yapma senaryoları\n",
               "İki kişi: **TEMSİLCİ** ve **MÜŞTERİ**. Telefonla (hoparlörde) ya da yüz yüze konuşup kaydedin.",
               "- Metni olduğu gibi, ama doğal tonda okuyun; müşteri sinirliyse sinirli okusun.",
               "- Cümle eklemeyin/atlamayın (küçük takılmalar sorun değil).",
               "- Kaydı bu klasöre senaryonun numarasıyla kaydedin: ör. `dlg_00123.m4a`.",
               "- Mümkünse iki kişi ayrı kanala (stereo) kaydedilsin; olmuyorsa tek mikrofon da olur.\n"]
    anahtar = ["# Cevap anahtarı (kayıttan SONRA bakın)\n"]
    for n, d in enumerate(secilen, 1):
        dogru = {"id": d["id"], "kaynak": "rol_yapma",
                 "siralar": [{"konusmaci": s["konusmaci"], "metin": s["metin"],
                              "flagler": [dict(f, metin=_flag_metni(s, f)) for f in s.get("flagler", [])]
                              if s["konusmaci"] == "MUSTERI" else []} for s in d["siralar"]]}
        (cikti / f"{d['id']}.json").write_text(json.dumps(dogru, ensure_ascii=False, indent=1), encoding="utf-8")
        senaryo.append(f"\n---\n\n## {n}. Senaryo — kayıt adı: `{d['id']}`\n")
        anahtar.append(f"\n## {n}. `{d['id']}`")
        for s in dogru["siralar"]:
            kim = "TEMSİLCİ" if s["konusmaci"] == "TEMSILCI" else "MÜŞTERİ"
            senaryo.append(f"**{kim}:** {s['metin']}\n")
            for f in s["flagler"]:
                anahtar.append(f"- {TUR_AD.get(f['tur'], f['tur'])}: «{f['metin']}»")
        if not any(s["flagler"] for s in dogru["siralar"]):
            anahtar.append("- (flag yok)")
    (cikti / "senaryolar.md").write_text("\n".join(senaryo) + "\n", encoding="utf-8")
    (cikti / "cevap_anahtari.md").write_text("\n".join(anahtar) + "\n", encoding="utf-8")
    sayi = {t: sum(1 for d in secilen for s in d["siralar"] for f in s.get("flagler", []) if f["tur"] == t)
            for t in TUR_AD}
    print(f"{len(secilen)} senaryo → {cikti}  (flag sayıları: {sayi})")
    print("Yazdır: senaryolar.md · kayıtları aynı klasöre <id>.m4a/.wav adıyla koy · "
          f"ölç: python src/uctan_uca.py {cikti} --api http://localhost:8001")


if __name__ == "__main__":
    sys.exit(main())
