"""LLM ile etiketli sentetik çağrı diyalogları üretir (iki adımlı: önce diyalog, sonra etiket).

OpenAI uyumlu her API ile çalışır: Ollama (yerel, ücretsiz), vLLM, OpenAI, OpenRouter...

    $env:LLM_BASE_URL="http://localhost:11434/v1"; $env:LLM_MODEL="qwen2.5:7b"
    python src/uret.py --adet 10 --cikti data/raw/diyaloglar.jsonl

Diyalog ve etiket için farklı model kullanılabilir (etiketleme daha zor iştir):
    $env:LLM_ETIKET_MODEL="qwen2.5:14b"

Gemini (OpenAI uyumlu uç nokta):
    $env:LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
    $env:LLM_API_KEY="<AI Studio anahtarı>"; $env:LLM_MODEL="<gemini flash modeli>"; $env:LLM_REASONING_EFFORT="low"

Her kayıtta kalite alanları tutulur:
    eksik_flagler   : senaryoda istenip etiketlerde çıkmayan türler (LLM istenen davranışı yazmamış ya da etiketleyememiş)
    kufur_eklendi   : KUFUR istenip LLM yazmadığı için hakaret kalıbı eklendi mi
    kisisel_veri    : metinde kimlik/telefon/IBAN benzeri numara var mı (bu kayıtlar donustur.py'de atlanır)
    gecersiz_etiket : LLM'in verdiği geçersiz aralık sayısı (atıldı)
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
from typing import Callable

sys.path.insert(0, str(Path(__file__).parent))
from bilou import ETIKETLER, tokenize  # noqa: E402
from prompts import (  # noqa: E402
    DIYALOG_SEMASI, DIYALOG_SISTEM, ETIKET_ORNEKLERI, TOPLU_ETIKET_SEMASI, TOPLU_ETIKET_SISTEM,
    diyalog_promptu, json_ayikla, toplu_etiket_promptu,
)
from senaryo import giden_senaryo, halk_agzi_yap, senaryo_uret  # noqa: E402

KOK = Path(__file__).parent.parent
LLM = Callable[[str, list[dict], dict, str], dict]  # (sistem, mesajlar, şema, model) → JSON

# 10+ haneli numara (TC, telefon, abone no), IBAN, kart numarası
KISISEL_VERI = re.compile(r"\b\d[\d ]{9,}\d\b|\bTR\d{2}[\d ]{10,}|\b\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{4}\b", re.I)


# ---------------------------------------------------------------- LLM bağlantısı

def openai_llm(sicaklik: float) -> LLM:
    from openai import OpenAI

    client = OpenAI(base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
                    api_key=os.getenv("LLM_API_KEY", "ollama"))
    sema_destegi = {"var": True}
    efor = os.getenv("LLM_REASONING_EFFORT")  # ör. "low" (Gemini 3'te düşünme tamamen kapatılamıyor)

    def cagir(sistem: str, mesajlar: list[dict], sema: dict, model: str) -> dict:
        tum = [{"role": "system", "content": sistem}, *mesajlar]
        # Üst sınır: küçük modeller bazen durmadan üretir (ilk denemede 3.500 token, 651 sn).
        # "Düşünen" modellerde (Gemini 3 vb.) düşünme tokenları da sınıra sayıldığı için sınır büyütülür.
        sinir = 400 if "flagler" in sema["properties"] else 2000
        ek = {}
        if efor:
            ek["reasoning_effort"] = efor
            sinir *= 8
        if sema_destegi["var"]:
            try:  # JSON şemasıyla sınırlı çıktı (Ollama ≥ 0.5, OpenAI destekler)
                r = client.chat.completions.create(
                    model=model, temperature=sicaklik, messages=tum, max_tokens=sinir,
                    response_format={"type": "json_schema", "json_schema": {"name": "cikti", "schema": sema}}, **ek,
                )
                return json_ayikla(r.choices[0].message.content)
            except Exception as e:  # noqa: BLE001
                if "response_format" not in str(e) and "json_schema" not in str(e):
                    raise
                print("  ! sunucu JSON şemasını desteklemiyor, serbest JSON moduna geçiliyor")
                sema_destegi["var"] = False
        r = client.chat.completions.create(model=model, temperature=sicaklik, messages=tum, max_tokens=sinir,
                                           response_format={"type": "json_object"}, **ek)
        return json_ayikla(r.choices[0].message.content)

    return cagir


class GunlukKotaDoldu(Exception):
    """Ücretsiz katmanın GÜNLÜK istek hakkı bitti: beklemek işe yaramaz, yarın aynı komutla devam edilir."""


def _gunluk_kota_mi(mesaj: str) -> bool:
    m = mesaj.lower().replace("_", "").replace(" ", "")
    return "perday" in m or "requestsperday" in m or "dailylimit" in m or "günlük" in m


def tekrarla(fn, deneme: int = 4):
    for i in range(deneme):
        try:
            return fn()
        except GunlukKotaDoldu:
            raise
        except Exception as e:  # noqa: BLE001
            mesaj = str(e)
            if _gunluk_kota_mi(mesaj):
                raise GunlukKotaDoldu(mesaj[:300]) from e
            limit = "429" in mesaj or "RESOURCE_EXHAUSTED" in mesaj or "rate" in mesaj.lower()
            bekle = 20 * (i + 1) if limit else 1  # ücretsiz katmanın dakikalık istek sınırı
            print(f"  deneme {i + 1} hata: {mesaj[:200]}" + (f" → {bekle} sn bekleniyor" if limit else ""))
            time.sleep(bekle)
    return None


# ---------------------------------------------------------------- adımlar

def diyalog_yaz(llm: LLM, model: str, s: dict) -> list[dict]:
    veri = llm(DIYALOG_SISTEM, [{"role": "user", "content": diyalog_promptu(s)}], DIYALOG_SEMASI, model)
    siralar = [{"konusmaci": str(x.get("konusmaci", "")).upper(), "metin": str(x.get("metin", "")).strip()}
               for x in veri.get("siralar", [])]
    siralar = [x for x in siralar if x["metin"] and x["konusmaci"] in ("TEMSILCI", "MUSTERI")]
    if sum(x["konusmaci"] == "MUSTERI" for x in siralar) < 2:
        raise ValueError("diyalogda yeterli müşteri sırası yok")
    if s.get("halk_agzi"):  # dert yanarken duraksama doğal; STT'de "..." olmaz → virgüle çevir, reddetme
        for x in siralar:
            x["metin"] = re.sub(r"\s*(\.\.\.|…)\s*", ", ", x["metin"]).strip(", ") or x["metin"]
    kekeleme_hatasi(siralar)
    return siralar


def kekeleme_hatasi(siralar: list[dict]) -> None:
    """"Mer... hem... internetim..." tarzı diyalogları reddeder (tekrar üretilir).
    Bir sırada 2+ üç nokta varsa ya da sıraların %25'inden fazlasında üç nokta geçiyorsa bozuk sayılır."""
    for x in siralar:
        x["metin"] = x["metin"].replace("…", "...")
    noktali = [x["metin"].count("...") for x in siralar]
    if max(noktali) >= 2 or sum(n > 0 for n in noktali) > len(siralar) * 0.25:
        raise ValueError("diyalog kekeleme ('...') içeriyor, yeniden üretiliyor")


