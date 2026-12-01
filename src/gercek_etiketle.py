"""Gerçek insan yazısını (gercek_indir.py çıktısı) temizler, cümlelere böler, örnekler ve LLM ile TOPLU etiketler.

    python src/gercek_etiketle.py --hazirla              # 1) cümle havuzunu hazırla (LLM yok, ücretsiz)
    python src/gercek_etiketle.py --gunluk-istek 200     # 2) etiketle; kota dolunca durur, yarın kaldığı yerden

Yerel model (Ollama) ile kota yok, bekleme gerekmez:
    $env:LLM_BASE_URL="http://localhost:11434/v1"; $env:LLM_API_KEY="ollama"; $env:LLM_ETIKET_MODEL="qwen2.5:14b"
    python src/gercek_etiketle.py --gunluk-istek 100000 --istek-arasi 0

Çıktı: data/raw/gercek.jsonl — uret.py ile aynı biçim (tek sıralı "diyalog"), yani doğrudan:
    python src/donustur.py --girdi data/raw/gercek.jsonl --cikti data/bilou/gercek.jsonl
ve Veri İnceleme ekranında elle kontrol.

Hangi metinler alınır (varsayılan sayılar, --adet ile değişir):
  nanelimon  etiket 1.0 (şikâyet)       300 cümle   → gerçek şikâyet / iptal dili
  nanelimon  etiket 0.0 (şikâyet değil) 100 cümle   → flag'siz gerçek cümleler
  offenseval OFF (saldırgan)             300 cümle   → gerçek küfür / hakaret
  offenseval NOT                         100 cümle   → "köpek", "psikopat" gibi kelimeler hakaretsiz geçen cümleler
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import tokenize  # noqa: E402
from kufur_sozluk import kufur_bul  # noqa: E402
from uret import KISISEL_VERI, GunlukKotaDoldu, openai_llm, tekrarla, toplu_etiketle  # noqa: E402

KOK = Path(__file__).parent.parent
GERCEK = KOK / "data" / "gercek"

# (kaynak dosya, orijinal etiket, havuz adı, varsayılan adet, metin başına en fazla cümle)
SECIMLER = [
    ("nanelimon", "1.0", "nanelimon_sikayet", 300, 2),
    ("nanelimon", "0.0", "nanelimon_normal", 100, 1),
    ("offenseval", "OFF", "offenseval_off", 300, 1),
    ("offenseval", "NOT", "offenseval_not", 100, 1),
]
# çağrı merkezi diline hiç uymayan konular (bahis siteleri vb.)
DISLA = re.compile(r"\b(bet|bahis|casino|kumar|slot|rulet|iddaa|oslobet|\w+bet|çevrim şartı|freespin|"
                   r"bonus\w*|kombine|freebet|çekim talebi\w*)\b|"
                   r"\b\d+(\.\d+)?\s*oran\w*|\boyun(a|u|da|dan|lar)?\b|\bbakiye", re.I)
# kart/hesap numarasının son haneleri ("sonu 0469 ile biten", "5009 ile biten") — kişisel veri sayılır
KART_SONU = re.compile(r"\b(sonu\s+)?\d{4}\s+ile\s+biten|\bsonu\s+\d{4}\b", re.I)
# çağrı merkezi konularına yakın metinler öne alınır (nanelimon'un çoğu ürün yorumu: "çanta küçük geldi")
HIZMET = re.compile(r"(müşteri hizmet|arıza|servis|teknik|kargo|teslim|iade|fatura|abone|iptal|sipariş|destek|"
                    r"aradım|ulaşam|ücret|hesab|hattım|hat |internet|operatör|çağrı|temsilci|şikayet|şikâyet|"
                    r"bekliyorum|dönüş|cevap ver|kart|banka|taahhüt|sözleşme|kesinti)", re.I)
_EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿️‍]")
# cümle sonu: sayıdan sonraki nokta bölmez ("Tüketici Kanunu 31. madde", "05.08.2024")
_CUMLE = re.compile(r"(?<=[^\d\s][.!?…])\s+(?=[A-ZÇĞİÖŞÜ\"'])")


def temizle(metin: str) -> str:
    m = re.sub(r"@USER|https?://\S+|\bURL\b|RT\b", " ", metin)
    m = re.sub(r"#(\w+)", r" \1", m)          # hashtag işaretini at, kelimeyi bırak ("yorum#hoş" → "yorum hoş")
    m = re.sub(r"[\"“”«»]", "", m)              # çift tırnaklar (STT çıktısında olmaz)
    m = _EMOJI.sub(" ", m)
    m = re.sub(r"([!?.,])\1{2,}", r"\1", m)   # "!!!!" → "!"
    m = re.sub(r"(\w)\1{3,}", r"\1\1", m)     # "çooook" → "çook" (abartıyı tamamen silmeden kısalt)
    m = m.strip(" \"'“”")
    return " ".join(m.split())


def cumlelere_bol(metin: str, en_az: int = 3, en_cok: int = 40) -> list[str]:
    sonuc = []
    for c in _CUMLE.split(metin):
        c = c.strip()
        n = len([t for t in tokenize(c) if re.search(r"\w", t[0])])
        if en_az <= n <= en_cok and not KISISEL_VERI.search(c) and not KART_SONU.search(c) and not DISLA.search(c):
            sonuc.append(c)
    return sonuc


def hazirla(adetler: dict[str, int], tohum: int) -> Path:
    rng = random.Random(tohum)
    havuz_yolu = GERCEK / "havuz.jsonl"
    toplam = 0
    with havuz_yolu.open("w", encoding="utf-8") as f:
        for kaynak, etiket, ad, varsayilan, metin_basi in SECIMLER:
            yol = GERCEK / f"{kaynak}.jsonl"
            if not yol.exists():
                print(f"! {yol} yok, atlandı (önce: python src/gercek_indir.py)")
                continue
            satirlar = [json.loads(l) for l in yol.open(encoding="utf-8")]
            satirlar = [s for s in satirlar if str(s.get("orijinal_etiket")) == etiket]
            rng.shuffle(satirlar)
            if kaynak == "nanelimon":  # hizmet şikâyetleri önce (sıralama kararlı: karışıklık korunur)
                satirlar.sort(key=lambda s: not HIZMET.search(s["metin"]))
            hedef, secilen = adetler.get(ad, varsayilan), []
            for s in satirlar:
                if DISLA.search(s["metin"]):  # konu metnin tamamına bakılarak elenir (bahis şikâyetinin her cümlesi)
                    continue
                for c in cumlelere_bol(temizle(s["metin"]))[:metin_basi]:
                    secilen.append({"id": f"gercek_{ad}_{len(secilen):05d}", "kaynak": ad,
                                    "kaynak_id": s["id"], "orijinal_etiket": etiket, "metin": c})
                    if len(secilen) >= hedef:
                        break
                if len(secilen) >= hedef:
                    break
            for x in secilen:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
            toplam += len(secilen)
            print(f"{ad:20s} {len(secilen):5d} cümle  (havuzda {len(satirlar)} metin)")
    print(f"Toplam {toplam} cümle → {havuz_yolu}")
    return havuz_yolu


def etiketle(cikti: Path, toplu: int, gunluk_istek: int, istek_arasi: float) -> None:
    havuz = [json.loads(l) for l in (GERCEK / "havuz.jsonl").open(encoding="utf-8")]
    yapilan = {json.loads(l)["id"] for l in cikti.open(encoding="utf-8")} if cikti.exists() else set()
    kalan = [h for h in havuz if h["id"] not in yapilan]
    print(f"Havuz {len(havuz)}, daha önce etiketlenen {len(yapilan)}, kalan {len(kalan)}")
    model = os.getenv("LLM_ETIKET_MODEL") or os.getenv("LLM_MODEL", "qwen2.5:7b")
    llm = openai_llm(0.2)  # etiketlemede düşük sıcaklık: tutarlılık
    istek = 0
    cikti.parent.mkdir(parents=True, exist_ok=True)
    with cikti.open("a", encoding="utf-8") as f:
        for i in range(0, len(kalan), toplu):
            if istek >= gunluk_istek:
                print(f"Günlük istek sınırı ({gunluk_istek}) doldu. Yarın aynı komutla devam.")
                break
            grup = kalan[i: i + toplu]
            try:
                sonuc = tekrarla(lambda: toplu_etiketle(llm, model, [(None, g["metin"]) for g in grup]))
            except GunlukKotaDoldu as e:
                print(f"\nGÜNLÜK KOTA DOLDU ({e}). Yarın aynı komutla devam.")
                break
            istek += 1
            if sonuc is None:
                print(f"  ! {grup[0]['id']}… grubu etiketlenemedi, sonraki çalıştırmada yeniden denenecek")
                continue
            for g, (flagler, gecersiz) in zip(grup, sonuc):
                f.write(json.dumps({
                    "id": g["id"], "kaynak": g["kaynak"], "kaynak_id": g["kaynak_id"],
                    "orijinal_etiket": g["orijinal_etiket"], "etiket_modeli": model,
                    "siralar": [{"konusmaci": "MUSTERI", "metin": g["metin"], "flagler": flagler}],
                    "gecersiz_etiket": gecersiz, "kisisel_veri": False, "eksik_flagler": [],
                }, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{len(yapilan) + i + len(grup)}/{len(havuz)}] istek {istek}: "
                  f"{sum(len(x[0]) for x in sonuc)} flag")
            time.sleep(istek_arasi)


def _kufursuz_off(x: dict) -> bool:
    return x["kaynak"] == "offenseval_off" and not any(f["tur"] == "KUFUR" for f in x["siralar"][0]["flagler"])


def sozluk_agi(x: dict) -> int:
    """Açık küfür geçip KUFUR etiketi olmayan yerlere KUFUR ekler. Çakışan SIKAYET/IPTAL öbeği SİLİNMEZ:
    BILOU dönüşümünde KUFUR öncelikli olduğu için o öbek küfrün etrafında bölünür ("bu salak modem yine
    bozuldu" → "salak" KUFUR, "modem yine bozuldu" SIKAYET). Eklenen sayısını döner; satır işaretlenir."""
    sira = x["siralar"][0]
    kelimeler = [t[0] for t in tokenize(sira["metin"])]
    eklenen = 0
    for bas, bit in kufur_bul(kelimeler):
        aralik = set(range(bas, bit + 1))
        if any(f["tur"] == "KUFUR" and aralik & set(range(f["bas"], f["bit"] + 1)) for f in sira["flagler"]):
            continue
        sira["flagler"].append({"tur": "KUFUR", "bas": bas, "bit": bit, "metin": " ".join(kelimeler[bas: bit + 1])})
        eklenen += 1
    if eklenen:
        x["kufur_sozlukten"] = x.get("kufur_sozlukten", 0) + eklenen
    return eklenen


def duzelt(cikti: Path, toplu: int, istek_arasi: float, gunluk_istek: int) -> None:
    """1) Küfür bulunmamış saldırgan tweet'leri (yeni kurallarla) yeniden etiketle,
    2) tüm satırlara sözlük güvenlik ağını uygula. Dosya yerinde güncellenir (.bak yedeği alınır)."""
    satirlar = [json.loads(l) for l in cikti.open(encoding="utf-8")]
    yedek = cikti.with_suffix(".jsonl.bak")
    if not yedek.exists():
        yedek.write_text(cikti.read_text(encoding="utf-8"), encoding="utf-8")
    hedef = [x for x in satirlar if _kufursuz_off(x) and not x.get("yeniden_etiketlendi")]
    print(f"Yeniden etiketlenecek (saldırgan ama KUFUR'suz): {len(hedef)}")
    model = os.getenv("LLM_ETIKET_MODEL") or os.getenv("LLM_MODEL", "qwen2.5:7b")
    llm = openai_llm(0.2) if hedef else None
    istek = degisen = 0
    for i in range(0, len(hedef), toplu):
        if istek >= gunluk_istek:
            print("İstek sınırı doldu; kalanlar bir sonraki çalıştırmada.")
            break
        grup = hedef[i: i + toplu]
        try:
            sonuc = tekrarla(lambda: toplu_etiketle(llm, model, [(None, g["siralar"][0]["metin"]) for g in grup]))
        except GunlukKotaDoldu as e:
            print(f"GÜNLÜK KOTA DOLDU ({e}). Yapılanlar kaydedildi; yarın aynı komutla devam.")
            break
        istek += 1
        if sonuc is None:
            continue
        for g, (flagler, gecersiz) in zip(grup, sonuc):
            once = g["siralar"][0]["flagler"]
            g["siralar"][0]["flagler"], g["gecersiz_etiket"] = flagler, gecersiz
            g["yeniden_etiketlendi"], g["etiket_modeli"] = True, model
            degisen += once != flagler
        print(f"  istek {istek}: {sum(any(f['tur'] == 'KUFUR' for f in x[0]) for x in sonuc)}/{len(grup)} cümlede KUFUR")
        time.sleep(istek_arasi)
    ag = sum(sozluk_agi(x) > 0 for x in satirlar)
    cikti.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in satirlar), encoding="utf-8")
    print(f"Yeniden etiketlemede değişen: {degisen} cümle; sözlük ağının KUFUR eklediği: {ag} cümle "
          f"(Veri İnceleme'de 'kufur_sozlukten' alanıyla bakılabilir). Yedek: {yedek}")


