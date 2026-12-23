"""Liste katmanı: bir analizde uygulanan ara/hariç listeleri ve veritabanından yüklenmesi, tür sorguları, tarama."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func, select

from ..db import Cagri, FlagTuruKaydi, ListeIfadesi, Sira
from .eslesme import YERLESIK, bilou_etiketleri, ifade_bul, normal_kelimeler, span_turu
from .ipucu import ipucu_bul, ipucu_coz


@dataclass
class Katman:
    """Bir analizde uygulanan listeler. ara/haric: tür → [ifade (kelime demeti)]; kimde: özel tür → konuşmacı."""
    ara: dict[str, list[tuple[str, ...]]] = field(default_factory=dict)
    haric: dict[str, list[tuple[str, ...]]] = field(default_factory=dict)
    kimde: dict[str, str] = field(default_factory=dict)
    tanim: dict[str, str] = field(default_factory=dict)  # özel tür → anlam tanımı (anlamdan bul, K-031)
    # özel tür → ipucu grupları ("başka, rakip + geç, git": her gruptan en az biri cümlede geçmeli)
    ipucu: dict[str, list[list[tuple[str, ...]]]] = field(default_factory=dict)
    esik: dict[str, float] = field(default_factory=dict)  # özel tür → kendi anlam eşiği (yoksa genel ANLAM_ESIK)
    # esnek eşleşme açık türler (ses tanımanın bir harfini bozduğu kelime; şimdilik yalnız KÜFÜR, canlı ayar
    # kufur_esnek) ve olağan kelimeler (flag modelinin sözlüğü; boşsa esnek eşleşme yapılmaz)
    esnek: set[str] = field(default_factory=set)
    normal: frozenset[str] = frozenset()
    # özel tür → çelişen türler: aynı konuşma sırasında bunlardan biri varsa özel türün flag'i kalkar
    celisen: dict[str, set[str]] = field(default_factory=dict)

    def celiskiyi_kaldir(self, etiketler: list[str], gorunur=lambda e: True) -> tuple[list[str], list[int]]:
        """Çelişen tür kuralı (bir konuşma sırası için): özel türün flag'i, aynı sırada çelişen türlerden birinin
        (görünür) flag'i varsa kaldırılır. Döner: (yeni etiketler, kaldırılan kelime sıraları)."""
        if not self.celisen:
            return etiketler, []
        var = {e.split("-", 1)[1] for e in etiketler if e != "O" and gorunur(e)}
        kalkacak = {t for t, c in self.celisen.items() if t in var and c & var}
        if not kalkacak:
            return etiketler, []
        yeni, kalkan = list(etiketler), []
        for i, e in enumerate(etiketler):
            if e != "O" and e.split("-", 1)[1] in kalkacak:
                yeni[i] = "O"
                kalkan.append(i)
        return yeni, kalkan

    def ipucu_var(self, tur: str, kelimeler: list[str]) -> bool:
        """Anlam flag'i bu cümlede konabilir mi: türün ipucu yoksa her cümle, varsa yalnız her ipucu grubundan
        en az bir kelimenin geçtiği cümle."""
        return not self.ipucu.get(tur) or bool(ipucu_bul(self.ipucu[tur], kelimeler))

    def ipucu_odak(self, tur: str, kelimeler: list[str]) -> list[int]:
        """Cümlede ipucuna uyan kelime sıraları (bütün gruplar uyuyorsa; yoksa boş)."""
        return ipucu_bul(self.ipucu.get(tur, []), kelimeler)

    @property
    def bos(self) -> bool:
        return not (self.ara or self.haric or self.kimde or self.tanim)

    def haric_var(self, tur: str, kelimeler: list[str]) -> bool:
        """Cümlede bu türün hariç ifadesi geçiyor mu (anlamdan bulunan flag de hariç listesine uyar)."""
        return bool(self.haric.get(tur)) and bool(ifade_bul(self.haric[tur], kelimeler))

    def uygula(self, kelimeler: list[str], etiketler: list[str]) -> tuple[list[str], set[int], set[int]]:
        """(yeni etiketler, listeden eklenen kelime sıraları, hariç tutulup etiketi kalkan kelime sıraları).
        Önce hariç tutma (modelin flag'i de kalkar), sonra ekleme (yalnız etiketsiz kelimelere)."""
        et, eklenen, kalkan = list(etiketler), set(), set()
        for tur, ifadeler in self.haric.items():
            for bas, bit, _ in ifade_bul(ifadeler, kelimeler):
                # ifadeye değen o türden öbeğin tamamı kalkar (BILOU bozulmasın)
                for i in range(bas, bit + 1):
                    if span_turu(et[i]) != tur:
                        continue
                    sol, sag = i, i
                    while sol > 0 and et[sol][0] in "IL" and span_turu(et[sol - 1]) == tur:
                        sol -= 1
                    while sag + 1 < len(et) and et[sag][0] in "BI" and span_turu(et[sag + 1]) == tur:
                        sag += 1
                    for j in range(sol, sag + 1):
                        et[j] = "O"
                        kalkan.add(j)
        for tur, ifadeler in self.ara.items():
            haric_ifadeler = self.haric.get(tur, [])
            esnek = self.normal if tur in self.esnek and self.normal else None
            for bas, bit, _ in ifade_bul(ifadeler, kelimeler, esnek):
                if any(et[i] != "O" for i in range(bas, bit + 1)):
                    continue
                if haric_ifadeler and any(b <= bit and s >= bas for b, s, _ in ifade_bul(haric_ifadeler, kelimeler)):
                    continue
                et[bas:bit + 1] = bilou_etiketleri(bas, bit, tur)
                eklenen.update(range(bas, bit + 1))
        return et, eklenen, kalkan - eklenen



