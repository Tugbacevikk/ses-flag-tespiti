"""Olumsuzluk filtresi: modelin "iptal etmek istemiyorum", "iade talebim yok", "şikayetim yok" gibi cümlelere koyduğu
flag'i kaldırır (16.12 ölçümü: olumsuz cümlelerin ~%36'sına yanlış flag; model fiil sonundaki olumsuzluk ekini
kaçırıyor, bkz. src/olumsuzluk_olc.py).

Dar tutuldu, çünkü Türkçede şikâyetin kendisi çoğu zaman olumsuzdur ("çalışmıyor", "gelmedi", "iade edilmedi",
"neden hâlâ iptal etmediniz"): bunlara dokunulmaz.

İPTAL / İADE: flag'li bölümde ya da hemen arkasında MÜŞTERİNİN KENDİ NİYETİNİ olumsuzlayan ifade varsa flag kalkar.
  - güçlü işaret, flag'den sonraki 4 kelimeye kadar ("ama, fakat, çünkü, ve" gibi bağlaçta durulur; flag olumlu
    ricayla bitiyorsa — "iptal edin, istemiyorum" — bakılmaz):
      istemiyorum / istemem / istemedim / düşünmüyorum / düşünmedim, -mayacağım / -meyeceğim,
      "... değilim", "gerek yok", "niyetim / talebim / derdim / isteğim / aklımda ... yok", "aklımdan ... geçmedi"
  - zayıf işaret, yalnız flag'in içinde ya da hemen sonraki kelimede:
      -mayın / -meyin / -mayalım / -meyelim (olumsuz rica), -madım / -medim (yapmadım), -mam / -mem, "değil"
ŞİKAYET: yalnız açık "sorun yok" kalıbı: sorun / problem / sıkıntı / şikâyet / arıza / hata / kesinti / aksaklık /
  aksilik / yanlışlık / gecikme + (aralarında yalnız "bir, hiç, herhangi, şey" gibi dolgu) + yok / olmadı /
  yaşamadım / görmedim / almadım / çıkmadı / görünmüyor / vermedi / etmiyorum / değilim / aramadım; ya da "sorunsuz".
  Flag bu kalıbın dışında en çok 2 kelime içeriyorsa kalkar (yanındaki gerçek şikâyet korunur).

Kullanım: backend'de OLUMSUZLUK_FILTRESI=1 (flagapi/isleme.py); ölçüm: karsilastir.py --olumsuzluk-filtresi,
olumsuzluk_olc.py --filtre. Yalnız modelin flag'ine uygulanır; kelime listesi ve anlamdan bul sonra çalışır.
"""
from __future__ import annotations

import re

GUCLU_KELIME = re.compile(r"^(istemiyorum|istemiyoruz|istemiyom|istemem|istemeyiz|istemedim|istemedik|beklemiyorum|düşünmüyorum|"
                          r"düşünmüyoruz|düşünmedim|düşünmedik|.*(mayacağım|meyeceğim|mayacağız|meyeceğiz)|değilim|değiliz)$")
ZAYIF_KELIME = re.compile(r"^.*(mayın|meyin|mayınız|meyiniz|mayalım|meyelim|madım|medim|madık|medik)$|^.{2,}(mam|mem)$|^değil$")
ZAYIF_DISI = {"tamam", "hamam", "imam", "selam"}
YOK_ONCESI = {"gerek", "niyetim", "niyetimiz", "talebim", "talebimiz", "derdim", "isteğim", "planım", "aklımda"}
BAGLAC = {"ama", "fakat", "ancak", "çünkü", "ve", "yoksa", "veya", "ya", "lakin"}
SORUN = re.compile(r"^(sorun|problem|sıkıntı|şikayet|şikâyet|arıza|hata|kesinti|aksaklık|aksilik|yanlışlık|gecikme)")
SORUN_YOK = {"yok", "olmadı", "yaşamadım", "yaşamadık", "yaşamıyorum", "yaşamıyoruz", "görmedim", "görmedik", "almadım",
             "almadık", "çıkmadı", "bulunmuyor", "görünmüyor", "vermedi", "etmiyorum", "etmiyoruz", "değilim", "aramadım",
             "olmuyor"}
