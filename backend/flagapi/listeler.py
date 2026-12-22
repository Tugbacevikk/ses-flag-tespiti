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

from sqlalchemy import delete, func, select

from .db import Cagri, FlagTuruKaydi, ListeIfadesi, Sira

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


# ---------------------------------------------------------------- esnek eşleşme (ses tanımanın bozduğu kelime)
ESNEK_EN_AZ = 5  # yalnız bu uzunluk ve üstündeki tek kelimelik ifadelerde 1 harf farkına izin verilir


def _bir_fark(a: str, b: str) -> bool:
    """a ile b arasında en çok bir düzenleme var mı (harf ekleme, silme, değiştirme ya da yan yana iki harfin yer
    değiştirmesi)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        fark = [i for i in range(la) if a[i] != b[i]]
        return len(fark) == 1 or (len(fark) == 2 and fark[1] == fark[0] + 1
                                  and a[fark[0]] == b[fark[1]] and a[fark[1]] == b[fark[0]])
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def esnek_eslesir(kalip: str, kelime: str, normal: frozenset[str], kaliplar: tuple[str, ...] = ()) -> bool:
    """Ses tanımanın bir harfini bozduğu kelime ("sktir", "siktiğ" → "siktir"). Tam/ekli eşleşmeyen kelimeler için.
    Kurallar (yanlış alarmı sınırlamak için):
      - kalıp en az ESNEK_EN_AZ harf, ilk harf aynı;
      - kelimenin başı kalıptan tek harfle ya da yan yana iki harfin yer değiştirmesiyle farklı (kalanı ek sayılır:
        "siktiğimin"); harf düşmesi/eklenmesi yalnız eksiz kelimede ("sktir", "orspu"; "pisikolog" → "pislik" olmaz);
      - kelime kalıbın yarım kalmış hâli değil ("sıktı" → "siktir" değil);
      - kelime bilinen olağan bir kelimeyle başlamıyor (normal: flag modelinin sözlüğündeki bütün kelimeler, 4+ harf,
        katlanmış; "iptal" → "aptal", "şekerim" → "sikerim" olmaz). kaliplar: aynı listenin kalıpları (sözlükteki
        küfürler olağan kelime sayılmaz)."""
    if len(kalip) < ESNEK_EN_AZ or not kelime or kelime[0] != kalip[0] or len(kelime) < len(kalip) - 1:
        return False
    if kalip.startswith(kelime):
        return False
    n = len(kalip)
    degisik = len(kelime) >= n and _bir_fark(kelime[:n], kalip)  # bir harf değişmiş/yer değişmiş; kalanı ek olabilir
    eksik_fazla = len(kelime) in (n - 1, n + 1) and _bir_fark(kelime, kalip)  # harf düşmüş/eklenmiş: ek yokken
    if not (degisik or eksik_fazla):
        return False
    for n in range(4, len(kelime) + 1):
        bas = kelime[:n]
        if bas in normal and not any(_kelime_eslesir(k, bas) for k in kaliplar):
            return False
    return True


_NORMAL_ONBELLEK: dict[str, frozenset[str]] = {}


def normal_kelimeler(tokenizer_yolu: str) -> frozenset[str]:
    """Flag modelinin sözlüğündeki bütün kelimeler (WordPiece: "##" ile başlamayan, yalnız harf, 4+ harf), katlanmış.
    Olağan Türkçe kelimelerin yaklaşık listesi; esnek eşleşmede yanlış alarmı keser. Dosya yoksa boş küme."""
    if tokenizer_yolu not in _NORMAL_ONBELLEK:
        import json
        from pathlib import Path

        kume: set[str] = set()
        try:
            v = json.loads(Path(tokenizer_yolu).read_text(encoding="utf-8"))["model"]["vocab"]
            ogeler = v.keys() if isinstance(v, dict) else (x[0] for x in v)
            kume = {katla(w) for w in ogeler if len(w) >= 4 and w.isalpha()}
        except (OSError, KeyError, ValueError):
            pass
        _NORMAL_ONBELLEK[tokenizer_yolu] = frozenset(kume)
    return _NORMAL_ONBELLEK[tokenizer_yolu]


def ifade_bul(ifadeler: list[tuple[str, ...]], kelimeler: list[str],
              normal: frozenset[str] | None = None) -> list[tuple[int, int, int]]:
    """Kelimelerde geçen ifadeler: [(bas, bit, ifade sırası)] (iki uç dahil, çakışmasız, soldan sağa; aynı yerde
    başlayan ifadelerden en uzunu). normal verilirse tek kelimelik ifadeler bir harf farkla da eşleşir
    (esnek_eslesir; önce tam eşleşme denenir)."""
    k = [katla(x).strip(_NOKTALAMA) for x in kelimeler]
    sirali = sorted(range(len(ifadeler)), key=lambda j: -len(ifadeler[j]))
    tekler = tuple(f[0] for f in ifadeler if len(f) == 1)
    sonuc, i = [], 0
    while i < len(k):
        bulunan = next((j for j in sirali if ifadeler[j] and i + len(ifadeler[j]) <= len(k)
                        and all(_kelime_eslesir(p, k[i + n]) for n, p in enumerate(ifadeler[j]))), None)
        if bulunan is None and normal is not None:
            bulunan = next((j for j in sirali if len(ifadeler[j]) == 1
                            and esnek_eslesir(ifadeler[j][0], k[i], normal, tekler)), None)
        if bulunan is None:
            i += 1
            continue
        bit = i + len(ifadeler[bulunan]) - 1
        sonuc.append((i, bit, bulunan))
        i = bit + 1
    return sonuc


def bilou_etiketleri(bas: int, bit: int, tur: str) -> list[str]:
    if bas == bit:
        return [f"U-{tur}"]
    return [f"B-{tur}"] + [f"I-{tur}"] * (bit - bas - 1) + [f"L-{tur}"]


def span_turu(et: str) -> str | None:
    return et.split("-", 1)[1] if et != "O" and "-" in et else None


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


IPUCU_EK_EN_AZ = 3  # ipucunda 3+ harfli kalıp ekli hâlini de bulur ("geç" → "geçeceğim"); listede 4


def ipucu_coz(metin: str | None) -> list[list[tuple[str, ...]]]:
    """"başka, diğer + geç; git" → [[("baska",), ("diger",)], [("gec",), ("git",)]]: "+" grupları ayırır (hepsi
    gerekli), virgül / noktalı virgül / satır bir gruptaki seçenekleri (biri yeter). Boş gruplar atılır."""
    import re

    gruplar = []
    for grup in (metin or "").split("+"):
        out = []
        for parca in re.split(r"[,;\n]+", grup):
            n = ifade_normal(parca)
            if n and tuple(n.split()) not in out:
                out.append(tuple(n.split()))
        if out:
            gruplar.append(out)
    return gruplar


def ipucu_bul(gruplar: list[list[tuple[str, ...]]], kelimeler: list[str]) -> list[int]:
    """Her gruptan en az bir ifade cümlede geçiyorsa uyan kelime sıraları (sıralı); bir grup bile yoksa []."""
    k = [katla(x).strip(_NOKTALAMA) for x in kelimeler]

    def uyar(kalip: str, kelime: str) -> bool:
        return kelime == kalip or (len(kalip) >= IPUCU_EK_EN_AZ and kelime.startswith(kalip))

    if not gruplar:
        return []
    odak: set[int] = set()
    for grup in gruplar:
        bu = {i + n for ifade in grup for i in range(len(k) - len(ifade) + 1)
              if all(uyar(p, k[i + n]) for n, p in enumerate(ifade)) for n in range(len(ifade))}
        if not bu:
            return []
        odak |= bu
    return sorted(odak)


_DURAK = {"bir", "ben", "sen", "biz", "siz", "bu", "su", "o", "ve", "ile", "ya", "da", "de", "ki", "mi", "mu", "cok",
          "daha", "en", "gibi", "icin", "artik", "zaten", "hemen", "simdi", "yani", "ama", "hic", "her", "musteri",
          "soz", "ediyor", "eder", "etmek", "istiyor", "istiyorum", "olan", "olarak", "kendi", "sizin", "bizim",
          "sizi", "size", "sizden", "sizinle", "sizde", "bize", "bizden", "bana", "beni", "benim", "tamam",
          "hep", "boyle", "sey", "lutfen", "ise", "eger"}
# tek başına ipucu olamayacak kadar genel kökler (her konuşmada geçer)
_GENEL_KOK = {"devam", "al", "alm", "ver", "yap", "gel", "git", "ol", "et", "yer", "sey", "kal", "bak", "soyl",
              "var", "yok", "deg", "degi", "iste", "bil", "bili", "olu", "ola", "gibi", "kadar", "sade", "simd", "sim"}
# yardımcı fiiller: ifadenin son kelimesi bunlardan biriyle başlıyorsa asıl fiil ondan önceki kelimedir
# ("taşımak istiyorum" → taşı, "devam etmeyeceğim" → devam)
# tanımlarda geçen anlatım fiilleri ("... söylüyor", "... belirtiyor"): ipucu olmaz
_TANIM_FIIL = ("soyl", "belirt", "anlat", "ifade", "diyor", "dedi", "bahs", "talep")
_YARDIMCI = ("isti", "iste", "etm", "ede", "edi", "eder", "olur", "olac", "olm", "olsun", "yapa", "yapm", "kal")
_FIIL_EKI = ("eceklerim", "acaklarim", "yecegim", "yacagim", "yecek", "yacak", "ecegim", "acagim", "ecegiz", "acagiz", "iyorum", "iyoruz", "uyorum", "uyoruz",
             "ecek", "acak", "iyor", "uyor", "meyi", "mayi", "mek", "mak", "dim", "dum", "tim", "tum", "ir", "ur",
             "er", "ar", "im", "um")
_AD_EKI = ("lerinden", "larindan", "lerine", "larina", "lere", "lara", "imi", "umu", "lerini", "larini", "inden", "indan", "ine", "ina", "ini",
           "ina", "nden", "ndan", "nde", "nda", "den", "dan", "ten", "tan", "de", "da", "te", "ta", "ye", "ya", "yi",
           "yu", "ler", "lar", "e", "a", "i", "u")


def _kok(kelime: str, ekler: tuple[str, ...], en_az: int) -> str:
    for ek in sorted(ekler, key=len, reverse=True):
        if kelime.endswith(ek) and len(kelime) - len(ek) >= en_az:
            return kelime[: len(kelime) - len(ek)]
    return kelime


def _kelimeler(metin: str) -> list[tuple[str, str]]:
    """[(Türkçe yazılış küçük harf, katlanmış)] — kökler katlanmış hâlde bulunur, öneri Türkçe yazılışla döner
    (katlama harf başına olduğu için uzunluklar aynıdır)."""
    out = []
    for w in metin.split():
        k = katla(w).strip(_NOKTALAMA)
        if k:
            out.append((w.replace("I", "ı").replace("İ", "i").lower().strip(_NOKTALAMA), k))
    return out


def ipucu_oner(ifadeler: list[str], tanim: str | None = None) -> str | None:
    """Kelime listesindeki ifadelerden (ve tanımdan) ipucu önerisi: "isim kökleri + fiil kökleri". Türkçede fiil
    sonda gelir: her ifadenin son kelimesi fiil sayılır (yardımcı fiilse bir öncekisi), öncekiler isim. Kökler kaba ek
    atmayla bulunur; en az iki ifadede geçen kökler önerilir (az ifade varsa en sık olanlar). Öneridir, kullanıcı
    düzeltir. Ör. "başka firmaya geçeceğim", "başka şirkete geçerim" → "başka + geç"."""
    from collections import Counter

    isim_say: Counter[str] = Counter()
    fiil_say: Counter[str] = Counter()
    yazilis: dict[str, str] = {}

    def kok(y: str, kt: str, ekler, en_az: int, uzunluk: int) -> str:
        n = min(len(_kok(kt, ekler, en_az)), uzunluk)
        yazilis.setdefault(kt[:n], y[:n])
        return kt[:n]

    for ifade in ifadeler:
        k = [(y, kt) for y, kt in _kelimeler(ifade) if kt not in _DURAK]
        if len(k) >= 2 and k[-1][1].startswith(_YARDIMCI):
            k = k[:-1]
        if not k:
            continue
        isim_bu: dict[str, None] = {}  # sıra korunur (eşit sayıda önce gelen önce önerilir)
        fiil_bu: dict[str, None] = {}
        if len(k) > 1:
            fiil_bu[kok(*k[-1], _FIIL_EKI, 3, 5)] = None
            for y, kt in k[:-1]:
                isim_bu[kok(y, kt, _AD_EKI, 5, 6)] = None
        else:
            isim_bu[kok(*k[0], _AD_EKI, 5, 6)] = None
        isim_say.update(x for x in isim_bu if len(x) >= 3)
        fiil_say.update(x for x in fiil_bu if len(x) >= 3)
    tanimdan = not isim_say and bool(tanim)
    if tanimdan:  # liste yok: tanımın içerik kelimeleri (sırasıyla, ilk 6) tek grup, biri yeter
        for y, kt in _kelimeler(tanim):
            if kt not in _DURAK and not kt.startswith(_YARDIMCI + _TANIM_FIIL) and len(kt) >= 3:
                x = kok(y, kt, _AD_EKI, 5, 6)
                if x not in _GENEL_KOK:
                    isim_say[x] += 1

    def sec(say: Counter[str], en_cok: int) -> list[str]:
        if tanimdan:
            return list(say)[:6]
        sik = [x for x, n in say.most_common() if n >= 2]
        return (sik or [x for x, _ in say.most_common(3)])[:en_cok]

    isim = sec(isim_say, 8)
    fiil = [f for f in sec(fiil_say, 6) if f not in isim]
    if not isim and not fiil:
        return None

    def yaz(gruplar: list[list[str]]) -> str:
        return " + ".join(", ".join(yazilis.get(x, x) for x in g) for g in gruplar if g)

    iki = yaz([isim, fiil])
    if not ifadeler:
        return iki
    # "+" grupları birlikte aranır: öneri listenin kendi ifadelerini dışarıda bırakmamalı (ör. "dava + ver" →
    # "dava açacağım" ipucuna uymaz). İki grup her ifadeyi kapsamıyorsa tek grup (biri yeter) denenir: önerilen
    # isimler + kapsanmayan her ifadenin genel olmayan bir kökü. Hangisi daha çok ifadeyi kapsıyorsa o seçilir
    # (eşitse dar olan iki grup).
    tek = list(dict.fromkeys(isim + ([] if isim else fiil)))
    for ifade in ifadeler:
        if len(tek) >= 12 or ipucu_bul(ipucu_coz(yaz([tek])), ifade.split()):
            continue
        k = [(y, kt) for y, kt in _kelimeler(ifade) if kt not in _DURAK]
        if len(k) >= 2 and k[-1][1].startswith(_YARDIMCI):
            k = k[:-1]
        adaylar = [kok(y, kt, _AD_EKI, 5, 6) for y, kt in (k[:-1] if len(k) > 1 else k)]
        if len(k) > 1:
            adaylar.append(kok(*k[-1], _FIIL_EKI, 3, 5))
        adaylar = [a for a in adaylar if len(a) >= 3 and a not in _GENEL_KOK]
        if adaylar:
            tek.append(max(adaylar, key=len))
    tek_metin = yaz([tek])

    def kapsar(m: str) -> int:
        g = ipucu_coz(m)
        return sum(bool(ipucu_bul(g, x.split())) for x in ifadeler)

    return tek_metin if kapsar(tek_metin) > kapsar(iki) else iki


def ipucu_kapsami(ipucu: str | None, ifadeler: list[str]) -> int:
    """Listedeki ifadelerden kaçı ipucuna uyuyor (arayüz "öneri X/Y ifadeye uyuyor" der)."""
    g = ipucu_coz(ipucu)
    return sum(bool(ipucu_bul(g, x.split())) for x in ifadeler) if g else 0


def ipucu_yaz(metin: str | None) -> str | None:
    """Saklama biçimi: gruplar " + ", gruptaki parçalar ", " ile, kırpılmış; boşsa None."""
    import re

    gruplar = []
    for grup in (metin or "").split("+"):
        parcalar = [" ".join(p.split()) for p in re.split(r"[,;\n]+", grup) if p.strip()]
        if parcalar:
            gruplar.append(", ".join(dict.fromkeys(parcalar)))
    return " + ".join(gruplar) or None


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
    """isleme.aranan_turler ile aynı kural: anons hiç, temsilci yalnız TEMSILCI/HEPSI türlerinde, diğerleri MUSTERI/HEPSI."""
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


# ------------------------------------------------------------------ ayarları dışa / içe aktarma
AYAR_BICIMI = "ses-flag-ayarlar"
AYAR_SURUMU = 1


def ayarlari_disa_aktar(oturum_fabrikasi) -> dict:
    """Özel flag türleri (anlamdan bul ayarlarıyla) ve bütün kelime listeleri (yerleşik türlerinkiler dahil): bir
    sunucudan ötekine (test → canlı) taşımak ya da yedeklemek için."""
    from datetime import UTC, datetime

    with oturum_fabrikasi() as s:
        turler = [{"kod": t.kod, "ad": t.ad, "renk": t.renk, "kimde": t.kimde, "aktif": t.aktif, "tanim": t.tanim,
                   "ipucu": t.ipucu, "anlam_esik": t.anlam_esik, "celisen": celisen_coz(t.celisen)}
                  for t in s.scalars(select(FlagTuruKaydi).order_by(FlagTuruKaydi.kod))]
        listeler: dict[str, dict[str, list[str]]] = {}
        for x in s.scalars(select(ListeIfadesi).order_by(ListeIfadesi.tur, ListeIfadesi.tip, ListeIfadesi.id)):
            listeler.setdefault(x.tur, {t: [] for t in TIPLER})[x.tip].append(x.yazilis)
    return {"bicim": AYAR_BICIMI, "surum": AYAR_SURUMU, "olusturma": datetime.now(UTC).isoformat(timespec="seconds"),
            "turler": turler, "listeler": listeler}


def ayarlari_ice_aktar(oturum_fabrikasi, veri: dict, mod: str = "birlestir", ekleyen: str | None = None) -> dict:
    """mod "birlestir": var olanlar korunur, yeni tür ve ifadeler eklenir, dosyadaki türlerin ayarları güncellenir.
    mod "degistir": önce bütün özel türler ve bütün liste ifadeleri silinir, dosyadaki hâl kurulur.
    Hatalı dosyada hiçbir şey değişmez (ValueError). Döner: sayılar."""
    if not isinstance(veri, dict) or veri.get("bicim") != AYAR_BICIMI:
        raise ValueError("bu dosya bir ayar dosyası değil (bicim: ses-flag-ayarlar olmalı)")
    if int(veri.get("surum", 0)) > AYAR_SURUMU:
        raise ValueError(f"ayar dosyası daha yeni bir sürümden ({veri.get('surum')}); önce sistemi güncelleyin")
    if mod not in ("birlestir", "degistir"):
        raise ValueError("mod: birlestir ya da degistir")
    turler = veri.get("turler") or []
    listeler = veri.get("listeler") or {}
    kodlar = set(YERLESIK)
    for t in turler:  # önce hepsini doğrula: yarım içe aktarma olmasın
        kod = str(t.get("kod", ""))
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,15}", kod) or kod in YERLESIK:
            raise ValueError(f"geçersiz tür kodu: {kod!r}")
        if t.get("kimde", "MUSTERI") not in KIMDE or not str(t.get("ad", "")).strip():
            raise ValueError(f"{kod}: ad boş ya da kimde geçersiz")
        e = t.get("anlam_esik")
        if e is not None and not 0.3 <= float(e) <= 0.99:
            raise ValueError(f"{kod}: anlam eşiği 0,3–0,99 arasında olmalı")
        kodlar.add(kod)
    for tur, tipler in listeler.items():
        if tur not in kodlar and mod == "degistir":
            raise ValueError(f"listede tanımsız tür: {tur}")
        if not isinstance(tipler, dict) or set(tipler) - set(TIPLER):
            raise ValueError(f"{tur}: liste tipleri {TIPLER} olmalı")
        for ifade in (x for v in tipler.values() for x in v):
            if not ifade_normal(str(ifade)) or len(str(ifade)) > 200:
                raise ValueError(f"{tur}: geçersiz ifade {str(ifade)[:40]!r}")
    say = {"tur_eklenen": 0, "tur_guncellenen": 0, "ifade_eklenen": 0, "ifade_atlanan": 0, "silinen_tur": 0,
           "silinen_ifade": 0}
    with oturum_fabrikasi() as s:
        if mod == "degistir":
            say["silinen_ifade"] = s.execute(delete(ListeIfadesi)).rowcount or 0
            say["silinen_tur"] = s.execute(delete(FlagTuruKaydi)).rowcount or 0
        var_turler = {t.kod: t for t in s.scalars(select(FlagTuruKaydi))}
        for t in turler:
            alanlar = {"ad": str(t["ad"]).strip()[:64], "renk": t.get("renk"), "kimde": t.get("kimde", "MUSTERI"),
                       "aktif": bool(t.get("aktif", True)), "tanim": t.get("tanim") or None,
                       "ipucu": t.get("ipucu") or None, "anlam_esik": t.get("anlam_esik"),
                       "celisen": ",".join(x for x in (t.get("celisen") or []) if isinstance(x, str)
                                           and re.fullmatch(r"[A-Z][A-Z0-9_]{1,15}", x) and x != t["kod"]) or None}
            if t["kod"] in var_turler:
                for k, v in alanlar.items():
                    setattr(var_turler[t["kod"]], k, v)
                say["tur_guncellenen"] += 1
            else:
                s.add(FlagTuruKaydi(kod=t["kod"], olusturan=ekleyen, **alanlar))
                say["tur_eklenen"] += 1
        s.flush()
        gecerli = set(YERLESIK) | set(s.scalars(select(FlagTuruKaydi.kod)))
        var = {(x.tur, x.tip, x.ifade) for x in s.scalars(select(ListeIfadesi))}
        for tur, tipler in listeler.items():
            if tur not in gecerli:
                say["ifade_atlanan"] += sum(len(v) for v in tipler.values())
                continue
            for tip, ifadeler in tipler.items():
                for yazilis in ifadeler:
                    anahtar = (tur, tip, ifade_normal(str(yazilis)))
                    if anahtar in var:
                        say["ifade_atlanan"] += 1
                        continue
                    var.add(anahtar)
                    s.add(ListeIfadesi(tur=tur, tip=tip, ifade=anahtar[2], yazilis=str(yazilis).strip(),
                                       ekleyen=ekleyen))
                    say["ifade_eklenen"] += 1
        s.commit()
    return say


def ipucu_veriden(ilgili: list[str], hepsi: list[str], en_cok: int = 8) -> dict | None:
    """Gerçek çağrılardan (dinamik) ipucu önerisi. ilgili: modelin tanıma uyduğunu düşündüğü cümleler, hepsi: modelin
    baktığı bütün cümleler (ilgililer dahil). İlgili cümlelerde sık, ilgisiz cümlelerde seyrek geçen kökler seçilir (oran ≥ 2);
    sonra ilgili cümlelerin çoğunu kapsayacak en az kök açgözlü seçilir (biri yeter: tek grup). Kökler kelime başına
    eşleşir ("ücret" → "ücreti", "ücretini"). Öneridir; ilgili cümle yoksa None."""
    from collections import Counter

    yazilis: dict[str, str] = {}

    def kokler(cumle: str) -> set[str]:
        out = set()
        for y, kt in _kelimeler(cumle):
            if kt in _DURAK or kt.startswith(_YARDIMCI + _TANIM_FIIL) or len(kt) < 3:
                continue
            n = min(len(_kok(kt, _AD_EKI, 5)), 6)
            x = kt[:n]
            if len(x) >= 3 and x not in _GENEL_KOK:
                yazilis.setdefault(x, y[:n])
                out.add(x)
        return out

    if not ilgili:
        return None
    ilgili_kume = set(ilgili)
    diger = [c for c in hepsi if c not in ilgili_kume]
    ik = [kokler(c) for c in ilgili]
    dk = [kokler(c) for c in diger]
    ni, nd = len(ik), len(dk)
    di, dd = Counter(x for s in ik for x in s), Counter(x for s in dk for x in s)
    en_az = 2 if ni >= 4 else 1
    # ilgili cümlelerdeki sıklık / ilgisizlerdeki sıklık (yumuşatılmış)
    oran = {x: (di[x] / ni) / ((dd[x] + 1) / (nd + 1)) for x in di if di[x] >= en_az}
    aday = [x for x, o in oran.items() if o >= 2]
    secilen: list[str] = []
    kalan = set(range(ni))
    while aday and kalan and len(secilen) < en_cok and len(kalan) > 0.1 * ni:
        x = max(aday, key=lambda a: (sum(1 for i in kalan if a in ik[i]), oran[a]))
        kapsar = {i for i in kalan if x in ik[i]}
        if not kapsar:
            break
        secilen.append(x)
        kalan -= kapsar
        aday.remove(x)
    if not secilen:
        return None
    oneri = ", ".join(yazilis[x] for x in secilen)
    g = ipucu_coz(oneri)
    return {"oneri": oneri, "ilgili": ni, "kapsanan": ni - len(kalan),
            "diger": len(diger), "diger_uyan": sum(bool(ipucu_bul(g, c.split())) for c in diger)}
