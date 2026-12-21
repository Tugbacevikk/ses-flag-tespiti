"""Model çıktısını toparlama (çıkarım sonrası, eğitimi etkilemez).

Ölçümde görülen iki kusur için:
  1) Bölünme: aynı flag iki parça çıkıyor. Aynı türden iki öbek bitişikse ya da arada yalnız dolgu kelimesi
     varsa tek öbek yapılır (bitisikleri_birlestir; eğitim etiketlerine de aynı kural uygulanır).
  2) Kırıntı: tek başına anlamsız tek kelimelik öbekler («bu», «zaten», «işe», «geri», «sizden»). Tek kelimelik
     ŞİKAYET/İPTAL/İADE öbeği, kendi başına flag olabilen kelimelerden (TEK_KELIME: «rezalet», «olmadı», «kapatın»…)
     değilse atılır (10.12 test2 çözümlemesi: tek kelimelik yanlış alarmların hiçbiri gerçek değildi).
     KÜFÜR'e dokunulmaz (tek kelimelik hakaret gerçektir).
"""
from __future__ import annotations

from .bilou import bilou_to_spans

DOLGU = set("""
bu şu o bunu şunu onu bunlar şunlar ben sen biz siz onlar beni seni bizi sizi
ve ile ama fakat ancak ki de da mi mı mu mü ya yani zaten artık hala hâlâ bile hem daha en çok az
olsa olur oldu olan olarak gibi için diye kadar sonra önce şimdi hemen derhal acil lütfen
evet hayır yok var tamam peki efendim bir iki her hiç şey falan filan
""".split())


# tek başına flag olabilen kelimeler (sade biçim, şapkasız): kısa olumsuz cevap, kötüleme, kısa iptal/iade emri
TEK_KELIME = set("""
rezalet berbat rezil felaket skandal olmadı olmuyor çözülmedi giderilmedi kalmadım değilim bozuk çalışmıyor
yok hayır gelmedi yatmadı çekmiyor dandik çürük kalitesiz kapatın kapatsın iptal kapatıyorum vazgeçtim
iade iadesini bıktım bıkmıştım yeter usandım
""".split())


def _sade(kelime: str) -> str:
    return kelime.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:'\"’…-")


def _bilou(n: int, spanlar: list[dict]) -> list[str]:
    et = ["O"] * n
    for s in spanlar:
        b, e, t = s["bas"], s["bit"], s["tur"]
        if b == e:
            et[b] = f"U-{t}"
        else:
            et[b], et[e] = f"B-{t}", f"L-{t}"
            for i in range(b + 1, e):
                et[i] = f"I-{t}"
    return et


def _bosluk_uygun(kelimeler: list[str], bas: int, bit: int, bosluk: int) -> bool:
    """bas..bit (dahil) arası yalnız noktalama ya da dolgu kelimesi mi ve en çok `bosluk` kelime mi?"""
    ara = [k for k in kelimeler[bas: bit + 1] if any(ch.isalnum() for ch in k)]
    return len(ara) <= bosluk and all(_sade(k) in DOLGU for k in ara)


def bitisikleri_birlestir(kelimeler: list[str], etiketler: list[str], bosluk: int = 2) -> list[str]:
    """Kural v2 «art arda aynı tür cümlecikler tek öbek»: aynı türden iki öbeğin arasında yalnız noktalama ya da
    dolgu kelimesi ("ve", "artık", "zaten"; en çok `bosluk` kelime) varsa birleştirir. Talep/soru gibi gerçek
    kelimeler araya girerse öbekler ayrı kalır. Hem eğitim etiketlerine (donustur.py) hem model çıktısına uygulanır,
    böylece ikisi aynı kurala uyar."""
    spanlar = sorted(bilou_to_spans(kelimeler, etiketler), key=lambda s: s["bas"])
    birlesik: list[dict] = []
    for s in spanlar:
        o = birlesik[-1] if birlesik else None
        if o and o["tur"] == s["tur"] and _bosluk_uygun(kelimeler, o["bit"] + 1, s["bas"] - 1, bosluk):
            o["bit"] = max(o["bit"], s["bit"])
        else:
            birlesik.append(dict(s))
    return _bilou(len(kelimeler), birlesik)


def toparla(kelimeler: list[str], etiketler: list[str], bosluk: int = 2) -> list[str]:
    birlesik = bilou_to_spans(kelimeler, bitisikleri_birlestir(kelimeler, etiketler, bosluk))
    kalan = [s for s in birlesik
             if not (s["bas"] == s["bit"] and s["tur"] != "KUFUR"
                     and _sade(kelimeler[s["bas"]]).replace("â", "a") not in TEK_KELIME)]
    return _bilou(len(kelimeler), kalan)