DOLGU = {"bir", "hiç", "hiçbir", "herhangi", "de", "da", "bile", "şu", "an", "şimdilik", "için", "etmek", "şey",
         "olduğum", "edecek", "olacak"}
HEDEF = ("IPTAL", "IADE", "SIKAYET")


def _kucuk(k: str) -> str:
    return k.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:\"'…")


def _bolumler(etiketler: list[str]) -> list[tuple[int, int, str]]:
    out, i = [], 0
    while i < len(etiketler):
        e = etiketler[i]
        if e == "O":
            i += 1
            continue
        tur, j = e.split("-", 1)[-1], i
        while j + 1 < len(etiketler) and etiketler[j + 1] != "O" and etiketler[j + 1].split("-", 1)[-1] == tur \
                and not etiketler[j + 1].startswith(("B-", "U-")):
            j += 1
        out.append((i, j, tur))
        i = j + 1
    return out


def _guclu(k: list[str], i: int) -> bool:
    if GUCLU_KELIME.match(k[i]):
        return True
    if k[i] in ("yok", "olmadı") and any(x in YOK_ONCESI for x in k[max(0, i - 3):i]):
        return True
    return k[i].startswith("geç") and k[i].endswith(("medi", "medim")) and "aklımdan" in k[max(0, i - 2):i]


def _zayif(w: str) -> bool:
    return w not in ZAYIF_DISI and bool(ZAYIF_KELIME.match(w))


EMIR = re.compile(r"^(edin|ettirin|edelim|yapın|yapalım|kapatın|kapattırın|kapatalım|sonlandırın|sonlandıralım|bitirin|"
                  r"bitirelim|alın|alalım|verin|gönderin|yollayın|başlatın|başlatalım|durdurun|kesin|silin|ödeyin)$")


def niyet_olumsuz(k: list[str], bas: int, bit: int, pencere: int = 4) -> bool:
    """İPTAL/İADE bölümü [bas, bit] müşterinin kendi niyetinin olumsuzu mu?"""
    rica = False  # bölümde olumlu rica ("edin") geçtiyse sonraki olumsuzluk nesneye aittir
    for i in range(bas, bit + 1):
        if _zayif(k[i]) or (_guclu(k, i) and not rica):
            return True
        rica = rica or EMIR.match(k[i]) is not None
    if rica:
        return False  # "iptal edin, istemiyorum": olumlu rica; arkasındaki olumsuzluk nesneye ("bu paketi istemiyorum")
    if bit + 1 < len(k) and (_zayif(k[bit + 1]) or k[bit + 1] == "değil"):
        return True
    for i in range(bit + 1, min(len(k), bit + 1 + pencere)):
        if k[i] in BAGLAC:
            return False
        if _guclu(k, i):
            return True
    return False


def sorun_yok_araliklari(k: list[str]) -> list[tuple[int, int]]:
    """"(hiç) bir sorun yok", "şikayetçi değilim", "sorunsuz" gibi kalıpların kelime aralıkları."""
    out = []
    for i, w in enumerate(k):
        if w.startswith("sorunsuz"):
            out.append((i, i))
            continue
        if not SORUN.match(w):
            continue
        j = i + 1
        while j < len(k) and k[j] in DOLGU and j - i <= 4:
            j += 1
        if j < len(k) and k[j] in SORUN_YOK:
            b = i
            while b - 1 >= 0 and k[b - 1] in DOLGU and i - b < 3:
                b -= 1
            out.append((b, j))
    return out


def filtrele(kelimeler: list[str], etiketler: list[str]) -> tuple[list[str], list[tuple[int, int, str]]]:
    """Döner: (yeni etiketler, kaldırılan bölümler [(baş, son, tür)])."""
    k = [_kucuk(x) for x in kelimeler]
    et = list(etiketler)
    sorun_yok = sorun_yok_araliklari(k)
    kalkan = []
    for bas, bit, tur in _bolumler(et):
        if tur not in HEDEF:
            continue
        if tur == "SIKAYET":
            sil = any(b <= bit and e >= bas and sum(1 for i in range(bas, bit + 1) if not b <= i <= e) <= 2
                      for b, e in sorun_yok)
        else:
            sil = niyet_olumsuz(k, bas, bit)
        if sil:
            et[bas:bit + 1] = ["O"] * (bit - bas + 1)
            kalkan.append((bas, bit, tur))
    return et, kalkan