def _ornek_mesajlar() -> list[dict]:
    """Örnekler tek bir toplu istek/cevap çifti olarak verilir."""
    ogeler = [(onceki, [t[0] for t in tokenize(metin)]) for onceki, metin, _ in ETIKET_ORNEKLERI]
    cevap = {"cumleler": [
        {"no": i, "flagler": [{**f, "metin": " ".join(kel[f["bas"]: f["bit"] + 1])} for f in c["flagler"]]}
        for i, ((_, kel), (_, _, c)) in enumerate(zip(ogeler, ETIKET_ORNEKLERI), 1)]}
    return [{"role": "user", "content": toplu_etiket_promptu(ogeler)},
            {"role": "assistant", "content": json.dumps(cevap, ensure_ascii=False)}]


def _kelime_anahtari(k: str) -> str:
    return "".join(ch for ch in k.replace("I", "ı").replace("İ", "i").lower() if ch.isalnum())


def _numara_duzelt(kelimeler: list[str], bas: int, bit: int, metin: str) -> tuple[int, int] | None:
    """LLM'in yazdığı öbek metni, verdiği numaralarla uyuşuyorsa aynen; uyuşmuyorsa metni cümlede arar
    (birden çok yerde geçiyorsa verilen numaraya en yakını). Hiç yoksa None (uydurma öbek)."""
    hedef = [a for a in (_kelime_anahtari(t) for t in metin.split()) if a]
    anahtar = [_kelime_anahtari(k) for k in kelimeler]
    if not hedef:
        return None
    if 0 <= bas <= bit < len(kelimeler) and [a for a in anahtar[bas: bit + 1] if a] == hedef:
        return bas, bit
    adaylar = []
    for i in range(len(anahtar)):
        j, n = i, 0  # noktalama tokenlerini atlayarak eşleştir
        while j < len(anahtar) and n < len(hedef):
            if anahtar[j] == "":
                j += 1
                continue
            if anahtar[j] != hedef[n]:
                break
            j, n = j + 1, n + 1
        if n == len(hedef) and anahtar[i]:
            adaylar.append((i, j - 1))
    if not adaylar:
        return None
    return min(adaylar, key=lambda a: abs(a[0] - bas))


