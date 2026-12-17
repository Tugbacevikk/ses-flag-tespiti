"""Etiketli BILOU verisine K-037 (v8) kuralını uygular: bekleyen / yapılmamış iade-iptal artık ŞİKAYET değil.

Eski kural: "iadenin yapılmadığına sitem → ŞİKAYET". Yeni kural (prompts.py, K-037): talep IADE/IPTAL, sitem ŞİKAYET.
Eski veride iade/iptal sözü geçen ŞİKAYET öbekleri kelimeye bakılarak çevrilir:

  - Talep öbeğin başında bir İSİM öbeğiyse ("iade talebim", "iadem", "iptal başvurum") ve arkasında sitem varsa
    ayrılır: "iade talebim hala sonuçlanmadı" → "iade talebim" IADE + "hala sonuçlanmadı" ŞİKAYET.
  - Talep fiildeyse ya da ayrılamıyorsa öbeğin tamamı IADE/IPTAL olur: "param hala iade edilmedi" → IADE.
  - "kapat" yalnız hat/abonelik/üyelik/hesap/sözleşme ile birlikte iptal sayılır ("modem kapanıyor" ŞİKAYET kalır).

Kelimeyle yapıldığı için kaba bir dönüştürmedir: çıktıdaki sayıları ve --ornek ile örnekleri kontrol edin.
Yalnız EĞİTİM dosyalarına uygulayın; değerlendirme setlerini (test2, doğrulama) çevirmek ölçümü değiştirir, ayrı
sütun olarak ölçün (--ornek ile hangi cümlelerin değiştiği görülür; gerçek çağrıdan gelen dosyada --ornek kullanmayın).

    python src/kural_v8_duzelt.py data/bilou/a.jsonl data/bilou/b.jsonl --ornek 15   # → a_v8.jsonl, b_v8.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_to_spans  # noqa: E402
from toparla import _bilou, bitisikleri_birlestir  # noqa: E402

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
TALEP_ADI = ("talep", "taleb", "basvur", "kayd", "kayit", "islem", "istek", "isteg", "surec", "dosya")
FIIL_ARDI = ("ed", "et", "ol", "yap", "yaptir", "yapil", "ettir")
KAPAT_NESNE = ("hat", "abone", "uyel", "hesab", "hesap", "sozles", "paket", "polic", "kart")
GERI_FIIL = ("ode", "yat", "gonder", "al", "ver", "yolla", "aktar", "yukle")
# iade/iptal'in kendisi değil, kuralı ya da ücreti şikâyet ediliyor ("iade politikanız berbat", "iptal ücreti yüksek"):
# ŞİKAYET kalır
KURAL_ADI = ("politik", "sart", "kosul", "ucret", "bedel", "ceza", "prosedur", "sistem", "sayfa", "buton", "link",
             "kural", "suresi")


def _k(x: str) -> str:
    return x.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:'\"’…-").translate(_KATLA)


def _tur_ve_yer(k: list[str]) -> tuple[str, int] | None:
    """Öbekte iade/iptal sözünün türü ve ilk geçtiği yer (yoksa None)."""
    for i, w in enumerate(k):
        if w.startswith("iade") or (w == "geri" and i + 1 < len(k) and k[i + 1].startswith(GERI_FIIL)):
            return "IADE", i
        if w.startswith(("iptal", "fesih", "feshe", "sonlandir")):
            return "IPTAL", i
        if w.startswith("kapat") and i > 0 and k[i - 1].startswith(KAPAT_NESNE):
            return "IPTAL", i - 1
    return None


def duzelt(satir: dict) -> tuple[dict, Counter]:
    kel, et = satir["tokenler"], satir["etiketler"]
    spanlar, say = bilou_to_spans(kel, et), Counter()
    yeni = []
    for s in spanlar:
        if s["tur"] != "SIKAYET":
            yeni.append(s)
            continue
        k = [_k(x) for x in kel[s["bas"]: s["bit"] + 1]]
        bul = _tur_ve_yer(k)
        if bul is None:
            yeni.append(s)
            continue
        tur, i = bul
        if i + 1 < len(k) and k[i + 1].startswith(KURAL_ADI):
            yeni.append(s)
            say["kural/ücret şikâyeti, kaldı"] += 1
            continue
        son = i
        isim = k[i].startswith(("iade", "iptal", "fesih"))
        if k[i].startswith(("iade", "iptal", "fesih")) and i + 1 < len(k) and k[i + 1].startswith(TALEP_ADI):
            son = i + 1  # "iade talebim", "iptal başvurum"
        fiil = son + 1 < len(k) and k[son + 1].startswith(FIIL_ARDI) and son == i
        if isim and not fiil and son + 1 < len(k):
            # isim öbeği + sitem: ayır (öbeğin başından talep sözüne kadar talep sayılır: "geçen seferki iadem")
            yeni.append({**s, "bit": s["bas"] + son, "tur": tur})
            yeni.append({**s, "bas": s["bas"] + son + 1, "tur": "SIKAYET"})
            say[f"ayrildi {tur}+SIKAYET"] += 1
        else:
            yeni.append({**s, "tur": tur})
            say[f"tamami {tur}"] += 1
    if not any(not x.startswith("kural") for x in say):
        return satir, say
    return {**satir, "etiketler": bitisikleri_birlestir(kel, _bilou(len(kel), yeni))}, say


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
