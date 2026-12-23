"""Anlamdan bul ipucu kelimeleri: çözümleme, cümlede arama, listeden/tanımdan/verilerden öneri."""
from __future__ import annotations

from .eslesme import _NOKTALAMA, ifade_normal, katla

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