def flagleri_dogrula(kelimeler: list[str], ham: list) -> tuple[list[dict], int]:
    """LLM'in verdiği öbekleri denetler: tür, aralık, kenar noktalaması, çakışma. (geçerliler, atılan sayısı)"""
    gecerli, gecersiz, dolu = [], 0, set()
    for f in ham or []:
        try:
            tur, bas, bit = str(f["tur"]).upper(), int(f["bas"]), int(f["bit"])
        except (KeyError, TypeError, ValueError):
            gecersiz += 1
            continue
        if tur not in ETIKETLER:
            gecersiz += 1
            continue
        if f.get("metin"):  # çift kontrol: numara ile yazılan metin uyuşmuyorsa metni cümlede ara
            duzeltilmis = _numara_duzelt(kelimeler, bas, bit, str(f["metin"]))
            if duzeltilmis is None:
                gecersiz += 1
                continue
            bas, bit = duzeltilmis
        if not 0 <= bas <= bit < len(kelimeler):
            gecersiz += 1
            continue
        # noktalamayı kenarlardan kırp
        while bas <= bit and not re.search(r"\w", kelimeler[bas]):
            bas += 1
        while bit >= bas and not re.search(r"\w", kelimeler[bit]):
            bit -= 1
        aralik = set(range(bas, bit + 1))
        if bas > bit or (aralik & dolu and tur != "KUFUR"):
            gecersiz += 1  # boş ya da başka bir öbekle çakışıyor (KUFUR hariç; o öncelikli)
            continue
        dolu |= aralik
        gecerli.append({"tur": tur, "bas": bas, "bit": bit, "metin": " ".join(kelimeler[bas: bit + 1])})
    return gecerli, gecersiz


