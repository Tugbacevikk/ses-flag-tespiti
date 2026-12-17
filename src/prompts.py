"""LLM prompt'ları. Üretim iki adımda yapılır:

1. DİYALOG: LLM sadece konuşmayı yazar, etiketlemez.
2. ETİKET: Her müşteri sırası ayrı ayrı, kelimeleri NUMARALANMIŞ olarak LLM'e verilir;
   LLM metin kopyalamaz, kelime numarası döndürür (bas, bit). Böylece "flag metni bulunamadı" hatası olmaz.
   Çıktı JSON şemasıyla sınırlandırılır: tür sadece SIKAYET / IPTAL / KUFUR / IADE olabilir.
"""
from __future__ import annotations

import json

from bilou import ETIKETLER

# ---------------------------------------------------------------- 1. diyalog

DIYALOG_SISTEM = """Sen Türkçe çağrı merkezi konuşmaları yazan bir senaristsin.
Yazdığın konuşmalar, telefon görüşmelerinden şikâyet, iptal, iade talebi ve küfür tespit eden bir modeli eğitmek için kullanılacak.

KURALLAR
- Dil: doğal, akıcı, dil bilgisi doğru, günlük konuşma Türkçesi. Çeviri gibi duran cümleler kurma.
- Gerçek telefon konuşması gibi: kısa cümleler, yer yer "yani", "şey", "bakın", "abi", "hanımefendi" olabilir; ama ölçülü.
- Kelimeleri harf harf bölme, "..." ile kekeleme yazma (ör. "Mer... hem..." YAZMA).
- Temsilci kibar ve profesyoneldir. Müşterinin tavrı senaryoda verilir.
- Gerçek kişi, şirket veya marka adı kullanma. Kimlik no, telefon no, IBAN, kart no gibi uzun numaralar YAZMA;
  gerekirse "abone numaram elimde değil" gibi geç.
- Konuşma TEMSILCI ile başlar (senaryo GİDEN arama diyorsa MUSTERI telefonu açarak başlar); TEMSILCI ve MUSTERI
  sırayla konuşur.
- Senaryoda istenen davranışlar konuşmanın İÇİNDE, doğal bir yerde geçsin.

ÇIKTI: sadece JSON: {"siralar": [{"konusmaci": "TEMSILCI", "metin": "..."}, {"konusmaci": "MUSTERI", "metin": "..."}]}

ÖRNEK (kısa, tarz için):
{"siralar": [
 {"konusmaci": "TEMSILCI", "metin": "İyi günler, müşteri hizmetleri, ben Selin. Nasıl yardımcı olabilirim?"},
 {"konusmaci": "MUSTERI", "metin": "İyi günler. Üç gündür internetim çekmiyor, dün de aradım ama kimse geri dönmedi."},
 {"konusmaci": "TEMSILCI", "metin": "Çok üzgünüm, hemen kontrol ediyorum. Bölgenizde bir arıza kaydı görünüyor."},
 {"konusmaci": "MUSTERI", "metin": "Hep aynı şeyi söylüyorsunuz. Böyle giderse başka firmaya geçeceğim, haberiniz olsun."}
]}"""

_DAVRANIS = {
    "SIKAYET": "müşteri en az bir kez bir sorunu veya memnuniyetsizliğini dile getirsin",
    "IPTAL": "müşteri en az bir kez aboneliği/siparişi/hizmeti iptal etmek, kapatmak ya da başka firmaya geçmek istediğini söylesin",
    "KUFUR": "müşteri sinirlenip en az bir kez hakaret etsin (ör. 'beceriksizsiniz', 'salak sistem', 'rezilsiniz')",
    "IADE": "müşteri en az bir kez parasının ya da ürünün iadesini istesin (ör. 'paramı iade edin', "
            "'ürünü iade etmek istiyorum', 'fazla çekilen ücreti geri istiyorum')",
}