def rapor(cikti: Path, ornek: int = 5, tohum: int = 1) -> None:
    """Kaynak (orijinal etiket) bazında Gemini etiketlerinin oranı + elle bakılacak örnekler.

    Beklenen: offenseval_off'ta KUFUR oranı yüksek, offenseval_not'ta ~0; nanelimon_sikayet'te SIKAYET yüksek,
    nanelimon_normal'da düşük. Sapmalar LLM'in kaçırdığı/uydurduğu etiketlere işaret eder."""
    satirlar = [json.loads(l) for l in cikti.open(encoding="utf-8")]
    gruplar: dict[str, list[dict]] = {}
    for s in satirlar:
        gruplar.setdefault(s["kaynak"], []).append(s)
    rng = random.Random(tohum)
    print(f"{'kaynak':20s} {'cümle':>6s} {'SIKAYET':>8s} {'IPTAL':>6s} {'KUFUR':>6s} {'IADE':>6s}   (flag içeren cümle oranı)")
    for ad, ss in sorted(gruplar.items()):
        oran = {t: sum(any(f["tur"] == t for f in x["siralar"][0]["flagler"]) for x in ss) / len(ss)
                for t in ("SIKAYET", "IPTAL", "KUFUR", "IADE")}
        print(f"{ad:20s} {len(ss):6d} {oran['SIKAYET']:8.0%} {oran['IPTAL']:6.0%} {oran['KUFUR']:6.0%} "
              f"{oran['IADE']:6.0%}")
    # en şüpheli iki grup: saldırgan ama küfür bulunmamış / saldırgan değil ama küfür bulunmuş
    supheli = {
        "offenseval_off, KUFUR YOK": [x for x in gruplar.get("offenseval_off", [])
                                      if not any(f["tur"] == "KUFUR" for f in x["siralar"][0]["flagler"])],
        "offenseval_not, KUFUR VAR": [x for x in gruplar.get("offenseval_not", [])
                                      if any(f["tur"] == "KUFUR" for f in x["siralar"][0]["flagler"])],
        "nanelimon_sikayet, FLAG YOK": [x for x in gruplar.get("nanelimon_sikayet", [])
                                        if not x["siralar"][0]["flagler"]],
    }
    for baslik, liste in supheli.items():
        print(f"\n--- {baslik}: {len(liste)} cümle, örnekler:")
        for x in rng.sample(liste, min(ornek, len(liste))):
            f = ", ".join(f"{y['tur']}:{y['metin']}" for y in x["siralar"][0]["flagler"]) or "-"
            print(f"  • {x['siralar'][0]['metin'][:140]}\n      → {f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hazirla", action="store_true", help="cümle havuzunu (yeniden) oluştur")
    ap.add_argument("--adet", nargs="*", default=[], help="ör. nanelimon_sikayet=500 offenseval_off=200")
    ap.add_argument("--tohum", type=int, default=7)
    ap.add_argument("--cikti", default=str(KOK / "data/raw/gercek.jsonl"))
    ap.add_argument("--toplu", type=int, default=10, help="bir istekte etiketlenen cümle")
    ap.add_argument("--gunluk-istek", type=int, default=200, help="bu çalıştırmada en fazla istek")
    ap.add_argument("--istek-arasi", type=float, default=4.0, help="istekler arası bekleme (sn; dakikalık sınır)")
    ap.add_argument("--rapor", action="store_true", help="kaynak bazında oranlar + şüpheli örnekler (LLM yok)")
    ap.add_argument("--duzelt", action="store_true",
                    help="küfür bulunmamış saldırgan tweet'leri yeniden etiketle + sözlük güvenlik ağı")
    a = ap.parse_args()
    if a.duzelt:
        duzelt(Path(a.cikti), a.toplu, a.istek_arasi, a.gunluk_istek)
        return
    if a.rapor:
        rapor(Path(a.cikti))
        return
    if a.hazirla:
        hazirla({k: int(v) for k, v in (x.split("=") for x in a.adet)}, a.tohum)
        return
    if not (GERCEK / "havuz.jsonl").exists():
        sys.exit("Önce havuzu hazırla: python src/gercek_etiketle.py --hazirla")
    etiketle(Path(a.cikti), a.toplu, a.gunluk_istek, a.istek_arasi)


if __name__ == "__main__":
    main()
