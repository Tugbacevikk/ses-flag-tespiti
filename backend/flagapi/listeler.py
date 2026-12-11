"""Arayüzden yönetilen kelime listeleri ve şirkete özel flag türleri (yeniden eğitim GEREKMEZ).

Model yerinde kalır; liste onun üstünde ayrı bir katmandır ve her analizde veritabanından okunur (backend'i yeniden
başlatmak gerekmez):

  ara    : ifade geçerse o türde flag EKLENİR — yalnız modelin hiç flag vermediği kelimelere (modelin kararı
           değişmez). Kelimeler "kaynak": "liste", flag model_surumu "liste" alır; arayüzde "· liste" görünür.
  haric  : ifade geçerse o türdeki flag KALDIRILIR (modelden, küfür sözlüğünden ya da listeden gelmiş olsun).
           Ör. şirketin ürün adı küfür sanılıyorsa. Kaldırılan etiket kelimede "liste_haric" olarak saklanır.

Türler: yerleşik dört tür (ŞİKAYET, İPTAL, KÜFÜR, İADE — modelden) + şirketin tanımladığı özel türler (yalnız
listeden; ör. "Rakip firma"). Özel türün "kimde" alanı hangi konuşmacıda aranacağını söyler.

Eşleşme (Türkçe ekler için): metin küçük harfe çevrilir, Türkçe harfler katlanır (ç→c, ğ→g, ı→i …), noktalama
atılır. İfadenin 4 harf ve uzun her kelimesi ekli hâliyle de eşleşir ("kampanya" → "kampanyanız"); daha kısa
kelimeler tam eşleşir ("var" → yalnız "var"). Çok kelimeli ifadede kelimeler art arda gelmelidir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select

from .db import FlagTuruKaydi, ListeIfadesi

YERLESIK = {
    "SIKAYET": {"ad": "Şikâyet", "kisa": "ŞİK", "kimde": "MUSTERI"},
    "IPTAL": {"ad": "İptal", "kisa": "İPT", "kimde": "MUSTERI"},
    "KUFUR": {"ad": "Küfür", "kisa": "KÜF", "kimde": "HEPSI"},
    "IADE": {"ad": "İade", "kisa": "İAD", "kimde": "MUSTERI"},
}
KIMDE = ("MUSTERI", "TEMSILCI", "HEPSI")
TIPLER = ("ara", "haric")
EK_ALAN_EN_AZ = 4  # bu uzunluk ve üstündeki kelimeler ekli hâliyle de eşleşir
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_NOKTALAMA = ".,!?;:'\"()[]…-–—"


def katla(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA)


def ifade_normal(ifade: str) -> str:
    """Saklanan biçim: katlanmış, noktalamasız, tek boşluklu."""
    return " ".join(w.strip(_NOKTALAMA) for w in katla(ifade).split() if w.strip(_NOKTALAMA))


def tur_kodu(ad: str) -> str:
    """"Rakip firma" → "RAKIP_FIRMA" (en çok 16 karakter; BILOU etiketinde "B-RAKIP_FIRMA")."""
    kod = re.sub(r"[^A-Z0-9]+", "_", katla(ad).upper()).strip("_")[:16].strip("_")
    if not kod or not kod[0].isalpha():
        kod = ("T_" + kod)[:16]
    return kod


def _kelime_eslesir(kalip: str, kelime: str) -> bool:
    return kelime == kalip or (len(kalip) >= EK_ALAN_EN_AZ and kelime.startswith(kalip))


def ifade_bul(ifadeler: list[tuple[str, ...]], kelimeler: list[str]) -> list[tuple[int, int, int]]:
    """Kelimelerde geçen ifadeler: [(bas, bit, ifade sırası)] (iki uç dahil, çakışmasız, soldan sağa; aynı yerde
    başlayan ifadelerden en uzunu)."""
    k = [katla(x).strip(_NOKTALAMA) for x in kelimeler]
    sirali = sorted(range(len(ifadeler)), key=lambda j: -len(ifadeler[j]))
    sonuc, i = [], 0
    while i < len(k):
        bulunan = next((j for j in sirali if ifadeler[j] and i + len(ifadeler[j]) <= len(k)
                        and all(_kelime_eslesir(p, k[i + n]) for n, p in enumerate(ifadeler[j]))), None)
        if bulunan is None:
            i += 1
            continue
        bit = i + len(ifadeler[bulunan]) - 1
        sonuc.append((i, bit, bulunan))
        i = bit + 1
    return sonuc


def _bilou(bas: int, bit: int, tur: str) -> list[str]:
    if bas == bit:
        return [f"U-{tur}"]
    return [f"B-{tur}"] + [f"I-{tur}"] * (bit - bas - 1) + [f"L-{tur}"]


def _span_tur(et: str) -> str | None:
    return et.split("-", 1)[1] if et != "O" and "-" in et else None


@dataclass
class Katman:
    """Bir analizde uygulanan listeler. ara/haric: tür → [ifade (kelime demeti)]; kimde: özel tür → konuşmacı."""
    ara: dict[str, list[tuple[str, ...]]] = field(default_factory=dict)
    haric: dict[str, list[tuple[str, ...]]] = field(default_factory=dict)
    kimde: dict[str, str] = field(default_factory=dict)

    @property
    def bos(self) -> bool:
        return not (self.ara or self.haric or self.kimde)

    def uygula(self, kelimeler: list[str], etiketler: list[str]) -> tuple[list[str], set[int], set[int]]:
        """(yeni etiketler, listeden eklenen kelime sıraları, hariç tutulup etiketi kalkan kelime sıraları).
        Önce hariç tutma (modelin flag'i de kalkar), sonra ekleme (yalnız etiketsiz kelimelere)."""
        et, eklenen, kalkan = list(etiketler), set(), set()
        for tur, ifadeler in self.haric.items():
            for bas, bit, _ in ifade_bul(ifadeler, kelimeler):
                # ifadeye değen o türden öbeğin tamamı kalkar (BILOU bozulmasın)
                for i in range(bas, bit + 1):
                    if _span_tur(et[i]) != tur:
                        continue
                    sol, sag = i, i
                    while sol > 0 and et[sol][0] in "IL" and _span_tur(et[sol - 1]) == tur:
                        sol -= 1
                    while sag + 1 < len(et) and et[sag][0] in "BI" and _span_tur(et[sag + 1]) == tur:
                        sag += 1
                    for j in range(sol, sag + 1):
                        et[j] = "O"
                        kalkan.add(j)
        for tur, ifadeler in self.ara.items():
            haric_ifadeler = self.haric.get(tur, [])
            for bas, bit, _ in ifade_bul(ifadeler, kelimeler):
                if any(et[i] != "O" for i in range(bas, bit + 1)):
                    continue
                if haric_ifadeler and any(b <= bit and s >= bas for b, s, _ in ifade_bul(haric_ifadeler, kelimeler)):
                    continue
                et[bas:bit + 1] = _bilou(bas, bit, tur)
                eklenen.update(range(bas, bit + 1))
        return et, eklenen, kalkan - eklenen


def katman_yukle(oturum_fabrikasi) -> Katman:
    """Veritabanındaki etkin listeler (her analizde okunur: değişiklik hemen geçerli)."""
    k = Katman()
    with oturum_fabrikasi() as s:
        ozel = {t.kod: t for t in s.scalars(select(FlagTuruKaydi))}
        k.kimde = {kod: t.kimde for kod, t in ozel.items() if t.aktif}
        gecerli = set(YERLESIK) | set(k.kimde)
        for x in s.scalars(select(ListeIfadesi)):
            if x.tur not in gecerli:
                continue
            hedef = k.ara if x.tip == "ara" else k.haric
            hedef.setdefault(x.tur, []).append(tuple(x.ifade.split()))
    return k


def tur_listesi(oturum_fabrikasi) -> list[dict]:
    """Arayüz için bütün türler (yerleşik önce) ve ifade sayıları."""
    with oturum_fabrikasi() as s:
        sayi: dict[tuple[str, str], int] = {}
        for x in s.scalars(select(ListeIfadesi)):
            sayi[(x.tur, x.tip)] = sayi.get((x.tur, x.tip), 0) + 1
        out = [{"kod": kod, **b, "renk": None, "yerlesik": True, "aktif": True,
                "ara": sayi.get((kod, "ara"), 0), "haric": sayi.get((kod, "haric"), 0)} for kod, b in YERLESIK.items()]
        for t in s.scalars(select(FlagTuruKaydi).order_by(FlagTuruKaydi.olusturma)):
            out.append({"kod": t.kod, "ad": t.ad, "kisa": t.ad[:3].upper(), "kimde": t.kimde, "renk": t.renk,
                        "yerlesik": False, "aktif": t.aktif,
                        "ara": sayi.get((t.kod, "ara"), 0), "haric": sayi.get((t.kod, "haric"), 0)})
    return out