_TUZAK = (
    "Bu bir TUZAK konuşma: müşteri gerçekte şikâyet etmesin, iptal istemesin, hakaret etmesin; "
    "AMA 'iptal', 'sorun', 'şikâyet', 'kapatmak' gibi kelimeler masum anlamda geçsin. Örnekler: "
    "'siparişim iptal mi oldu acaba?', 'geçen ay yaşadığım sorun çözüldü, teşekkür ederim', "
    "'uygulamadan nasıl şikâyet kaydı açabilirim?', 'otomatik ödemeyi kapatmak değil, kartı değiştirmek istiyorum', 'iade politikanız nedir?'."
)


def diyalog_promptu(s: dict) -> str:
    if s["flagler"] == ["TUZAK"]:
        davranis = _TUZAK
    elif not s["flagler"]:
        davranis = "Sıradan bir çağrı: müşteri bilgi alsın veya bir işlem yaptırsın; şikâyet, iptal, hakaret YOK."
    else:
        davranis = "; ".join(_DAVRANIS[f] for f in s["flagler"]) + "."
        if s.get("sikayet_bicimi"):
            davranis += f" Şikâyetin biçimi: müşteri {s['sikayet_bicimi']}."
        if s.get("halk_agzi"):
            davranis += (" Müşteri halk ağzıyla konuşsun ama yazım okunur olsun: duraksamaları '...' ile DEĞİL virgülle "
                         "yaz, kelimeleri harf harf bölme. Uzun sıralar olabilir.")
    if s.get("yon") == "giden":
        davranis += (" Arama yönü: GİDEN — şirket müşteriyi arıyor. Konuşmayı MUSTERI telefonu açarak başlatsın"
                     " (ör. 'Alo?', 'Efendim?', 'Buyurun'); TEMSILCI kendini ve şirketi uydurma bir adla tanıtıp"
                     " arama nedenini söylesin (ör. '…'tan arıyorum, … için aramıştık'). Konuşmayı temsilci kapatsın.")
    return (
        f"Sektör: {s['sektor']}\nKonu: {s['konu']}\nMüşterinin tavrı: {s['musteri_tipi']}\n"
        f"Konuşma tarzı: {s['konusma_tarzi']}\nYaklaşık {s['sira_sayisi']} konuşma sırası.\n"
        f"Senaryo: {davranis}\nSadece JSON döndür."
    )


DIYALOG_SEMASI = {
    "type": "object",
    "properties": {
        "siralar": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "konusmaci": {"type": "string", "enum": ["TEMSILCI", "MUSTERI"]},
                    "metin": {"type": "string"},
                },
                "required": ["konusmaci", "metin"],
            },
        }
    },
    "required": ["siralar"],
}

# ---------------------------------------------------------------- 2. etiket