def toplu_etiketle(llm: LLM, model: str, ogeler: list[tuple[str | None, str]]) -> list[tuple[list[dict], int]]:
    """Birden çok müşteri cümlesini TEK istekte etiketler: [(önceki temsilci cümlesi, metin)] →
    her biri için (geçerli flagler, atılan geçersiz sayısı). Cevapta eksik kalan cümle varsa hata fırlatır
    (sessizce "flag yok" sayılmaz; yoksa kaçırılan flag'ler eğitime yanlış negatif olarak girer)."""
    kelimeler = [[t[0] for t in tokenize(m)] for _, m in ogeler]
    dolu = [(i, (o, k)) for i, ((o, _), k) in enumerate(zip(ogeler, kelimeler)) if k]
    sonuc: list[tuple[list[dict], int]] = [([], 0)] * len(ogeler)
    if not dolu:
        return sonuc
    veri = llm(TOPLU_ETIKET_SISTEM,
               _ornek_mesajlar() + [{"role": "user", "content": toplu_etiket_promptu([x for _, x in dolu])}],
               TOPLU_ETIKET_SEMASI, model)
    cevaplar = {}
    for c in veri.get("cumleler", []):
        try:
            cevaplar[int(c["no"])] = c.get("flagler", [])
        except (KeyError, TypeError, ValueError):
            continue
    eksik = [n for n in range(1, len(dolu) + 1) if n not in cevaplar]
    if eksik:
        raise ValueError(f"toplu cevapta {len(eksik)} cümle eksik: {eksik[:5]}")
    for n, (i, (_, k)) in enumerate(dolu, 1):
        sonuc[i] = flagleri_dogrula(k, cevaplar[n])
    return sonuc


def sira_etiketle(llm: LLM, model: str, onceki: str | None, metin: str) -> tuple[list[dict], int]:
    """Tek cümle (toplu_etiketle'nin tek öğeli hâli)."""
    return toplu_etiketle(llm, model, [(onceki, metin)])[0]