def esnek_ayarla(k: Katman, ayarlar) -> Katman:
    """Canlı ayar kufur_esnek açıksa KÜFÜR listesinde esnek eşleşmeyi açar (olağan kelimeler: ilk flag modelinin
    tokenizer.json'u; bulunamazsa esnek eşleşme yapılmaz)."""
    if getattr(ayarlar, "kufur_esnek", False):
        from pathlib import Path

        ilk = Path(str(ayarlar.flag_model_dir).split("+")[0])
        k.normal = normal_kelimeler(str(ilk / "tokenizer.json"))
        k.esnek = {"KUFUR"} if k.normal else set()
    return k


def celisen_coz(metin: str | None) -> list[str]:
    """"SIKAYET,KUFUR" → ["SIKAYET", "KUFUR"]."""
    return [x for x in (metin or "").split(",") if x]


def katman_yukle(oturum_fabrikasi) -> Katman:
    """Veritabanındaki etkin listeler (her analizde okunur: değişiklik hemen geçerli)."""
    k = Katman()
    with oturum_fabrikasi() as s:
        ozel = {t.kod: t for t in s.scalars(select(FlagTuruKaydi))}
        k.kimde = {kod: t.kimde for kod, t in ozel.items() if t.aktif}
        k.tanim = {kod: t.tanim.strip() for kod, t in ozel.items() if t.aktif and (t.tanim or "").strip()}
        k.ipucu = {kod: ipucu_coz(ozel[kod].ipucu) for kod in k.tanim if ipucu_coz(ozel[kod].ipucu)}
        k.esik = {kod: ozel[kod].anlam_esik for kod in k.tanim if ozel[kod].anlam_esik is not None}
        k.celisen = {kod: set(celisen_coz(t.celisen)) for kod, t in ozel.items() if t.aktif and celisen_coz(t.celisen)}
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
                        "yerlesik": False, "aktif": t.aktif, "tanim": t.tanim, "ipucu": t.ipucu,
                        "anlam_esik": t.anlam_esik, "celisen": celisen_coz(t.celisen),
                        "ara": sayi.get((t.kod, "ara"), 0), "haric": sayi.get((t.kod, "haric"), 0)})
    return out


def aranir(kimde: str, konusmaci: str) -> bool:
    """tur_kurallari.aranan_turler ile aynı kural: anons hiç, temsilci yalnız TEMSILCI/HEPSI türlerinde, diğerleri MUSTERI/HEPSI."""
    if konusmaci == "SISTEM":
        return False
    return kimde in ("TEMSILCI", "HEPSI") if konusmaci == "TEMSILCI" else kimde != "TEMSILCI"


def tur_kimde(oturum_fabrikasi, tur: str) -> str | None:
    if tur in YERLESIK:
        return YERLESIK[tur]["kimde"]
    with oturum_fabrikasi() as s:
        t = s.get(FlagTuruKaydi, tur)
        return t.kimde if t else None


def tara(oturum_fabrikasi, kimde: str, ifadeler: list[tuple[str, ...]], en_cok_cagri: int = 1000,
         ornek: int = 0) -> dict:
    """İfadeler kayıtlı metinlerde (son en_cok_cagri bitmiş çağrı, türün arandığı konuşmacılarda) kaç yerde ve kaç
    çağrıda geçiyor. Etiketlere bakmaz: "liste eklense nerelerde eşleşir" önizlemesidir (model o kelimeye zaten flag
    vermişse liste orada flag eklemez). ornek > 0 ise ilk eşleşmelerden örnek cümleler (eşleşen parça ayrı)."""
    from sqlalchemy import select

    sayi, cagrilar, ornekler = [0] * len(ifadeler), [set() for _ in ifadeler], []
    with oturum_fabrikasi() as s:
        son = (select(Cagri.id).where(Cagri.durum == "bitti").order_by(Cagri.olusturma.desc())
               .limit(en_cok_cagri).subquery())
        taranan = s.scalar(select(func.count()).select_from(son))
        q = (select(Sira.cagri_id, Cagri.dosya_adi, Sira.konusmaci, Sira.kelimeler)
             .join(Cagri, Cagri.id == Sira.cagri_id).where(Sira.cagri_id.in_(select(son.c.id)))
             .order_by(Cagri.olusturma.desc(), Sira.no))
        for cagri_id, dosya, konusmaci, kelimeler in s.execute(q):
            if not aranir(kimde, konusmaci) or not kelimeler:
                continue
            metinler = [k["metin"] for k in kelimeler]
            for bas, bit, j in ifade_bul(ifadeler, metinler):
                sayi[j] += 1
                cagrilar[j].add(cagri_id)
                if len(ornekler) < ornek:
                    sol = max(0, bas - 8)
                    ornekler.append({"cagri_id": cagri_id, "dosya": dosya, "konusmaci": konusmaci,
                                     "saniye": kelimeler[bas].get("bas"), "once": " ".join(metinler[sol:bas]),
                                     "eslesen": " ".join(metinler[bas:bit + 1]),
                                     "sonra": " ".join(metinler[bit + 1:bit + 9]), "bas_kesik": sol > 0})
    return {"taranan_cagri": taranan, "eslesme": sayi, "cagri": [len(c) for c in cagrilar], "ornekler": ornekler}