ETIKET_SISTEM = """Sen çağrı merkezi konuşmalarını etiketleyen dikkatli bir uzmansın.
Sana müşterinin tek bir konuşma sırası, kelimeleri NUMARALANMIŞ olarak verilir (ör. "0:Merhaba 1:faturam ...").
Görevin: aşağıdaki türlerdeki ifadeleri bulup başlangıç ve bitiş kelime NUMARASINI vermek.

TÜRLER
- SIKAYET: Ürün, hizmet veya personelden memnuniyetsizlik ya da yaşanan somut bir sorun.
  EVET: "üç gündür internetim çekmiyor", "faturama fazladan para yansımış", "kimse geri dönmedi", "hep aynı şeyi söylüyorsunuz",
  gecikmeye sitem ("siparişim 10 gün oldu", "bir haftadır bekliyorum"), hizmeti kötüleme ("berbat bir hizmet", "kötü hizmet veriyorsunuz"),
  daha önce şikâyet ettiğini söyleme ("şikâyette bulundum", "tüketiciye yazdım").
  SORUN BİLDİREN AÇILIŞ da SIKAYET'tir (v4): "fatura konusunda bir sorunum var", "poliçemde bi sıkıntı var",
  "sipariş numaramla ilgili bir sorun var", "buzdolabım bir haftadır çalışmıyor", "bir sürü sorun var".
  ÇÖZÜLMEYEN SORUN da SIKAYET'tir: "denedim hâlâ aynı", "işlem tamamlanamadı diyor", "yine olmadı".
  HİZMETİ/ÜRÜNÜ KÖTÜLEMEK SIKAYET'tir, KUFUR değil (v4): "rezalet", "berbat", "iki paralık hizmet", "dandik".
  BAĞLAMA BAK: önceki temsilci cümlesi memnuniyet sorusuysa ("memnun kaldınız mı?", "sorununuz çözüldü mü?"),
  olumsuz kısa cevap da SIKAYET'tir: "yok kalmadım", "hiç memnun değilim", "çözülmedi", "olmadı" → SIKAYET
  ("yok" dahil). Olumlu cevap ("evet memnunum") flag değildir.
  HAYIR: bilgi soruları ("faturam ne zaman gelir?"), sorunsuz işlem talepleri, dolgu sözcükleri ("işte", "yani"),
  tek başına anlamsız parçalar ("10 gün!").
- IPTAL: Hizmeti/aboneliği/siparişi sonlandırma isteği, niyeti, tehdidi ya da iptal etmeye yönelik soru.
  EVET: "aboneliğimi iptal etmek istiyorum", "hattımı kapatın", "kapatın", "başka firmaya geçeceğim", "iptal edersem ceza öder miyim".
  KOŞULLU TEHDİT HER ZAMAN IPTAL'dir (v4; koşul öbeğe dahil): "bir daha böyle olursa başka yere geçerim",
  "aynı sorun devam ederse kesinlikle iptal edeceğim", "yoksa kesin iptal ederim".
  HAYIR: niyetsiz durum soruları ("siparişim iptal mi oldu?"), "evet", "hemen" gibi tek başına anlamsız parçalar;
  hukuki tehdit IPTAL DEĞİL, SIKAYET'tir ("sizi mahkemeye vereceğim", "dava açacağım", "tüketici hakem heyetine
  başvuracağım", "savcılığa şikâyet edeceğim").
- KUFUR: Küfür, argo/müstehcen söz, KİŞİYE ya da KURUMA hakaret, aşağılama (hafif hakaret dahil): "salak", "beceriksizsiniz", "rezilsiniz",
  "gerizekalı", "manyak mısın", "nankörsünüz", "pis herifler" ve kaba küfürlerin hepsi (ör. "orospu çocuğu", "siktir").
  HEDEF FARK ETMEZ: temsilciye, şirkete, bir gruba ya da genel söylenmiş olsun, küfür/hakaret her zaman KUFUR'dur.
  Kişiyi ya da grubu aşağılayan söz SIKAYET değil KUFUR'dur ("bizim insanımız kadar pis insan yok" → KUFUR).
  Kaba küfürleri sansürleme, yumuşatma ya da atlama: bu veri küfür tespit eden bir modeli eğitmek için.
  HAYIR: sert ama hakaret içermeyen sözler ("berbat bir hizmet", "rezalet" → SIKAYET), sitem ve sorular ("bu kadar beklettiniz mi?");
  ÜRÜNÜ kötüleyen argo sıfatlar ("dandik", "çürük", "iki paralık yatak" → SIKAYET).
  EVET (09.12 kararı): beddua da hakarettir → KUFUR ("Allah belanı versin", "belasını versin", "Allah kahretsin").
- IADE: Müşterinin PARA ya da ÜRÜN iadesi TALEBİ veya niyeti (geri ödeme, ücret iadesi, ürünü geri gönderme isteği).
  EVET: "paramı iade edin", "ürünü iade etmek istiyorum", "fazla çekilen ücreti geri istiyorum",
  "kesilen ücretin iadesini talep ediyorum", "iade edersem param ne zaman yatar".
  DOLAYLI TALEP de IADE'dir (v4): "o da iade edilmeli", "hemen geri ödeyin", "iade yaparsanız bir bakarım",
  "geri iade etmemiz lazım". DEĞİŞİM talebi de IADE'dir (v4): "ürünün değiştirilmesini istiyorum", "yenisiyle değiştirin".
  HAYIR: genel bilgi sorusu ("iade politikanız nedir?"); geçmişte tamamlanmış iade ("geçen ay iade ettim, sorun yok").
- BEKLEYEN / YAPILMAMIŞ İADE ya da İPTAL (v8, K-037): müşteri iade ya da iptal talebinin hâlâ yapılmadığından
  yakınıyorsa talep IADE/IPTAL'dir, sitem SIKAYET. Talep bir İSİM öbeğiyle anılıyorsa ("iade talebim", "iadem",
  "iptal başvurum", "para iadem") ya da ayrı bir cümlecikse ("iptal etmenizi istemiştim") AYRI öbeklerdir:
  "iade talebime hala dönüş yapılmadı" → "iade talebime" IADE, "hala dönüş yapılmadı" SIKAYET;
  "iademi onaylamıyorlar" → "iademi" IADE, "onaylamıyorlar" SIKAYET;
  "aboneliğimi iptal etmenizi istemiştim hala fatura geliyor" → "aboneliğimi iptal etmenizi istemiştim" IPTAL,
  "hala fatura geliyor" SIKAYET. Talep FİİLİN kendisindeyse cümleciğin tamamı IADE/IPTAL'dir:
  "param hala iade edilmedi" → IADE; "neden hala iptal etmediniz" → IPTAL; "hattımı kapatmadınız" → IPTAL.
  Tamamlanmış iade/iptal ("iadem yattı teşekkürler", "aboneliğim kapanmış") flag değildir.

KURALLAR — ÖBEK SINIRI (v2; tutarlılık en önemli şey)
- SIKAYET ve IPTAL öbeğinin birimi CÜMLECİKTİR: sorunu ya da iptal isteğini anlatan kelime grubunun TAMAMI —
  öznesi, nesnesi, zarfları ("kesinlikle", "derhal", "hâlâ", "üç gündür", "artık") ve YÜKLEMİ dahil.
  Cümleciğin yalnız bir parçasını seçme:
  "1 ay geçti ücret hala yatmadı" (✗ "1 ay geçti"), "kesinlikle aboneliğimi derhal iptal etmek istiyorum"
  (✗ "iptal etmek istiyorum"), "dağıtım merkezinde ne arıyor üç gündür" (✗ "üç gündür").
- Öbeğin başındaki/sonundaki bağlaç, dolgu ve hitaplar dahil edilmez: "ama", "ve", "yani", "zaten", "ya", "abi",
  "işte", "bakın", "lütfen", "hanımefendi", "efendim"; noktalama da dahil edilmez.
- Aynı türden ART ARDA gelen cümlecikler (aralarında flag dışı söz yoksa) TEK öbektir:
  "sabahtan beri internetim yok işim gücüm yarıda kaldı" → tek SIKAYET;
  "kaç gündür arıyoruz kimsenin umurunda değil" → tek SIKAYET.
- Araya flag dışı bir söz (talep, rica, soru, selam, açıklama) girerse ayrı öbeklerdir; talep/rica öbeğe girmez:
  "faturam yanlış gelmiş, lütfen kontrol edin, geçen ay da aynısı olmuştu" → "faturam yanlış gelmiş" ve
  "geçen ay da aynısı olmuştu" (iki SIKAYET); "internetim çok yavaş, çabuk bakın" → sadece "internetim çok yavaş".
- İptal TEHDİDİNDE koşul da öbeğe dahildir: "böyle devam ederse üyeliği anında iptal edeceğim" (tamamı).
- KUFUR öbeği cümlecik DEĞİL, yalnız hakaret sözüdür; "gerçekten", "resmen", "çok" gibi pekiştiriciler dahil değildir:
  "siz gerçekten beceriksizsiniz" → sadece "beceriksizsiniz".
- Şikâyetin İÇİNDE geçen hakaret kelimesi KUFUR, şikâyetin geri kalanı SIKAYET olarak AYRI öbeklerdir
  ("bu salak modem yine kapandı" → "salak" KUFUR, "modem yine kapandı" SIKAYET). Başka çakışma yoktur.
- Bir ifade hem şikâyet hem iptal gibi görünürse IPTAL ver. İptal ve iade birlikte istenirse AYRI öbeklerdir:
  "üyeliğimi iptal edin paramı da iade edin" → "üyeliğimi iptal edin" IPTAL, "paramı da iade edin" IADE.
- IADE öbeği de cümleciktir (talep fiili dahil: "paramı iade edin" tamamı).

KURALLAR — FLAG OLMAYANLAR
- Sabırsızlık ve acele tek başına şikâyet değildir: "uzatmayın", "bekliyorum zaten", "çabuk olun", "hızlı olalım".
- Müşterinin DENEDİKLERİNİ anlatması şikâyet değildir ("modemi kapattım", "fişini çektim", "uygulamayı sildim");
  sorunun kendisi şikâyettir ("ama gene açılmadı").
- Olağan işlem ve durum bildirimi şikâyet değildir: "paketim bitmek üzere, ek paket almak istiyorum".
- Ücret/ceza hakkında BİLGİ sorusu şikâyet değildir: "ceza yok mu, bir ay daha ödeyecek miyim?".
- GEÇMİŞTE yapılmış iptali anlatmak IPTAL değildir ("geçen ay aboneliği iptal ettim"); iptal sözü ya da açık iptal
  niyeti olmayan ücret/tutar sorusu IPTAL değildir ("ne kadar çıkacağını öğrenebilir miyim").
- SIKAYET, IPTAL ve IADE için emin değilsen etiketleme. Hiçbir şey yoksa boş liste ver.
- Önceki temsilci cümlesi sadece bağlam içindir, onu etiketleme.

ÇIKTI: sadece JSON: {"flagler": [{"tur": "SIKAYET", "bas": 3, "bit": 6}]}"""

