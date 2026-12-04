"""Tek kanallı (mono) kayıtta konuşmacı ayırma ve rol bulma.

Stereo santral kaydında kanal = konuşmacı (K-003). Mono kayıtta kim konuştu bilinmez; temsilcinin
"iptal talebinizi aldım" sözü de flag olurdu. Bu modül:
  1) sherpa-onnx OfflineSpeakerDiarization (pyannote segmentation-3.0 + konuşmacı gömmesi, CPU) ile
     "kim ne zaman konuştu" bölütlerini çıkarır (konuşmacı sayısı benzerlik eşiğiyle bulunur; tek kişiyse bölmez);
  2) STT'den sonra hangi konuşmacının TEMSİLCİ olduğunu kalıp ifadelerden bulur
     ("nasıl yardımcı olabilirim", "kaydınızı aldım", "iyi günler dilerim" ...). Kanıt yoksa ilk konuşan temsilci
     sayılır (gelen çağrıda karşılayan temsilcidir).
Modeller verilmezse (DIARIZASYON_SEGMENT / DIARIZASYON_GOMME) mono kayıt eskisi gibi tek rol (MONO_ROL) olur.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

TEMSILCI_KALIPLARI = re.compile(
    r"nasıl yardımcı olabilirim|size nasıl yardımcı|hoş geldiniz|ben \w+ size|müşteri hizmetleri(nden|ne hoş)|"
    r"kaydınızı (aldım|oluşturdum|açtım)|talebinizi (aldım|ilet|oluştur)|bilgilerinizi (alabilir|doğrula)|"
    r"anlayışınız için|beklettiğim için|başka bir (isteğiniz|sorunuz) var mı|iyi günler dilerim|"
    r"teşekkür ederiz|kontrol ediyorum|yardımcı olayım|rica ederim efendim|hattan ayrılmayın|"
    r"(ekrandan|sistemden) (bilgilerinizi|kontrol)|bilgilerinize ulaş|probleminiz nedir|dinliyorum (beyefendi|hanımefendi)|"
    r"(beyefendi|hanımefendi) (ben|size)|hatta kalın|aktarıyorum|"
    # giden arama (anket, bilgilendirme, servis): temsilci arayan taraftır, müşteri telefonu ilk açan
    r"\w+(den|dan|ten|tan) arıyorum|sizi arıyoruz|bilgilendirmek için arıyorum|memnun kaldınız mı|"
    r"memnuniyet(inizi)? ölç|anket|notunuzu al|not aldım|\w+ (bey|hanım) teşekkür|"
    r"teşekkür ederim iyi günler|hoşça kalın|görüşmek üzere efendim|yardımcı olabileceğim başka"
)
# sesli yanıt sistemi (IVR) anonsları: ne müşteri ne temsilci. Konuşmacı ayırma anonsu çoğu zaman müşteriyle aynı
# kümeye koyar (ikisi de "karşı taraf" sesi); bu yüzden rol küme düzeyinde değil SIRA düzeyinde bulunur.
SISTEM_KALIPLARI = re.compile(
    r"tuşuna bas|tuşlayın|tuşlay[ıi]n|kayıt altına alın|değerli müşteri(miz|lerimiz)|"
    r"(müşteri )?temsilcisiyle görüşmek için|hizmet kalitesi|bilgi almak için|görüşmek için lütfen|"
    r"yapacağınız görüşme|temsilcimize (aktar|bağla)|hattımız(ı|a) aradığınız|şu anda tüm temsilci"
)
# karşılamadan SONRA anons sayılmak için kesin IVR ifadesi gerekir: temsilci de "konuşmalar kayıt altına
# alınmaktadır", "müşteri temsilcisi" diyebiliyor (İlyas bey çağrısında temsilci satırı anons sayıldı)
KESIN_ANONS = re.compile(r"tuşuna bas|tuşlayın|tuşlay[ıi]n|tuşlayınız|şu anda tüm (müşteri )?temsilci|"
                         r"hattımız(ı|a) aradığınız|çağrınız sırayla")
# temsilcinin ilk karşılaması: bundan önceki konuşmalar çoğunlukla anons
KARSILAMA = re.compile(r"nasıl yardımcı olabilirim|size nasıl yardımcı|hoş geldiniz|ben \w+ size|"
                       r"dinliyorum (beyefendi|hanımefendi)")
AJAN_YOGUNLUK = 2.0  # 100 kelimede en az bu kadar temsilci/IVR kalıbı → temsilci


@dataclass
class KonusmaBolutu:
    bas: float
    bit: float
    konusmaci: int

    def ornekler(self, kanal: np.ndarray, sr: int = 16000) -> np.ndarray:
        return kanal[int(self.bas * sr): int(self.bit * sr)]


class KonusmaciAyirici:
    def __init__(self, segment_model: str, gomme_model: str, is_parcacigi: int = 2, konusmaci_sayisi: int = 0,
                 esik: float = 0.3, yumusat_sn: float = 1.0, en_az_iki: bool = True):
        """konusmaci_sayisi 0: sayı benzerlik eşiğiyle kendiliğinden bulunur; 3+ küme çıkarsa temsilci yine
        kalıplardan seçilir, gerisi müşteri sayılır.
        en_az_iki: eşikle TEK küme çıkan 20 sn'den uzun kayıt, tam 2 kişiyle bir kez daha ayrılır (çağrıda en az
        müşteri + temsilci vardır; telefon sesinde iki ses birbirine benzeyince eşik ayıramıyordu).
        yumusat_sn: iki yanı aynı konuşmacı olan bu süreden kısa bölüt o konuşmacıya verilir (kısa parçada ses
        izi güvenilmez; "evet", "hı hı" başka kişiye atlayıp cümleyi bölüyordu). 0 = kapalı."""
        import sherpa_onnx

        for p in (segment_model, gomme_model):
            if not Path(p).exists():
                raise FileNotFoundError(f"konuşmacı ayırma modeli yok: {p}")
        self.yumusat_sn, self.en_az_iki = yumusat_sn, en_az_iki and konusmaci_sayisi <= 0

        def kur(kume):
            config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
                segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                    pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=segment_model),
                    num_threads=is_parcacigi),
                embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=gomme_model, num_threads=is_parcacigi),
                clustering=kume, min_duration_on=0.3, min_duration_off=0.5)
            if not config.validate():
                raise ValueError("konuşmacı ayırma ayarı geçersiz")
            return sherpa_onnx.OfflineSpeakerDiarization(config)

        self.sd = kur(sherpa_onnx.FastClusteringConfig(num_clusters=konusmaci_sayisi) if konusmaci_sayisi > 0
                      else sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=esik))
        self._iki = (lambda: kur(sherpa_onnx.FastClusteringConfig(num_clusters=2))) if self.en_az_iki else None

    def ham_ayir(self, ornekler: np.ndarray) -> list[KonusmaBolutu]:
        """Birleştirilmemiş bölütler (yumuşatılmış). Kümeleme iki kişiyi aynı kümeye koysa bile bölüt sınırları
        çoğunlukla söz sırasının değiştiği yerdir; satırlar bu sınırlardan bölünür."""
        x = np.ascontiguousarray(ornekler, dtype=np.float32)
        bol = [KonusmaBolutu(round(r.start, 3), round(r.end, 3), int(r.speaker))
               for r in self.sd.process(x).sort_by_start_time()]
        if self._iki and len({b.konusmaci for b in bol}) == 1 and len(bol) >= 4 and len(x) / 16000 > 20:
            if getattr(self, "_iki_sd", None) is None:  # ikinci ayırıcı yalnız gerekince kurulur
                self._iki_sd = self._iki()
            bol = [KonusmaBolutu(round(r.start, 3), round(r.end, 3), int(r.speaker))
                   for r in self._iki_sd.process(x).sort_by_start_time()]
        return yumusat(bol, self.yumusat_sn)

    def ayir(self, ornekler: np.ndarray) -> list[KonusmaBolutu]:
        """Aynı kişinin ardışık bölütleri birleşmiş hâli (STT bunları okur)."""
        return birlestir(self.ham_ayir(ornekler))


def yumusat(bolutler: list[KonusmaBolutu], en_kisa: float = 1.0) -> list[KonusmaBolutu]:
    """A-B-A deseninde B bu süreden kısaysa B → A. Baştaki/sondaki kısa bölüt komşusunun konuşmacısını alır.
    Kısa parçanın ses izi (gömmesi) güvenilmez; tek bir "evet" başka kümeye düşüp cümleyi bölüyordu."""
    if en_kisa <= 0 or len(bolutler) < 2:
        return bolutler
    b = [KonusmaBolutu(x.bas, x.bit, x.konusmaci) for x in sorted(bolutler, key=lambda x: x.bas)]
    for i, x in enumerate(b):
        if x.bit - x.bas >= en_kisa:
            continue
        once = b[i - 1].konusmaci if i > 0 else None
        sonra = b[i + 1].konusmaci if i + 1 < len(b) else None
        if once is not None and once == sonra:
            x.konusmaci = once
        elif once is None and sonra is not None:
            x.konusmaci = sonra
        elif sonra is None and once is not None:
            x.konusmaci = once
    return b


def birlestir(bolutler: list[KonusmaBolutu], bosluk: float = 1.5, en_uzun: float = 30.0) -> list[KonusmaBolutu]:
    """Aynı konuşmacının arası kısa (<=1,5 sn) bölütlerini birleştir: flag modeli tek tek 2-3 kelimelik
    parçalar yerine bütün cümleyi görsün («tutmuşlar kendi kafalarına göre … yapmışlar»). Çok uzunsa böl."""
    out: list[KonusmaBolutu] = []
    for b in sorted(bolutler, key=lambda x: x.bas):
        o = out[-1] if out else None
        if o and o.konusmaci == b.konusmaci and b.bas - o.bit <= bosluk and b.bit - o.bas <= en_uzun:
            o.bit = max(o.bit, b.bit)
        else:
            out.append(KonusmaBolutu(b.bas, b.bit, b.konusmaci))
    return out


def rolleri_bul(siralar: list[dict]) -> dict[int, str]:
    """siralar: [{"konusmaci_no", "metin", "bas"}] → {konusmaci_no: "TEMSILCI" | "MUSTERI" | "BILINMIYOR"}.

    Gerçek çağrıda tek müşteri, ama birden çok "temsilci" sesi olabilir: sesli yanıt sistemi (IVR), aktarılan ikinci
    temsilci. Konuşmacı ayırma da bir kişiyi birkaç kümeye bölebilir. Kural:
      - kalıp yoğunluğu yüksek (ya da en az 2 kalıp) kümeler TEMSİLCİ (IVR dahil);
      - kalanların en çok konuşanı MÜŞTERİ; kalıpsız diğer kümeler de MÜŞTERİ sayılır (bölünmüş müşteri olabilir:
        müşteri sözünü temsilciye verip flag kaçırmaktansa);
      - hiç kalıp yoksa (kanıt yok) ilk konuşan temsilci, gerisi müşteri.
    """
    nolar = sorted({s["konusmaci_no"] for s in siralar})
    if len(nolar) < 2:
        return {n: "BILINMIYOR" for n in nolar}
    kelime = {n: 0 for n in nolar}
    isabet = {n: 0 for n in nolar}
    for s in siralar:
        m = s["metin"].lower()
        kelime[s["konusmaci_no"]] += len(m.split())
        isabet[s["konusmaci_no"]] += len(TEMSILCI_KALIPLARI.findall(m))
    ajan = {n for n in nolar if isabet[n] >= 2 or 100 * isabet[n] / max(kelime[n], 1) >= AJAN_YOGUNLUK}
    if not ajan:
        ilk = min(siralar, key=lambda s: s["bas"])["konusmaci_no"]
        if not any(isabet.values()):  # kanıt yok: gelen aramada karşılayan temsilcidir
            return {n: "TEMSILCI" if n == ilk else "MUSTERI" for n in nolar}
        ajan = {max(nolar, key=lambda n: (isabet[n], n == ilk))}
    if ajan == set(nolar):  # herkes kalıp kullanmış: en az kullanan (yoğunluk) müşteri
        ajan.discard(min(nolar, key=lambda n: (isabet[n] / max(kelime[n], 1), -kelime[n])))
    return {n: "TEMSILCI" if n in ajan else "MUSTERI" for n in nolar}


def rolleri_ata(siralar: list[dict]) -> list[str]:
    """Her sıra için rol: "SISTEM" (IVR anonsu, flag aranmaz), "TEMSILCI", "MUSTERI" ya da "BILINMIYOR".

    1) Anons kalıbı geçen sıra SISTEM (temsilci karşıladıktan sonra yalnız kesin IVR ifadesiyle). Temsilci karşılamadan ("nasıl yardımcı olabilirim") önce anons varsa, karşılamaya
       kadarki bütün sıralar da SISTEM: STT anonsu parçalara böler, parçaların hepsinde kalıp geçmez
       («artık yapacağınız görüşmelerde güven…», «bağlayın bağımına kodumu»).
    2) Geri kalan sıralar rolleri_bul ile küme düzeyinde TEMSİLCİ / MÜŞTERİ olur."""
    karsilama = next((s["bas"] for s in sorted(siralar, key=lambda x: x["bas"])
                      if KARSILAMA.search(s["metin"].lower())), None)
    sistem = [bool((KESIN_ANONS if karsilama is not None and s["bas"] >= karsilama else SISTEM_KALIPLARI)
                   .search(s["metin"].lower())) for s in siralar]
    if karsilama is not None and any(m and s["bas"] < karsilama for s, m in zip(siralar, sistem)):
        # karşılamadan önce anons varsa, o aradaki her şey anons (bekleme müziği, STT'nin bozduğu anons parçaları:
        # «bağlayın bağımına kodumu» sahte küfür olup müşteriye yazılıyordu; anons ayrı kümeye de düşebiliyor)
        sistem = [m or s["bas"] < karsilama for s, m in zip(siralar, sistem)]
    kalan = [s for s, m in zip(siralar, sistem) if not m]
    roller = rolleri_bul(kalan) if kalan else {}
    return ["SISTEM" if m else roller.get(s["konusmaci_no"], "BILINMIYOR") for s, m in zip(siralar, sistem)]


def parcalara_bol(birlesik: list[dict], ham: list[KonusmaBolutu]) -> list[dict]:
    """birlesik: STT'den geçmiş satırlar [{"konusmaci_no", "bas", "kelimeler": [{"metin","bas","bit"}]}].
    Her satırı, içine düşen ham bölüt sınırlarından parçalara böler (kelime ortası hangi ham bölütteyse).
    STT uzun parçayı okusun (bağlam), rol ise söz sırası düzeyinde bulunsun diye."""
    out = []
    for s in birlesik:
        icinde = [h for h in ham if h.bit > s["kelimeler"][0]["bas"] - 0.25 and h.bas < s["kelimeler"][-1]["bit"] + 0.25]
        if len(icinde) <= 1:
            out.append(s)
            continue
        gruplar: dict[int, list[dict]] = {}
        for k in s["kelimeler"]:
            orta = (k["bas"] + k["bit"]) / 2
            i = min(range(len(icinde)), key=lambda j: 0 if icinde[j].bas <= orta <= icinde[j].bit
                    else min(abs(orta - icinde[j].bas), abs(orta - icinde[j].bit)))
            gruplar.setdefault(i, []).append(k)
        for i in sorted(gruplar):
            kel = gruplar[i]
            out.append({**s, "konusmaci_no": icinde[i].konusmaci, "bas": kel[0]["bas"], "kelimeler": kel,
                        "metin": " ".join(k["metin"] for k in kel)})
    return out


def rolleri_karar(parcalar: list[dict], kalip_rolleri: list[str], model=None, esik: float = 0.8,
                  en_az_kelime: int = 3) -> list[str]:
    """Kalıp/küme rolü + rol modeli. Model yeterince uzun parçada (>= en_az_kelime) emin ise (olasılık >= esik)
    onun kararı geçer; kısa parçada ("evet", "tamam") ya da kararsızsa konuşmacı ayırmanın kararı kalır.
    Anons kalıbı geçen parça (SISTEM) model ne derse desin anonstur."""
    roller = list(kalip_rolleri)
    if model is None:
        return roller
    secili = [i for i, p in enumerate(parcalar) if len(p["metin"].split()) >= en_az_kelime and roller[i] != "SISTEM"]
    for i, (rol, olasilik) in zip(secili, model.tahmin([parcalar[i]["metin"] for i in secili])):
        # anons kararı yalnız kurallardan: model konuşma ortasında "müşteri temsilcisi" gibi sözleri anons sanıyordu
        if olasilik >= esik and rol != "SISTEM":
            roller[i] = rol
    return roller


def sira_birlestir(parcalar: list[dict], bosluk: float = 1.5, en_uzun: float = 30.0) -> list[dict]:
    """Aynı role düşen ardışık parçaları tek satır yap (flag modeli bütün cümleyi görsün)."""
    out: list[dict] = []
    for p in sorted(parcalar, key=lambda x: x["bas"]):
        o = out[-1] if out else None
        if (o and o["konusmaci"] == p["konusmaci"] and p["bas"] - o["kelimeler"][-1]["bit"] <= bosluk
                and p["kelimeler"][-1]["bit"] - o["bas"] <= en_uzun):
            o["kelimeler"] = o["kelimeler"] + p["kelimeler"]
        else:
            out.append({"konusmaci": p["konusmaci"], "kanal": p.get("kanal"), "bas": p["bas"],
                        "kelimeler": list(p["kelimeler"])})
    return out


METIN_ROLLERI = ["MUSTERI", "TEMSILCI", "SISTEM"]


def metinle_birlestir(kelimeler: list[dict], ses_rolleri: list[str], metin_olasilik, agirlik: float = 0.6,
                      degisim_cezasi: float = 3.0, ses_guveni: float = 0.75) -> list[str]:
    """Kelime başına rol: sesin kararı (konuşmacı ayırma + rol kuralları) ile metin modelinin olasılığını birleştirir.

    Viterbi (en olası rol dizisi): her kelimede puan = agirlik·log p_metin + (1-agirlik)·log p_ses; rol değiştirmek
    degisim_cezasi kadar puan kaybettirir, ama kelimeler arasında sessizlik varsa ceza azalır (insanlar sözü çoğunlukla
    duraksamada devreder). Böylece sesin 1-2 kelime kaydırdığı sınır metnin gördüğü yere oturur, sesin karıştırdığı
    kısa bölüt metin güçlü ise düzelir, tek kelimelik zikzaklar oluşmaz.
    Anons (SISTEM) kararı kalıptan geldiği için korunur. kelimeler: [{"bas","bit",...}] zaman sırasında."""
    import numpy as np

    n = len(kelimeler)
    if n == 0:
        return []
    R = len(METIN_ROLLERI)
    p_ses = np.full((n, R), (1 - ses_guveni) / (R - 1))
    for i, r in enumerate(ses_rolleri):
        if r in METIN_ROLLERI:
            p_ses[i, METIN_ROLLERI.index(r)] = ses_guveni
        else:  # bilinmiyor: ses bir şey söylemiyor
            p_ses[i] = 1 / R
    p_metin = np.clip(np.asarray(metin_olasilik, dtype=float), 1e-4, 1.0).copy()
    s_i = METIN_ROLLERI.index("SISTEM")
    p_metin[:, s_i] = 1e-4  # anons kararı yalnız kurallardan (aşağıda sabitlenir)
    p_metin /= p_metin.sum(1, keepdims=True)
    puan = agirlik * np.log(p_metin) + (1 - agirlik) * np.log(p_ses)
    sistem = np.array([r == "SISTEM" for r in ses_rolleri])
    puan[sistem] = np.log(np.where(np.arange(R) == METIN_ROLLERI.index("SISTEM"), 0.999, 0.0005))
    ceza = np.full(n, degisim_cezasi)
    for i in range(1, n):
        bosluk = kelimeler[i]["bas"] - kelimeler[i - 1]["bit"]
        ceza[i] *= 0.1 if bosluk >= 1.0 else 0.35 if bosluk >= 0.3 else 1.0
    en = puan[0].copy()
    geri = np.zeros((n, R), dtype=int)
    for i in range(1, n):
        gecis = en[:, None] - ceza[i] * (1 - np.eye(R))  # [önceki, şimdiki]
        geri[i] = gecis.argmax(0)
        en = gecis.max(0) + puan[i]
    yol = [int(en.argmax())]
    for i in range(n - 1, 0, -1):
        yol.append(int(geri[i, yol[-1]]))
    return [METIN_ROLLERI[j] for j in reversed(yol)]


def kelimelerden_siralar(kelimeler: list[dict], roller: list[str], bosluk: float = 1.5,
                         en_uzun: float = 30.0) -> list[dict]:
    """Zaman sıralı kelimeler + kelime rolleri → satırlar (rol değişince ya da uzun sessizlikte yeni satır)."""
    out: list[dict] = []
    for k, r in zip(kelimeler, roller):
        o = out[-1] if out else None
        if o and o["konusmaci"] == r and k["bas"] - o["kelimeler"][-1]["bit"] <= bosluk and k["bit"] - o["bas"] <= en_uzun:
            o["kelimeler"].append(k)
        else:
            out.append({"konusmaci": r, "kanal": None, "bas": k["bas"], "kelimeler": [k]})
    return out
