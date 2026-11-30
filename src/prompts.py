"""LLM prompt'ları. Üretim iki adımda yapılır:

1. DİYALOG: LLM sadece konuşmayı yazar, etiketlemez.
2. ETİKET: Her müşteri sırası ayrı ayrı, kelimeleri NUMARALANMIŞ olarak LLM'e verilir;
   LLM metin kopyalamaz, kelime numarası döndürür (bas, bit). Böylece "flag metni bulunamadı" hatası olmaz.
   Çıktı JSON şemasıyla sınırlandırılır: tür sadece SIKAYET / IPTAL / KUFUR olabilir.
"""
from __future__ import annotations

import json

from bilou import ETIKETLER

# ---------------------------------------------------------------- 1. diyalog

DIYALOG_SISTEM = """Sen Türkçe çağrı merkezi konuşmaları yazan bir senaristsin.
Yazdığın konuşmalar, telefon görüşmelerinden şikâyet, iptal ve küfür tespit eden bir modeli eğitmek için kullanılacak.

KURALLAR
- Dil: doğal, akıcı, dil bilgisi doğru, günlük konuşma Türkçesi. Çeviri gibi duran cümleler kurma.
- Gerçek telefon konuşması gibi: kısa cümleler, yer yer "yani", "şey", "bakın", "abi", "hanımefendi" olabilir; ama ölçülü.
- Kelimeleri harf harf bölme, "..." ile kekeleme yazma (ör. "Mer... hem..." YAZMA).
- Temsilci kibar ve profesyoneldir. Müşterinin tavrı senaryoda verilir.
- Gerçek kişi, şirket veya marka adı kullanma. Kimlik no, telefon no, IBAN, kart no gibi uzun numaralar YAZMA;
  gerekirse "abone numaram elimde değil" gibi geç.
- Konuşma TEMSILCI ile başlar; TEMSILCI ve MUSTERI sırayla konuşur.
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
    "KUFUR": "müşteri sinirlenip en az bir kez hakaret etsin (ör. 'beceriksizsiniz', 'salak sistem', 'rezalet')",
}

_TUZAK = (
    "Bu bir TUZAK konuşma: müşteri gerçekte şikâyet etmesin, iptal istemesin, hakaret etmesin; "
    "AMA 'iptal', 'sorun', 'şikâyet', 'kapatmak' gibi kelimeler masum anlamda geçsin. Örnekler: "
    "'siparişim iptal mi oldu acaba?', 'geçen ay yaşadığım sorun çözüldü, teşekkür ederim', "
    "'uygulamadan nasıl şikâyet kaydı açabilirim?', 'otomatik ödemeyi kapatmak değil, kartı değiştirmek istiyorum'."
)


def diyalog_promptu(s: dict) -> str:
    if s["flagler"] == ["TUZAK"]:
        davranis = _TUZAK
    elif not s["flagler"]:
        davranis = "Sıradan bir çağrı: müşteri bilgi alsın veya bir işlem yaptırsın; şikâyet, iptal, hakaret YOK."
    else:
        davranis = "; ".join(_DAVRANIS[f] for f in s["flagler"]) + "."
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
  gecikmeye sitem ("siparişim 10 gün oldu", "bir haftadır bekliyorum"), hizmeti kötüleme ("berbat bir hizmet", "kötü hizmet veriyorsunuz").
  HAYIR: bilgi soruları ("faturam ne zaman gelir?"), sorunsuz işlem talepleri, dolgu sözcükleri ("işte", "yani"),
  tek başına anlamsız parçalar ("10 gün!").
- IPTAL: Hizmeti/aboneliği/siparişi sonlandırma isteği, niyeti, tehdidi ya da iptal etmeye yönelik soru.
  EVET: "aboneliğimi iptal etmek istiyorum", "hattımı kapatın", "başka firmaya geçeceğim", "iptal edersem ceza öder miyim".
  HAYIR: niyetsiz durum soruları ("siparişim iptal mi oldu?"), "evet", "hemen" gibi tek başına anlamsız parçalar.
- KUFUR: Küfür, argo/müstehcen söz, hakaret, aşağılama (hafif hakaret dahil): "salak", "beceriksizsiniz", "rezil",
  "gerizekalı", "manyak mısın", "nankörsünüz", "pis herifler" ve kaba küfürlerin hepsi (ör. "orospu çocuğu", "siktir").
  HEDEF FARK ETMEZ: temsilciye, şirkete, bir gruba ya da genel söylenmiş olsun, küfür/hakaret her zaman KUFUR'dur.
  Kişiyi ya da grubu aşağılayan söz SIKAYET değil KUFUR'dur ("bizim insanımız kadar pis insan yok" → KUFUR).
  Kaba küfürleri sansürleme, yumuşatma ya da atlama: bu veri küfür tespit eden bir modeli eğitmek için.
  HAYIR: sert ama hakaret içermeyen sözler ("berbat bir hizmet" → SIKAYET), sitem ve sorular ("bu kadar beklettiniz mi?").

KURALLAR
- Öbek, anlamı taşıyan EN KISA kelime aralığıdır. Baştaki/sondaki "ya", "yani", "abi", "işte" ve noktalama dahil edilmez.
- SIKAYET öbeği sorunu anlatan YÜKLEMİ de içerir; fiil dışarıda kalmaz:
  "kargoyu tam 8 gün bekledim" (✗ "kargoyu tam 8 gün"), "kartımdan aidat ücreti kesilmiş" (✗ "aidat ücreti").
- SIKAYET öbeği SORUNU anlatan kısımdır; arkasından gelen talep/rica dahil değildir:
  "internetim çok yavaş, çabuk bakın" → sadece "internetim çok yavaş".
- Sabırsızlık ve acele ifadeleri tek başına şikâyet değildir: "uzatmayın", "bekliyorum zaten", "çabuk olun".
- KUFUR öbeği sadece hakaret sözüdür; "gerçekten", "resmen", "çok" gibi pekiştiriciler dahil değildir:
  "siz gerçekten beceriksizsiniz" → sadece "beceriksizsiniz".
- Aynı sorunu anlatan art arda cümleler ayrı öbekler olabilir; ama bir cümle içinde tek sorun tek öbektir.
- Aynı kelime iki türe birden konmaz. Tek istisna: şikâyetin İÇİNDE geçen hakaret kelimesi KUFUR,
  şikâyetin geri kalanı SIKAYET olarak AYRI öbeklerdir (ör. "bu salak modem yine kapandı" → "salak" KUFUR, "modem yine kapandı" SIKAYET).
- Bir ifade hem şikâyet hem iptal gibi görünürse IPTAL ver.
- SIKAYET ve IPTAL için emin değilsen etiketleme. Hiçbir şey yoksa boş liste ver.
- Önceki temsilci cümlesi sadece bağlam içindir, onu etiketleme.

ÇIKTI: sadece JSON: {"flagler": [{"tur": "SIKAYET", "bas": 3, "bit": 6}]}"""

ETIKET_ORNEKLERI = [
    ("Nasıl yardımcı olabilirim?",
     "Merhaba, üç gündür internetim çekmiyor, ne zaman düzelecek?",
     {"flagler": [{"tur": "SIKAYET", "bas": 2, "bit": 5}]}),
    ("Başka bir isteğiniz var mı?",
     "Siparişim iptal mi oldu acaba, bir de faturam ne zaman gelir?",
     {"flagler": []}),
    ("Modeminizi yeniden başlattınız mı?",
     "Yaptım, değişen bir şey yok. Uzatmayın, siz gerçekten beceriksizsiniz.",
     {"flagler": [{"tur": "SIKAYET", "bas": 2, "bit": 5}, {"tur": "KUFUR", "bas": 11, "bit": 11}]}),
    ("Kaydınızı aldım efendim.",
     "Bu salak sistem yine çöktü, aboneliğimi iptal edin artık!",
     {"flagler": [{"tur": "KUFUR", "bas": 1, "bit": 1}, {"tur": "SIKAYET", "bas": 2, "bit": 4},
                  {"tur": "IPTAL", "bas": 6, "bit": 8}]}),
]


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