_ORNEKLER = [
    ("Nasıl yardımcı olabilirim?",
     "Merhaba, sabahtan beri internetim yok, işim gücüm yarıda kaldı. Ne zaman düzelecek?",
     [("SIKAYET", "sabahtan beri internetim yok işim gücüm yarıda kaldı")]),
    ("Başka bir isteğiniz var mı?",
     "Siparişim iptal mi oldu acaba? Bir de iptal edersem ne kadar ceza çıkar?",
     [("IPTAL", "iptal edersem ne kadar ceza çıkar")]),
    ("Modeminizi yeniden başlattınız mı?",
     "Yaptım, fişini de çektim, değişen bir şey yok. Uzatmayın, siz gerçekten beceriksizsiniz.",
     [("SIKAYET", "değişen bir şey yok"), ("KUFUR", "beceriksizsiniz")]),
    ("Kaydınızı aldım efendim.",
     "Bu salak sistem yine çöktü, böyle devam ederse aboneliğimi kesinlikle iptal edeceğim!",
     [("KUFUR", "salak"), ("SIKAYET", "sistem yine çöktü"),
      ("IPTAL", "böyle devam ederse aboneliğimi kesinlikle iptal edeceğim")]),
    ("Talebinizi iletiyorum.",
     "Ama faturam yanlış gelmiş, lütfen kontrol edin, geçen ay da aynısı olmuştu.",
     [("SIKAYET", "faturam yanlış gelmiş"), ("SIKAYET", "geçen ay da aynısı olmuştu")]),
    ("İşleminizi başlatıyorum.",
     "Ürün kırık geldi, üyeliğimi de iptal edin, paramı da hemen iade edin. Geçen seferki iadem hala yatmadı!",
     [("SIKAYET", "Ürün kırık geldi"), ("IPTAL", "üyeliğimi de iptal edin"),
      ("IADE", "paramı da hemen iade edin"), ("IADE", "Geçen seferki iadem"), ("SIKAYET", "hala yatmadı")]),
    ("Servisten ve elemanlardan memnun kaldınız mı?",
     "Yok kalmadım. Vallahi yatak yere yapışıyor, öyle dandik bir yatak.",
     [("SIKAYET", "Yok kalmadım"), ("SIKAYET", "yatak yere yapışıyor öyle dandik bir yatak")]),
]


