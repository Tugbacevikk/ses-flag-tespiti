"""Etiketli BILOU verisine K-037 (v8) kuralını uygular: bekleyen / yapılmamış iade-iptal artık ŞİKAYET değil.

Eski kural: "iadenin yapılmadığına sitem → ŞİKAYET". Yeni kural (prompts.py, K-037): talep IADE/IPTAL, sitem ŞİKAYET.
Eski veride iade/iptal sözü geçen ŞİKAYET öbekleri, YALNIZ müşterinin kendi talebi kesin görünüyorsa çevrilir
(17.12 ikinci sürüm: ilk sürüm firmanın iptal ettiği seferi, "iade ile uğraşmak istemiyorum" gibi cümleleri ve
öbeğin başındaki bütün şikâyeti de çeviriyordu):

  - Talep, müşterinin İSİM öbeğiyse ("iadem", "iade talebim", "iptal başvurum", "iptal isteğimi"): yalnız o isim
    öbeği IADE/IPTAL olur, öncesi ve sonrası ŞİKAYET kalır ("İletişim numaraları yok , | iademi | yapmıyorlar").
  - Talebi FİRMANIN YAPMADIĞI fiilde söyleniyorsa (2. çoğul olumsuz ya da edilgen olumsuz: "iade etmediniz",
    "iade edilmedi", "iptal yapılmadı", "hattımı kapatmadınız", "geri ödemediniz", "iadesi yapılmazsa"): öbeğin tamamı
    IADE/IPTAL.
  - Başka her şey ŞİKAYET kalır: firmanın kendi iptali ("sefer iptal edildi"), müşterinin yaptığı ("iade ettim"),
    süreç şikâyeti ("iade süreciyle uğraşmaktan bıktım"), kural/ücret şikâyeti ("iptal ücreti yüksek").

Yalnız EĞİTİM dosyalarına uygulayın; değerlendirme setlerinin çevrilmiş kopyası AYRI dosya olur (asıl altın kalır).
--ornek ile değişen öbekler önce/sonra yazılır (gerçek çağrıdan gelen dosyada --ornek kullanmayın).

    python src/kural_v8_duzelt.py data/bilou/a.jsonl data/bilou/b.jsonl --ornek 15   # → a_v8.jsonl, b_v8.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from toparla import _bilou  # noqa: E402

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
# talep adı + 1. tekil iyelik: talebim(e/i), başvurum(u/a), isteğim(i/e). "işlem/kayıt" alınmaz: "iptal işlemim
# sırasında sorun yaşadım" süreç şikâyetidir, "iade işlemi" 3. kişi (17.12 ikinci deneme örnekleri)
_TALEP_1T = re.compile(r"^(talebim|basvurum|istegim)")
_TUR_1T = re.compile(r"^(iadem|iptalim|feshim)")  # "iademi", "iademin" (ama "iadesi" değil)
# firmanın yapmadığı: 2. çoğul olumsuz ("etmediniz", "yapmıyorsunuz") ya da edilgen olumsuz ("edilmedi", "yapılmazsa")
_YAPMADINIZ = re.compile(r"^(et|yap|gerceklestir|kapat|sonlandir|feshet|bitir|ode|yatir|ver|gonder|aktar|yolla)"
                         r"m[eaiu](d|y|z|m)\w*(niz|nuz)$")  # "etmediniz", "etmiyorsunuz"; "etmeniz" değil
_YAPILMADI = re.compile(r"^(ed|yap|gerceklestir|kapat|sonlandir|feshed|bitir|ode|yatir|ver|gonder|aktar|yolla)"
                        r"(il|ul|n)m[ea](d|z|m|y)")  # "edilmedi", "yapılmazsa", "edilmemiş"; "edilmesini" değil
IPTAL_FIIL = ("kapat", "sonlandir", "feshe", "feshed", "bitir")
GERI_FIIL = ("ode", "yatir", "ver", "gonder", "aktar", "yolla")


def _k(x: str) -> str:
    return x.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:'\"’…-").translate(_KATLA)


def _firma_yapmadi(w: str) -> bool:
    return bool(_YAPMADINIZ.match(w) or _YAPILMADI.match(w))


def _cevir(k: list[str]) -> tuple[str, str, int, int] | None:
    """("isim"|"fiil", tür, talep başı, talep sonu) ya da None (ŞİKAYET kalır)."""
    for i, w in enumerate(k):
        tur = "IADE" if w.startswith("iade") else "IPTAL" if w.startswith(("iptal", "fesih")) else None
        if tur:
            # isim öbeği: "iadem" / "iade talebim" / "iptal isteğimi"
            if i + 1 < len(k) and _TALEP_1T.match(k[i + 1]):
                return "isim", tur, i, i + 1
            if _TUR_1T.match(w):
                return "isim", tur, i, i
            # fiil: "iade etmediniz", "iade edilmedi", "iadesi yapılmazsa"
            if i + 1 < len(k) and _firma_yapmadi(k[i + 1]):
                return "fiil", tur, i, i + 1
            continue
        if w.startswith(IPTAL_FIIL) and _firma_yapmadi(w):  # "hattımı kapatmadınız", "üyeliğim sonlandırılmadı"
            return "fiil", "IPTAL", i, i
        if w == "geri" and i + 1 < len(k) and k[i + 1].startswith(GERI_FIIL) and _firma_yapmadi(k[i + 1]):
            return "fiil", "IADE", i, i + 1  # "geri ödemediniz", "geri yatırılmadı"
    return None


def duzelt(satir: dict) -> tuple[dict, Counter]:
    kel, et = satir["tokenler"], satir["etiketler"]
    spanlar, say = bilou_to_spans(kel, et), Counter()
    yeni = []
    for s in spanlar:
        if s["tur"] != "SIKAYET":
            yeni.append(s)
            continue
        c = _cevir([_k(x) for x in kel[s["bas"]: s["bit"] + 1]])
        if c is None:
            yeni.append(s)
            continue
        bicim, tur, i, j = c
        if bicim == "fiil":
            yeni.append({**s, "tur": tur})
            say[f"tamami {tur}"] += 1
            continue
        bas, bit = s["bas"] + i, s["bas"] + j
        if bas > s["bas"]:
            yeni.append({**s, "bit": bas - 1})
        yeni.append({**s, "bas": bas, "bit": bit, "tur": tur})
        if bit < s["bit"]:
            yeni.append({**s, "bas": bit + 1})
        say[f"ayrildi {tur}"] += 1
    if not say:
        return satir, say
    return {**satir, "etiketler": _bilou(len(kel), yeni)}, say


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dosyalar", nargs="+", type=Path)
    ap.add_argument("--ornek", type=int, default=0, help="her dosyadan bu kadar değişen öbeği önce/sonra yaz")
    ap.add_argument("--kuru", action="store_true", help="dosya yazma, yalnız say")
    a = ap.parse_args()
    for yol in a.dosyalar:
        cikti, toplam, ornek = yol.with_name(yol.stem + "_v8.jsonl"), Counter(), []
        satirlar = [json.loads(x) for x in yol.read_text(encoding="utf-8").splitlines() if x.strip()]
        sonuc = []
        for s in satirlar:
            yeni, n = duzelt(s)
            toplam += n
            sonuc.append(yeni)
            if n and len(ornek) < a.ornek:
                ornek.append((s, yeni))
        if not a.kuru:
            cikti.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in sonuc), encoding="utf-8")
        print(f"{yol.name}: {len(satirlar)} satır, {sum(toplam.values())} öbek değişti "
              f"({', '.join(f'{k} {v}' for k, v in sorted(toplam.items())) or '-'})"
              + ("" if a.kuru else f" → {cikti.name}"))
        for once, sonra in ornek:
            yaz = lambda x: " ".join(f"{t}/{e}" if e != "O" else t for t, e in zip(x["tokenler"], x["etiketler"]))  # noqa: E731
            print(f"  önce : {yaz(once)}\n  sonra: {yaz(sonra)}")


if __name__ == "__main__":
    main()