def kaliplari_oku(yol: Path) -> list[str]:
    if not yol.exists():
        return []
    return [l.strip() for l in yol.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def kufur_ekle(sira: dict, kalip: str) -> None:
    """Müşteri sırasının sonuna hakaret kalıbı ekler ve KUFUR öbeğini kelime numarasıyla işaretler."""
    temiz = kalip.replace("[", "").replace("]", "")
    oncesi = kalip[: kalip.index("[")]
    oz = kalip[kalip.index("[") + 1: kalip.index("]")]
    eski_kelime = len(tokenize(sira["metin"]))
    sira["metin"] = sira["metin"].rstrip() + " " + temiz
    bas = eski_kelime + len(tokenize(oncesi))
    bit = bas + len(tokenize(oz)) - 1
    sira.setdefault("flagler", []).append({"tur": "KUFUR", "bas": bas, "bit": bit, "metin": oz})


def diyalog_uret(llm: LLM, diyalog_modeli: str, etiket_modeli: str, s: dict, kaliplar: list[str],
                 rng: random.Random) -> dict:
    siralar = diyalog_yaz(llm, diyalog_modeli, s)
    # tüm müşteri sıraları tek istekte etiketlenir (diyalog başına 2 istek: yaz + etiketle)
    ogeler, musteri_idx, onceki = [], [], None
    for i, sira in enumerate(siralar):
        sira["flagler"] = []
        if sira["konusmaci"] == "MUSTERI":
            ogeler.append((onceki, sira["metin"]))
            musteri_idx.append(i)
        else:
            onceki = sira["metin"]
    sonuc = tekrarla(lambda: toplu_etiketle(llm, etiket_modeli, ogeler))
    if sonuc is None:
        raise ValueError("etiketleme başarısız")
    gecersiz = 0
    for i, (flagler, g) in zip(musteri_idx, sonuc):
        siralar[i]["flagler"] = flagler
        gecersiz += g

    istenen = set(s["flagler"]) & set(ETIKETLER)
    bulunan = {f["tur"] for x in siralar for f in x["flagler"]}
    kufur_eklendi = False
    if "KUFUR" in istenen and "KUFUR" not in bulunan and kaliplar:
        musteri = [x for x in siralar if x["konusmaci"] == "MUSTERI"]
        sikayetli = [x for x in musteri if any(f["tur"] == "SIKAYET" for f in x["flagler"])]
        kufur_ekle(rng.choice(sikayetli or musteri), rng.choice(kaliplar))
        kufur_eklendi = True
        bulunan.add("KUFUR")

    return {
        "siralar": siralar,
        "eksik_flagler": sorted(istenen - bulunan),
        "beklenmeyen_flagler": sorted(bulunan - istenen),
        "kufur_eklendi": kufur_eklendi,
        "kisisel_veri": any(KISISEL_VERI.search(x["metin"]) for x in siralar),
        "gecersiz_etiket": gecersiz,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adet", type=int, default=20)
    ap.add_argument("--cikti", default="data/raw/diyaloglar.jsonl")
    ap.add_argument("--tohum", type=int, default=42, help="aynı tohum = aynı senaryolar")
    ap.add_argument("--sicaklik", type=float, default=0.8)
    ap.add_argument("--kaliplar", default=str(KOK / "data/sozluk/hakaret_kaliplari.txt"))
    ap.add_argument("--kufur-ekleme-yok", action="store_true", help="hakaret kalıbı eklemeyi kapat")
    ap.add_argument("--tur", help="yalnız bu flag türünü içeren senaryolar (ör. IADE: yeni türe veri eklemek için)")
    ap.add_argument("--giden", action="store_true",
                    help="giden arama: şirket müşteriyi arar (anket, takip, kampanya, hatırlatma…); müşteri açar")
    ap.add_argument("--sikayet-cesitle", action="store_true",
                    help="ek sektörler + şikâyetin anlatılış biçimi (kalıp kelimesiz, sitem, tekrar arama, kıyas…)")
    ap.add_argument("--halk-agzi", action="store_true",
                    help="şiveli, hikâye anlatan, 'dandik' gibi argo sıfatlarla şikâyet eden müşteriler "
                         "(--giden ile birlikte: anket aramasında 'yok, kalmadım' cevapları)")
    ap.add_argument("--onek", default="dlg", help="kayıt kimliği öneki; ayrı dosyaya üretirken çakışmasın (ör. iade)")
    args = ap.parse_args()

    diyalog_modeli = os.getenv("LLM_MODEL", "qwen2.5:7b")
    etiket_modeli = os.getenv("LLM_ETIKET_MODEL", diyalog_modeli)
    llm = openai_llm(args.sicaklik)
    kaliplar = [] if args.kufur_ekleme_yok else kaliplari_oku(Path(args.kaliplar))
    rng = random.Random(args.tohum)

    cikti = Path(args.cikti)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    mevcut = sum(1 for _ in cikti.open(encoding="utf-8")) if cikti.exists() else 0
    def sec() -> dict:
        while True:
            s = giden_senaryo(rng) if args.giden else senaryo_uret(rng, args.sikayet_cesitle)
            if args.halk_agzi:
                s = halk_agzi_yap(s, rng)
            if not args.tur or args.tur in s["flagler"]:
                return s

    for _ in range(mevcut):  # kaldığı yerden devam: aynı senaryoları atla
        sec()

    basarili = hatali = 0
    with cikti.open("a", encoding="utf-8") as f:
        for i in range(mevcut, mevcut + args.adet):
            s = sec()
            t = time.time()
            try:
                sonuc = tekrarla(lambda: diyalog_uret(llm, diyalog_modeli, etiket_modeli, s, kaliplar, rng))
            except GunlukKotaDoldu as e:
                print(f"\nGÜNLÜK KOTA DOLDU ({e}).\n{basarili} diyalog kaydedildi. Yarın AYNI komutu çalıştır, "
                      "kaldığı yerden devam eder.")
                break
            if sonuc is None:
                hatali += 1
                print(f"[{i}] BAŞARISIZ {s['sektor']} / {s['flagler']}")
                continue
            kayit = {"id": f"{args.onek}_{i:05d}", "senaryo": s, "diyalog_modeli": diyalog_modeli,
                     "etiket_modeli": etiket_modeli, **sonuc}
            f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
            f.flush()
            basarili += 1
            notlar = [f"eksik={sonuc['eksik_flagler']}" if sonuc["eksik_flagler"] else "",
                      "küfür eklendi" if sonuc["kufur_eklendi"] else "",
                      "KİŞİSEL VERİ" if sonuc["kisisel_veri"] else ""]
            print(f"[{i}] ok {time.time() - t:4.0f}sn  {s['sektor']} / {s['flagler']}  {' '.join(n for n in notlar if n)}")

    print(f"\nBitti: {basarili} başarılı, {hatali} hatalı → {cikti}")


if __name__ == "__main__":
    main()