def _aralik(kelimeler: list[str], ifade: str) -> tuple[int, int]:
    """İfadenin cümledeki kelime aralığı (noktalama tokenleri atlanır)."""
    import re as _re

    def a(k: str) -> str:
        return "".join(ch for ch in k.replace("I", "ı").replace("İ", "i").lower() if ch.isalnum())

    hedef, anahtar = [a(k) for k in ifade.split()], [a(k) for k in kelimeler]
    for i in range(len(anahtar)):
        j, n = i, 0
        while j < len(anahtar) and n < len(hedef):
            if not anahtar[j]:
                j += 1
                continue
            if anahtar[j] != hedef[n]:
                break
            j, n = j + 1, n + 1
        if n == len(hedef) and anahtar[i]:
            return i, j - 1
    raise ValueError(f"örnek öbeği cümlede yok: {ifade!r}")


def _ornekleri_kur() -> list[tuple[str, str, dict]]:
    from bilou import tokenize

    sonuc = []
    for onceki, metin, obekler in _ORNEKLER:
        kel = [t[0] for t in tokenize(metin)]
        flagler = []
        for tur, ifade in obekler:
            b, e = _aralik(kel, ifade)
            flagler.append({"tur": tur, "bas": b, "bit": e})
        sonuc.append((onceki, metin, {"flagler": flagler}))
    return sonuc


ETIKET_ORNEKLERI = _ornekleri_kur()


def numarala(kelimeler: list[str]) -> str:
    return " ".join(f"{i}:{k}" for i, k in enumerate(kelimeler))


def etiket_promptu(onceki: str | None, kelimeler: list[str]) -> str:
    return (f"Önceki temsilci cümlesi (bağlam): {onceki or '-'}\n"
            f"Müşteri: {numarala(kelimeler)}\nSadece JSON döndür.")


ETIKET_SEMASI = {
    "type": "object",
    "properties": {
        "flagler": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tur": {"type": "string", "enum": list(ETIKETLER)},
                    "bas": {"type": "integer", "minimum": 0},
                    "bit": {"type": "integer", "minimum": 0},
                    "metin": {"type": "string"},
                },
                "required": ["tur", "bas", "bit", "metin"],
            },
        }
    },
    "required": ["flagler"],
}


# ---------------------------------------------------------------- 2b. toplu etiket (ücretsiz kotada istek tasarrufu)

TOPLU_ETIKET_SISTEM = ETIKET_SISTEM.split("ÇIKTI:")[0] + """TOPLU GİRDİ
Sana birden çok müşteri cümlesi verilir: her biri "[n]" ile numaralı, kendi bağlamı ve kendi kelime numaralarıyla.
Her cümleyi AYRI etiketle; kelime numaraları o cümlenin kendi numaralarıdır. Hiçbir cümleyi atlama; flag yoksa boş liste ver.

Her öbek için "metin" alanına bas..bit arasındaki kelimeleri AYNEN yaz (kontrol için; numarayla uyuşmalı).

ÇIKTI: sadece JSON: {"cumleler": [{"no": 1, "flagler": [{"tur": "SIKAYET", "bas": 3, "bit": 6, "metin": "..."}]}, {"no": 2, "flagler": []}]}"""


def toplu_etiket_promptu(ogeler: list[tuple[str | None, list[str]]]) -> str:
    parcalar = [f"[{i}] Önceki temsilci cümlesi (bağlam): {onceki or '-'}\n    Müşteri: {numarala(kel)}"
                for i, (onceki, kel) in enumerate(ogeler, 1)]
    return "\n".join(parcalar) + f"\nToplam {len(ogeler)} cümle. Sadece JSON döndür."


TOPLU_ETIKET_SEMASI = {
    "type": "object",
    "properties": {
        "cumleler": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"no": {"type": "integer", "minimum": 1}, "flagler": ETIKET_SEMASI["properties"]["flagler"]},
                "required": ["no", "flagler"],
            },
        }
    },
    "required": ["cumleler"],
}


def json_ayikla(cevap: str) -> dict:
    """LLM cevabından JSON'u çıkarır (```json bloklarını da tolere eder)."""
    bas, bit = cevap.find("{"), cevap.rfind("}")
    if bas == -1 or bit == -1:
        raise ValueError("cevapta JSON yok")
    return json.loads(cevap[bas: bit + 1])
