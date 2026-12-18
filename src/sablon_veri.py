"""Şablonla, LLM'siz, etiketi KESİN küçük veri: gerçek çağrıda kaçan üç kalıp için.

1. Memnuniyet / çözüm sorusuna olumsuz kısa cevap → ŞİKAYET ("memnun kaldınız mı?" → "yok, kalmadım").
   Olumlu cevap → flag yok (model her kısa cevabı şikâyet sanmasın).
2. Ürünü argo sıfatla kötüleme → ŞİKAYET, KÜFÜR değil ("öyle dandik bir yatak").
3. Daha önce şikâyet ettiğini söyleme → ŞİKAYET ("şikâyette bulundum").
v4 kuralları (10.12, test2 hata çözümlemesi; K-018…K-022):
4. Sorun bildiren açılış → ŞİKAYET ("fatura konusunda bir sorunum var", "poliçemde bi sıkıntı var").
5. Çözülmeyen sorun → ŞİKAYET ("denedim hâlâ aynı", "işlem tamamlanamadı diyor").
6. Koşullu iptal tehdidi → İPTAL, koşul dahil ("bir daha böyle olursa başka yere geçerim"); kısa emir "kapatın".
7. Dolaylı iade ve değişim → İADE ("o da iade edilmeli", "yenisiyle değiştirin").
8. Hizmeti kötüleme → ŞİKAYET, KÜFÜR değil ("rezalet", "iki paralık hizmet").
9. Ücret/iptal/iade BİLGİ sorusu → flag yok ("ceza yok mu", "iade politikanız nedir").
v6 (10.12, altın test2 hataları): «iptal» kelimesi geçmeyen gitme niyeti İPTAL'dir ("başka bankaya geçmeyi düşünüyorum",
"bir daha sizden almam", "sizden vazgeçiyorum"); şikâyet cümlesinin SONUNDAKİ kısa talep ayrı öbektir
("ürün bozuk çıktı, iade istiyorum hemen" → ŞİKAYET + İADE); sorun açılışları daha çeşitli; olumsuz kalıp
("kapatmak istemiyorum", "beni rahatsız etmeyin") flag değildir.
v7 (16.12, olumsuzluk testi: olumsuz cümlelerin %36'sına flag kondu): geniş olumsuz kalıplar flag değildir
("iptal etmeyi düşünmüyorum", "iade talebim yok", "şikayetçi değilim", "bir sorun olmadı", "kesinti yaşamadım");
arkasına eklenen açıklama da O ("... sadece bilgi almak istedim"); olumsuz + "ama" + gerçek sorun → yalnız sorun
ŞİKAYET; koşullu şikâyet tehdidi ŞİKAYET, koşullu iade İADE (koşul dahil); kısa iade talepleri İADE.
v8 (17.12, olumsuzluk set 3 ve benchmark; K-037): bekleyen/yapılmamış iade-iptal artık talep IADE/IPTAL + sitem
ŞİKAYET ("iade talebim | hala sonuçlanmadı"); talep fiildeyse cümleciğin tamamı IADE/IPTAL ("ücretim hala geri
ödenmedi"); tamamlanmış iade/iptal flag değil. Ayrıca kibar istek kipleri ("kapatabilir misiniz", "sonlandıralım
artık"), "iade" kelimesi geçmeyen iade ("ürünü size geri yolluyorum"), kısa durum şikâyetleri ("tarife yanlış
uygulanmış") ve özneli koşullu şikâyet ("teknisyen yine gelmezse bakanlığa yazarım").
v9 (17.12, v8b+v8c olumsuzluk set 2–4 kaçırılanları): ayrılma isteği ("tarifeden çıkmak istiyorum"), ettirgen istek
("hattımı kapattırmak istiyorum", "aboneliği iptal ettirmek istiyorum"), "bitirelim / bırakalım" kipleri; nesneli geri
gönderme ("ceketi geri yollayacağım", "beğenmedim kargoyla geri göndereceğim"); edilgen bekleyen iade/iptal ("param hala
iade edilmedi"); koşullu iptal tehdidi özneli ve nesneli ("faturam yine yüksek gelirse hattımı kapatırım"); "defolu"
düz anlamda (O ya da ŞİKAYET, KÜFÜR değil); hizmet/kurulum durum şikâyetleri.
v7 kalıpları --surum 7, v8 --surum 8, v9 --surum 9 (varsayılan) ile eklenir; --surum 6/7 eski verileri aynen üretir. Olumsuzluk testindeki cümleler
(src/olumsuzluk_olc.py) bu kalıplarla birebir üretilmez (tests/test_sablon_veri.py denetler).

Gemini bu kalıpları ya hiç etiketlemedi ya da halk ağzında bozuk Türkçe yazdı; şablon verisi az ama temiz.
Her örnek iki sıralık bir "diyalog": temsilci (bağlam) + müşteri; bağlamlı model önceki sırayı görür.

    python src/sablon_veri.py --cikti data/bilou/sablon.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import tokenize  # noqa: E402

MEMNUN_SORU = [
    "Servisten ve elemanlardan memnun kaldınız mı?", "Hizmetimizden memnun kaldınız mı?",
    "Teknisyenimizden memnun kaldınız mı?", "Ürünümüzden memnun musunuz?", "Kurulumdan memnun kaldınız mı?",
    "Aldığınız hizmetten memnun kaldınız mı?", "Anketimiz için soruyorum, memnun kaldınız mı?",
    "Gelen ekipten memnun kaldınız mı?",
]
MEMNUN_OLUMSUZ = [
    "yok kalmadım", "hiç memnun kalmadım", "memnun değilim", "hiç memnun değilim", "kalmadım", "hayır kalmadım",
    "maalesef memnun kalmadım", "pek memnun kalmadım", "yok yok kalmadım", "hiç de memnun değilim",
    "memnun kalmadım", "yok hiç memnun değilim",
]
COZUM_SORU = [
    "Sorununuz çözüldü mü?", "Arıza giderildi mi?", "Şikâyetiniz giderildi mi?", "Talebiniz sonuçlandı mı?",
    "Cihazınız şu an çalışıyor mu?",
]
COZUM_OLUMSUZ = [
    "çözülmedi", "hâlâ çözülmedi", "yok çözülmedi", "giderilmedi", "hayır hâlâ aynı", "olmadı", "hiç olmadı",
    "yok hâlâ bozuk", "sonuçlanmadı", "hâlâ çalışmıyor",
]
OLUMLU = [
    "evet memnun kaldım", "evet kaldım", "memnunum teşekkürler", "gayet memnunum", "evet çözüldü",
    "sağ olun çözüldü", "evet gayet iyiydi", "evet çalışıyor", "evet sorun kalmadı", "memnun kaldım sağ olun",
]
ONEK = ["", "vallahi", "valla", "hanımefendi", "kızım", "evladım", "bacım", "abi", "ya"]
SONEK = ["", "vallahi", "efendim", "kardeşim", "bacım"]

URUNLER = ["yatak", "ürün", "makine", "telefon", "koltuk", "cihaz", "kombi", "buzdolabı", "baza", "televizyon"]
SIFATLAR = ["dandik", "çürük", "iki paralık", "kalitesiz", "zırt pırt bozulan", "derme çatma", "berbat"]
KALIPLAR = ["öyle {s} bir {u}", "bu {u} çok {s}", "{u} {s} çıktı", "sizin {u} {s}", "aldığım {u} {s} çıktı",
            "{u} {r} öyle {s} bir {u}", "{u} {r} çok {s}"]
GENEL_BAGLAM = ["Anladım, dinliyorum.", "Evet efendim, buyurun.", "Nasıl yardımcı olabilirim?",
                "Peki, devam edin lütfen.", "Hangi ürünle ilgili?"]
SIKAYET_ETTIM = ["şikâyette bulundum", "şikâyet ettim", "tüketiciye şikâyet ettim", "kaç kere şikâyet ettim",
                 "şikâyet yazdım", "şikâyetlerde bulundum", "şikâyet ettim ama dönen olmadı", "şikâyete yazdım"]
SORUNLAR = ["yere yapışıyor", "iki günde bozuldu", "hep ses yapıyor", "çalışmıyor", "üstünde duramıyoruz",
            "bir haftada çöktü"]
SIKAYET_ONCE = ["ben telefonu açtım", "daha önce", "geçen hafta", "", "ben aradım"]


def satir(sid: str, konusmaci: str, onek: str, obek: str, sonek: str, tur: str | None) -> dict:
    """onek + öbek + sonek; yalnız öbek etiketlenir (tur None ise hepsi O)."""
    on = [t[0] for t in tokenize(onek)] if onek else []
    ob = [t[0] for t in tokenize(obek)]
    so = [t[0] for t in tokenize(sonek)] if sonek else []
    if tur is None:
        et = ["O"] * len(ob)
    elif len(ob) == 1:
        et = [f"U-{tur}"]
    else:
        et = [f"B-{tur}"] + [f"I-{tur}"] * (len(ob) - 2) + [f"L-{tur}"]
    return {"id": sid, "konusmaci": konusmaci, "tokenler": on + ob + so,
            "etiketler": ["O"] * len(on) + et + ["O"] * len(so), "kaynak": "sablon"}


KONULAR = ["fatura", "poliçem", "siparişim", "internetim", "hattım", "kartım", "aboneliğim", "kargom", "modemim",
           "hesabım", "ödemem", "faturam", "randevum", "sigortam"]
SORUN_ACILIS = ["{k} ile ilgili bir sorunum var", "{k} konusunda bir sorun var", "{k} ile ilgili bi sıkıntı var",
                "{k} da bir sorun var", "{k} ile ilgili bir problem yaşıyorum", "bir sürü sorun var",
                "{u} bir haftadır çalışmıyor", "{u} çalışmıyor", "{u} bozuldu", "{k} hâlâ gelmedi",
                "{k} ile ilgili sorun yaşıyorum"]
ACILIS_BAGLAM = ["İyi günler, müşteri hizmetleri, nasıl yardımcı olabilirim?", "Merhaba, size nasıl yardımcı olabilirim?",
                 "İyi günler, ben Ayşe, sorununuz nedir?", "Hoş geldiniz, nasıl yardımcı olabilirim?"]
ACILIS_ONEK = ["merhaba", "aleyküm selam", "iyi günler", "selam", "merhaba ben ahmet", "kızım", "evladım", ""]
DENEME_SORU = ["Modemi yeniden başlatmayı denediniz mi?", "Uygulamayı kapatıp açtınız mı?",
               "Tekrar denediniz mi?", "Ayarları kontrol ettiniz mi?"]
COZULMEDI = ["denedim hâlâ aynı", "yaptım ama hâlâ aynı", "hâlâ olmuyor", "işlem tamamlanamadı diyor",
             "yine aynı hata çıkıyor", "denedim ama yine olmadı", "hâlâ bağlanmıyor"]
KOSUL = ["bir daha böyle olursa", "aynı sorun devam ederse", "bu böyle giderse", "bir daha olursa",
         "yine olursa", "düzelmezse", "bu hafta içinde çözülmezse"]
TEHDIT = ["başka yere geçerim", "kesin iptal ederim", "aboneliği kapatırım", "başka firmaya geçeceğim",
          "hattımı taşırım", "üyeliğimi iptal ederim", "sözleşmeyi feshederim"]
KAPAT_SORU = ["Hesabınızı kapatmamı mı istiyorsunuz?", "Aboneliğinizi sonlandırayım mı?", "Hattınızı kapatalım mı?"]
KAPAT_CEVAP = ["kapatın", "evet kapatın", "iptal edin", "evet iptal edin", "kapatın gitsin"]
IADE_BAGLAM = ["Fazla çekilen tutarı kontrol ettim.", "Ürününüzle ilgili kaydınızı açtım.",
               "Hatalı tahsilatı görüyorum.", "Siparişiniz hasarlı gelmiş, anlıyorum."]
IADE_DOLAYLI = ["o da iade edilmeli", "fazla çekilen tutar geri ödenmeli", "hemen geri ödeyin",
                "iade yaparsanız bir bakarım", "paranın geri yatırılması lazım", "o ücret iade edilsin",
                "ürünün değiştirilmesini istiyorum", "yenisiyle değiştirin", "bunu değiştirmenizi istiyorum",
                "değişim yapın", "ürünü yenisiyle değiştirmek istiyorum"]
HIZMET_KOTU = ["rezalet", "bu ne rezalet", "rezalet bir hizmet", "berbat bir hizmet", "iki paralık hizmet",
               "hizmetiniz berbat", "tam bir rezalet"]
FIRMALAR = ["bankaya", "platforma", "operatöre", "firmaya", "şirkete", "uygulamaya", "siteye", "sigorta şirketine"]
GITME = ["başka bir {f} geçmeyi düşünüyorum", "başka {f} geçeceğim", "başka bir {f} geçiyorum",
         "bir daha sizden alışveriş yapmam", "bir daha bu firmadan hizmet almayacağım", "bir daha sizi tercih etmem",
         "sizden vazgeçiyorum", "sizden vazgeçmek zorunda kalıyorum", "bir daha gelmem", "ben de bir daha gelmeyeyim",
         "hizmetinizi istemiyorum artık", "bu hizmetten vazgeçmek istiyorum", "aboneliği bırakacağım",
         "sözleşmeyi yenilemeyeceğim", "bir daha asla sizden almam"]
SORUN_ACILIS2 = ["{x} hata veriyor", "{x} sürekli hata veriyor", "fatura çok yüksek çıkmış", "faturam çok yüksek geldi",
                 "bu tutar çok yüksek görünüyor", "bu ay fatura fazla gelmiş", "{x} açılmıyor", "{x} donuyor",
                 "ödeme yapamıyorum", "kartım çekmiyor", "siparişimde bir sorun var", "hesabımda bir sorun var",
                 "bir sürü sorun var", "bir sorun yaşıyorum", "işlem tamamlanamadı diyor", "{x} bağlanmıyor"]
NESNE = ["uygulama", "uygulamanız", "internet", "modem", "site", "telefon", "sistem", "ekran", "televizyon"]
SIKAYET_KISA = ["ürün hatalı çıktı", "ürün bozuk geldi", "kargo hâlâ gelmedi", "fazla ücret çekilmiş",
                "paket eksik geldi", "cihaz çalışmıyor"]
TALEP_IADE = ["iade istiyorum hemen", "paramı geri istiyorum", "iade edin", "ücretimi iade edin"]
TALEP_IPTAL = ["iptal edin", "kapatın", "aboneliğimi iptal edin"]
OLUMSUZ_O = ["kapatmak istemiyorum", "iptal etmek istemiyorum", "beni rahatsız etmeyin", "bir daha aramayın lütfen",
             "iade istemiyorum sadece bilgi almak istiyorum", "hesabımı kapatmayın"]
BILGI_SORU = ["ceza yok mu", "bir ay daha ödeyecek miyim", "iade politikanız nedir", "siparişim iptal mi oldu",
              "faturam ne zaman gelir", "taahhüt ne zaman bitiyor", "iade ne kadar sürer acaba"]

# v7: olumsuzluk / koşul / kısa iade
NEG_IPTAL = ["iptal etmeyi düşünmüyorum", "iptal niyetim yok", "iptal talebim yok", "aboneliğimi bırakmıyorum",
             "hattımı kapattırmayacağım", "üyeliği sonlandırmayın", "sözleşmeyi bozmak istemiyorum",
             "kapatmayı düşünmüyorum", "hesabımı kapatmak istemiyorum", "poliçeyi iptal etmek istemiyorum",
             "iptal ettirmeyeceğim", "aboneliğimden vazgeçmiyorum", "başka yere geçmeyeceğim",
             "sizden ayrılmayı düşünmüyorum", "iptal etmeyin", "iptal ettirmek istemedim"]
NEG_IADE = ["iade etmeyi düşünmüyorum", "geri yollamayacağım", "ürünü iade etmeyeceğim", "iade istemiyorum",
            "para iadesi istemiyorum", "geri ödeme talep etmiyorum", "iade talebinde bulunmayacağım", "iade kaydı açmayın",
            "ürünü geri göndermeyeceğim", "iadeye gerek yok", "iade yapmayın", "iade talebim yok"]
NEG_SIKAYET = ["bir sorun yok", "hiçbir sorun yaşamıyorum", "şikayetim yok", "şikayet etmiyorum", "şikayetçi değilim",
               "bir problem yaşamadım", "her şey yolunda", "hiç sıkıntı olmadı", "herhangi bir arıza yok",
               "kesinti yaşamadım", "hata almadım", "faturada yanlışlık yok", "zamanında geldi", "sorunsuz çalışıyor",
               "gayet iyi çalışıyor", "teslimatta bir sıkıntı olmadı", "bir şikayet için aramıyorum",
               "herhangi bir hata görmedim"]
NEG_ONEK = ["", "", "merak etmeyin", "hayır", "yok", "bakın", "valla", "şimdilik", "ben"]
NEG_SONEK = ["", "", "sadece bilgi almak istedim", "sadece bir şey soracaktım", "adresimi güncelleyecektim",
             "teşekkür ederim", "sadece faturamı istiyorum", "bir soru soracaktım", "yanlış anlaşılmasın",
             "memnunum", "devam etsin", "kalsın böyle", "numaramı güncelleyin yeter"]
NEG_BAGLAM = GENEL_BAGLAM + ["Bir sorun mu yaşadınız?", "İptal talebiniz mi var?", "İade mi yapmak istiyorsunuz?",
                             "Şikâyet kaydı oluşturayım mı?"]
KOSUL2 = KOSUL + ["bu iş uzarsa", "kimse ilgilenmezse", "bir daha yaşarsam", "yarın da olursa"]
SIKAYET_TEHDIT = ["şikayet edeceğim", "sizi şikayet ederim", "tüketici hakem heyetine başvuracağım",
                  "şikayetçi olacağım", "şikayet yazacağım", "her yere şikayet ederim", "resmi şikayette bulunurum",
                  "şikayet sitesine yazarım"]
KOSUL_IADE = ["çalışmazsa", "yine bozulursa", "beğenmezsem", "kusurlu çıkarsa", "teslim edilmezse", "düzelmezse",
              "değiştirilmezse", "bir daha arıza verirse"]
IADE_TEHDIT = ["iade ederim", "ürünü geri gönderirim", "paramı geri isterim", "iade talep edeceğim", "geri yollarım",
               "iade edeceğim", "para iadesi isterim"]
IADE_KISA = ["iade sürecini başlatmanızı istiyorum", "iade kaydı açar mısınız", "ürünü size geri yollayacağım",
             "bunu geri göndermek istiyorum", "iadesini yapmak istiyorum", "iade edeceğim bunu",
             "geri iade etmek istiyorum", "iade için kargo kodu verin", "ürünü geri gönderip paramı alacağım",
             "iadeyi başlatın", "parayı iade etmenizi istiyorum"]


# v8: bekleyen iade/iptal, kibar istek, kelimesiz iade, durum şikâyeti, özneli koşul (K-037)
IADE_TALEP_NP = ["iade talebim", "iadem", "para iadem", "ücret iadem", "iade kaydım", "değişim talebim",
                 "geri ödeme talebim", "iade işlemim", "ürün iadem"]
IPTAL_TALEP_NP = ["iptal talebim", "fesih talebim", "abonelik iptal talebim", "hat kapatma talebim",
                  "üyelik iptal isteğim", "iptal işlemim", "sözleşme fesih talebim"]
BEKLEYEN_SITEM = ["hala sonuçlanmadı", "iki haftadır bekliyor", "hala onaylanmadı", "aylardır bekliyor",
                  "bir türlü tamamlanmadı", "kaç gündür askıda", "hala çözülmedi", "on gündür yerinde sayıyor",
                  "hala beklemede", "unutulmuş galiba", "kimsenin umurunda değil"]
IPTAL_ISTEMISTIM = ["aboneliğimi iptal etmenizi istemiştim", "hattımı kapatmanızı söylemiştim",
                    "üyeliğimi sonlandırın demiştim", "geçen ay iptal talebi vermiştim", "paketi kapatın demiştim"]
IPTAL_SONRASI_SITEM = ["hala fatura kesiliyor", "hala ücret çekiliyor", "yine borç gelmiş", "hala aktif görünüyor",
                       "bu ay da para alınmış"]
IADE_FIIL = ["ücretim hala geri ödenmedi", "fazla çekilen para hala geri yatırılmadı",
             "kaç gün oldu paramı iade etmediniz", "ürünün bedeli hala hesabıma geçmedi",
             "iade tutarını hala yatırmadınız", "kesilen ücreti geri vermediniz", "değişim ürününü hala göndermediniz",
             "geri ödeme bir türlü yapılmadı"]
IPTAL_FIIL = ["aboneliğimi hala sonlandırmadınız", "üyeliğim hala kapatılmadı", "hattım bir türlü kapanmadı",
              "iptal ettirdiğim paket hala aktif", "sözleşmemi hala feshetmediniz", "hesabımı neden kapatmıyorsunuz",
              "fesih işlemini bir türlü yapmadınız"]
TAMAMLANMIS = ["iadem dün hesaba geçti", "iptal işlemi tamamlanmış", "param yatmış sorun yok", "hattım kapandı",
               "aboneliğim sonlanmış", "geri ödemem gelmiş", "değişim ürünü elime ulaştı", "üyeliğim kapatılmış"]
TAMAMLANMIS_SONEK = ["", "teşekkürler", "sağ olun", "sadece teyit için aradım", "bilginiz olsun"]
NESNE_A = ["hattımı", "aboneliğimi", "üyeliğimi", "hesabımı", "paketimi", "kartımı", "poliçemi", "sözleşmemi"]
KIBAR_IPTAL = ["{a} kapatabilir misiniz", "{a} sonlandırabilir misiniz", "{a} iptal edebilir misiniz",
               "{a} kapatmanızı rica ediyorum", "{a} sonlandırmanızı rica ederim", "{a} kapatalım artık",
               "{a} sonlandıralım artık", "{a} bugün kapatırsanız sevinirim", "{a} iptal ettirelim artık",
               "{a} feshetmek istiyorum", "iptal sürecimi başlatabilir misiniz", "kapatma işlemini başlatalım"]
KIBAR_IADE = ["ürünü size geri yolluyorum", "paketi geri postalayacağım", "kutusuyla geri teslim edeceğim",
              "bunu mağazaya geri götüreceğim", "ücretimi hesabıma geri yatırın", "paramı kartıma geri yükleyin",
              "bedelini geri alabilir miyim", "ürünü geri almanızı istiyorum", "parayı geri ödeyebilir misiniz",
              "bunu geri vermek istiyorum", "iade işlemine başlayabilir misiniz", "ürünü geri kargolayacağım"]
DURUM_SIKAYET = ["ödemem iki kere çekilmiş", "tarife yanlış uygulanmış", "montaj eksik yapılmış",
                 "teknisyen işi yarım bıraktı", "hesap özetim hatalı gelmiş", "paket yanlış tanımlanmış",
                 "indirim yansıtılmamış", "kampanya ücreti fazla alınmış", "kargo yanlış adrese gitmiş",
                 "sipariş eksik gönderilmiş", "faturaya fazladan kalem eklenmiş", "hattım haber vermeden kesilmiş",
                 # "defolu" küfür değil (17.12 lavoir: "defolu" → KÜFÜR yanlış alarmı)
                 "ürün defolu çıktı", "bana defolu mal gönderdiniz", "kutudan defolu bir cihaz çıktı"]
OZNE_KOSUL = ["teknisyen yine gelmezse", "kurye bir daha gecikirse", "bu arıza tekrarlarsa",
              "fatura yine yüksek gelirse", "temsilciniz yine kaba davranırsa", "paket yarın da ulaşmazsa",
              "kimse geri dönmezse", "bu hafta da bağlanamazsam", "ücret yine yanlış çekilirse"]
# "sık-" kökü küfür değildir (17.12 lavoir: "canımı sıktı" → KÜFÜR yanlış alarmı): can sıkıntısı ŞİKAYET'tir
CAN_SIKINTISI = ["bu iş canımı çok sıktı", "beklemekten canım sıkıldı", "bu mesele beni bayağı sıktı",
                 "yeter artık canımı sıkıyorsunuz", "sürekli aramak beni sıktı", "her seferinde canımı sıkan bir şey çıkıyor",
                 "bu kadar uğraşmak canımı sıkıyor", "açıkçası bu tavır canımı sıktı"]
SIKMA_O = ["vidayı sıkıştırdım ama yine gevşek", "musluğu sıkıca kapattım", "kemeri sıktık bu ay", "dişimizi sıkıyoruz",
           "bilgisayar sıkışmış gibi", "kart makineye sıkıştı"]
# v9 (17.12, v8b+v8c olumsuzluk ölçümü: kibar/dolaylı istek, edilgen bekleyen iade, koşullu iptal, "defolu")
AYRILMA_YER = ["tarifeden", "kampanyadan", "taahhütten", "üyelik programından", "bu planından", "ek paketten",
               "sadakat programından", "aile paketinden", "ek hattan", "premium üyelikten"]
AYRILMA = ["{y} çıkmak istiyorum", "{y} ayrılmak istiyorum", "{y} çıkarsanız sevinirim", "{y} çıkmam lazım",
           "beni {y} çıkarın", "{y} çıkış yapmak istiyorum"]
ETTIRGEN = ["{a} kapattırmak istiyorum", "{a} iptal ettirmek istiyorum", "{a} sonlandırtmak istiyorum",
            "{a} kapattıracağım", "{a} iptal ettireceğim", "{a} feshettirmek istiyorum", "{a} kapattırayım dedim"]
BITIR = ["{a} bitirelim", "{a} bırakalım artık", "{a} bu ay sonunda bitirelim", "{a} kapatalım gitsin",
         "{a} sonlandırmak istiyorum artık", "{a} yenilemek istemiyorum kapatın"]
NESNE_A2 = ["aboneliği", "üyeliği", "hesabı", "paketi", "kartı", "poliçeyi", "sözleşmeyi", "internet aboneliğimi",
            "ikinci hattımı", "dergi aboneliğimi"]
URUN_A = ["ceketi", "kulaklığı", "saati", "elbiseyi", "cihazı", "kitabı", "telefonu", "süpürgeyi", "montu",
          "tableti", "çantayı", "pantolonu"]
GERI_GONDER = ["{u} geri yollayacağım", "{u} geri göndereceğim", "{u} kargoyla geri göndereceğim",
               "{u} şubeye geri götüreceğim", "{u} size geri postalıyorum", "{u} iade edeceğim",
               "{u} kutusuyla geri yolluyorum", "{u} geri vermek istiyorum", "{u} geri iade etmek istiyorum"]
GERI_ONEK = ["beğenmedim", "olmadı", "bedeni küçük geldi", "rengi farklı", "istediğim gibi değil", "vazgeçtim",
             "uymadı", "", ""]
EDILGEN_IADE = ["{x} hala iade edilmedi", "{x} hala geri ödenmedi", "{x} hesabıma iade edilmedi",
                "{x} bir türlü geri yatırılmadı", "{x} kartıma iade edilmedi", "{x} daha geri verilmedi"]
EDILGEN_X = ["param", "ücretim", "ödemem", "kesilen tutar", "fazla çekilen ücret", "ürünün parası", "depozitom",
             "sipariş bedelim"]
EDILGEN_IPTAL = ["{a} hala kapatılmadı", "{a} bir türlü iptal edilmedi", "{a} hala sonlandırılmadı",
                 "{a} hala feshedilmedi", "{a} daha kapatılmadı"]
EDILGEN_A = ["hattım", "aboneliğim", "üyeliğim", "hesabım", "paketim", "sözleşmem", "kartım", "ek hattım"]
KOSUL_OZNE = ["faturam yine yüksek gelirse", "kesintiler devam ederse", "hız yine düşerse", "bu ay da zam gelirse",
              "bağlantı yine koparsa", "arıza bu hafta da sürerse", "çözüm bulunmazsa", "ücret yine artarsa"]
TEHDIT_IPTAL2 = ["{a} kapatırım", "{a} iptal ettiririm", "{a} bırakırım", "{a} kapatacağım", "{a} sonlandıracağım",
                 "başka operatöre geçeceğim", "{a} taşıyacağım"]
# "defolu" kusurlu demek, küfür değil (17.12 olumsuzluk set 4: "defolu ..." → KÜFÜR yanlış alarmı)
DEFOLU_O = ["defolu kapağı yenisiyle değiştirdiler sağ olun", "teknik servis defolu ekranı yeniledi",
            "defolu ürünlerde değişim süresi ne kadar", "defolu olanı mağazada değiştirdim sorun yok",
            "kargodaki defolu kutuyu geri aldılar teşekkürler", "defolu çıkan parçayı servis halletti"]
DEFOLU_SIKAYET = ["kulaklığın biri defolu", "aldığım montun fermuarı defolu", "gelen tablet ekranı defolu",
                  "ikinci kez defolu ürün geldi", "yine defolu cihaz yolladınız", "telefonun kasası defolu çıktı"]
HIZMET_DURUM = ["kurulum ekibi işi yarım bıraktı", "teknisyen kablo bağlantısını yapmadan çıktı",
                "abonelik ücreti yanlış hesaplanmış", "bedel faturaya hatalı işlenmiş", "taksitler yanlış bölünmüş",
                "servis kaydım yanlış açılmış", "randevuma kimse gelmedi", "adres bilgim yanlış girilmiş"]
# v10 (18.12, dörtlü topluluk ölçümü: bekleyen iade 14/22, koşullu şikâyet ve kısa durum şikâyeti kaçıyor)
BEKLEYEN_NP2 = [("IADE", "geri ödeme isteğim"), ("IADE", "değişim başvurum"), ("IADE", "para iadesi talebim"),
                ("IADE", "ücret iadesi başvurum"), ("IADE", "iade başvurum"), ("IADE", "değişim kaydım"),
                ("IPTAL", "kapatma başvurum"), ("IPTAL", "fesih isteğim"), ("IPTAL", "iptal başvurum"),
                ("IPTAL", "üyelik kapatma isteğim")]
BEKLEYEN_SITEM2 = ["haftalardır bekletiliyor", "kimse ilgilenmiyor", "hala sonuç yok", "bir türlü işleme alınmadı",
                   "aylardır cevapsız", "üç haftadır yanıt bekliyor", "hala dönüş olmadı", "kimse bakmadı",
                   "neden hala işlenmedi", "bir aydır askıda kaldı"]
KOSUL_SIZ = ["beni yine oyalarsanız", "bir daha telefonu yüzüme kapatırsanız", "faturamı düzeltmezseniz",
             "randevuya yine gelmezseniz", "bu ay da gecikirseniz", "bana yine yanlış bilgi verirseniz",
             "sorunu bu hafta çözmezseniz", "bir daha haber vermeden ücret keserseniz", "geri dönüş yapmazsanız",
             "beni bir daha beklemede bırakırsanız"]
TEHDIT_SIKAYET3 = ["şikayetçi olurum", "sizi yetkililere bildiririm", "hakkınızda şikayette bulunacağım",
                   "müdürünüze şikayet ederim", "tüketici hakem heyetine giderim", "şikayet sitelerine yazarım",
                   "resmi şikayet açarım", "yöneticinize şikayet edeceğim"]
DURUM_SIKAYET2 = ["kolim eksik teslim edilmiş", "taksitim yanlış hesaplanmış", "aidatım iki kez kesilmiş",
                  "kurulum ücreti fazla yansıtılmış", "ödeme planım habersiz değiştirilmiş",
                  "bonus puanlarım silinmiş", "adresim hatalı kaydedilmiş", "faturam başkasının adına çıkmış",
                  "hız paketim düşürülmüş", "iade tutarım eksik yatırılmış", "teslimat notum dikkate alınmamış",
                  "servis formu yanlış doldurulmuş", "arıza kaydım kapatılmış ama sorun duruyor",
                  "tarifem sormadan yükseltilmiş", "ürünün kutusu ezik gelmiş", "kampanya indirimi eksik uygulanmış"]
# övgü: hizmet/teknisyen/kargo kelimeleri geçen olumlu cümleler O (18.12: dörtlü model 40 övgünün 5'ini ŞİKAYET saydı)
OVGU_OZNE = ["teknisyeniniz", "kurye arkadaş", "kurulum ekibiniz", "çağrı merkeziniz", "mağazadaki görevli",
             "servis ekibi", "destek hattınız", "uygulamanız", "yeni modem", "fatura ekibiniz", "temsilci hanım",
             "temsilci bey"]
OVGU_YUKLEM = ["çok ilgiliydi", "gerçekten yardımcı oldu", "işini çok güzel yaptı", "gayet hızlıydı",
               "çok kibar davrandı", "sorunu hemen çözdü", "her şeyi tek tek anlattı", "çok düzgün çalışıyor",
               "eskisinden çok daha iyi", "beklediğimden iyi çıktı", "zamanında geldi", "çok sabırlıydı"]
OVGU_SON = ["", "teşekkürler", "sağ olsun", "memnun kaldım", "elinize sağlık", "çok sevindim"]
SIKAYET_TEHDIT2 = SIKAYET_TEHDIT + ["bakanlığa yazarım", "btk'ya şikayet ederim", "sosyal medyada paylaşırım",
                                    "tüketici derneğine giderim", "üst yönetime şikayet edeceğim"]


def uret(adet: int, tohum: int, surum: int = 10, v7_pay: float = 1.0) -> list[dict]:
    r = random.Random(tohum)
    out, n = [], 0

    def diyalog(soru: str, onek: str, obek: str, sonek: str, tur: str | None):
        nonlocal n
        did = f"sab_{n:05d}"
        n += 1
        out.append(satir(f"{did}_00", "TEMSILCI", "", soru, "", None))
        out.append(satir(f"{did}_01", "MUSTERI", onek, obek, sonek, tur))

    def memnun_olumsuz():
        if r.random() < 0.65:
            soru, cevap = r.choice(MEMNUN_SORU), r.choice(MEMNUN_OLUMSUZ)
        else:
            soru, cevap = r.choice(COZUM_SORU), r.choice(COZUM_OLUMSUZ)
        diyalog(soru, r.choice(ONEK), cevap, r.choice(SONEK), "SIKAYET")

    def olumlu():
        diyalog(r.choice(MEMNUN_SORU + COZUM_SORU), r.choice(ONEK), r.choice(OLUMLU), r.choice(SONEK), None)

    def argo():
        u, s = r.choice(URUNLER), r.choice(SIFATLAR)
        diyalog(r.choice(GENEL_BAGLAM), r.choice(ONEK), r.choice(KALIPLAR).format(u=u, s=s, r=r.choice(SORUNLAR)),
                r.choice(SONEK), "SIKAYET")

    def sikayet_ettim():
        diyalog(r.choice(GENEL_BAGLAM), r.choice(SIKAYET_ONCE), r.choice(SIKAYET_ETTIM), r.choice(SONEK), "SIKAYET")

    def sorun_acilis():
        obek = r.choice(SORUN_ACILIS).format(k=r.choice(KONULAR), u=r.choice(URUNLER))
        diyalog(r.choice(ACILIS_BAGLAM), r.choice(ACILIS_ONEK), obek, r.choice(["", "dinleyin lütfen", "yardım edin"]),
                "SIKAYET")

    def cozulmedi():
        diyalog(r.choice(DENEME_SORU), r.choice(["evet", "", "yaptım", "ya"]), r.choice(COZULMEDI), r.choice(SONEK),
                "SIKAYET")

    def kosullu():
        diyalog(r.choice(GENEL_BAGLAM + ["Sorunu çözmek için ekibimizi yönlendiriyorum."]),
                r.choice(["tamam ama", "bakın", "", "hadi ya"]), f"{r.choice(KOSUL)} {r.choice(TEHDIT)}",
                r.choice(SONEK), "IPTAL")

    def kapat():
        diyalog(r.choice(KAPAT_SORU), "", r.choice(KAPAT_CEVAP), r.choice(["", "lütfen", "bir daha aramayın"]),
                "IPTAL")

    def iade():
        diyalog(r.choice(IADE_BAGLAM), r.choice(["ayrıca", "", "bakın", "tamam"]), r.choice(IADE_DOLAYLI),
                r.choice(SONEK), "IADE")

    def hizmet_kotu():
        diyalog(r.choice(GENEL_BAGLAM), r.choice(ONEK), r.choice(HIZMET_KOTU), r.choice(SONEK), "SIKAYET")

    def gitme():
        diyalog(r.choice(GENEL_BAGLAM + ["Sorunu çözmeye çalışıyoruz.", "Size bir indirim sunabilirim."]),
                r.choice(["bakın", "", "yok", "hayır", "zaten", "vallahi"]),
                r.choice(GITME).format(f=r.choice(FIRMALAR)), r.choice(SONEK), "IPTAL")

    def acilis2():
        diyalog(r.choice(ACILIS_BAGLAM), r.choice(ACILIS_ONEK + ["acele ediyorum", "bakın"]),
                r.choice(SORUN_ACILIS2).format(x=r.choice(NESNE)),
                r.choice(["", "ne yapacağız", "yardım edin", "bir bakar mısınız"]), "SIKAYET")

    def sikayet_talep():  # şikâyet + sondaki kısa talep: iki ayrı öbek
        nonlocal n
        sik, tur = r.choice(SIKAYET_KISA), r.choice(["IADE", "IPTAL"])
        talep = r.choice(TALEP_IADE if tur == "IADE" else TALEP_IPTAL)
        did = f"sab_{n:05d}"
        n += 1
        out.append(satir(f"{did}_00", "TEMSILCI", "", r.choice(ACILIS_BAGLAM), "", None))
        a = satir(f"{did}_01", "MUSTERI", r.choice(["", "şey", "bakın"]), sik, "", "SIKAYET")
        b = satir("", "", "", talep, "", tur)
        out.append({**a, "tokenler": a["tokenler"] + b["tokenler"], "etiketler": a["etiketler"] + b["etiketler"]})

    def olumsuz():
        diyalog(r.choice(GENEL_BAGLAM + ["Hesabınızı kapatmamı ister misiniz?"]), r.choice(["", "yok", "hayır"]),
                r.choice(OLUMSUZ_O), "", None)

    def bilgi():
        diyalog(r.choice(GENEL_BAGLAM), r.choice(["", "peki", "bir de"]), r.choice(BILGI_SORU), "", None)

    def olumsuz_genis():  # v7: olumsuz iptal / iade / şikâyet → hepsi O
        obek = r.choice(r.choice([NEG_IPTAL, NEG_IADE, NEG_SIKAYET]))
        diyalog(r.choice(NEG_BAGLAM), r.choice(NEG_ONEK), obek, r.choice(NEG_SONEK), None)

    def olumsuz_ama_sikayet():  # v7: "iptal etmek istemiyorum ama ..." → yalnız sorun ŞİKAYET
        nonlocal n
        did = f"sab_{n:05d}"
        n += 1
        out.append(satir(f"{did}_00", "TEMSILCI", "", r.choice(NEG_BAGLAM), "", None))
        a = satir(f"{did}_01", "MUSTERI", r.choice(NEG_ONEK), r.choice(NEG_IPTAL + NEG_IADE), "ama", None)
        sorun = r.choice(SIKAYET_KISA + [x.format(x=r.choice(NESNE)) for x in SORUN_ACILIS2])
        b = satir("", "", "", sorun, r.choice(["", "", "bunu çözün"]), "SIKAYET")
        out.append({**a, "tokenler": a["tokenler"] + b["tokenler"], "etiketler": a["etiketler"] + b["etiketler"]})

    def kosullu_sikayet():  # v7: koşul dahil ŞİKAYET
        diyalog(r.choice(GENEL_BAGLAM + ["Ekibimiz en kısa sürede dönecek."]), r.choice(["", "bakın", "tamam ama"]),
                f"{r.choice(KOSUL2)} {r.choice(SIKAYET_TEHDIT)}", r.choice(SONEK), "SIKAYET")

    def kosullu_iade():  # v7: koşul dahil İADE
        diyalog(r.choice(IADE_BAGLAM + GENEL_BAGLAM), r.choice(["", "bakın", "tamam ama", "o zaman"]),
                f"{r.choice(KOSUL_IADE)} {r.choice(IADE_TEHDIT)}", r.choice(SONEK), "IADE")

    def iade_kisa():  # v7: kısa iade talebi
        diyalog(r.choice(IADE_BAGLAM + GENEL_BAGLAM), r.choice(["", "tamam", "bakın", "o zaman", "yanlış ürün geldi"]),
                r.choice(IADE_KISA), r.choice(["", "lütfen", "efendim"]), "IADE")

    def iki_obek(baglam: str, onek: str, ilk: str, ilk_tur: str | None, ikinci: str, ikinci_tur: str | None,
                 sonek: str = ""):
        nonlocal n
        did = f"sab_{n:05d}"
        n += 1
        out.append(satir(f"{did}_00", "TEMSILCI", "", baglam, "", None))
        a = satir(f"{did}_01", "MUSTERI", onek, ilk, "", ilk_tur)
        b = satir("", "", "", ikinci, sonek, ikinci_tur)
        out.append({**a, "tokenler": a["tokenler"] + b["tokenler"], "etiketler": a["etiketler"] + b["etiketler"]})

    def bekleyen_ayrik():  # v8: talep (isim öbeği / ayrı cümlecik) IADE/IPTAL + sitem ŞİKAYET
        bag = r.choice(GENEL_BAGLAM + ACILIS_BAGLAM)
        on = r.choice(["", "bakın", "merhaba", "ya", "kızım"])
        x = r.random()
        if x < 0.45:
            iki_obek(bag, on, r.choice(IADE_TALEP_NP), "IADE", r.choice(BEKLEYEN_SITEM), "SIKAYET", r.choice(SONEK))
        elif x < 0.8:
            iki_obek(bag, on, r.choice(IPTAL_TALEP_NP), "IPTAL", r.choice(BEKLEYEN_SITEM), "SIKAYET", r.choice(SONEK))
        else:
            iki_obek(bag, on, r.choice(IPTAL_ISTEMISTIM), "IPTAL", r.choice(IPTAL_SONRASI_SITEM), "SIKAYET",
                     r.choice(SONEK))

    def bekleyen_fiil():  # v8: talep fiilde → cümleciğin tamamı IADE/IPTAL
        tur = r.choice(["IADE", "IPTAL"])
        diyalog(r.choice(GENEL_BAGLAM + IADE_BAGLAM), r.choice(["", "bakın", "ya", "hanımefendi"]),
                r.choice(IADE_FIIL if tur == "IADE" else IPTAL_FIIL), r.choice(SONEK), tur)

    def tamamlanmis():  # v8: tamamlanmış iade/iptal → O
        diyalog(r.choice(GENEL_BAGLAM + NEG_BAGLAM), r.choice(["", "merhaba", "evet"]), r.choice(TAMAMLANMIS),
                r.choice(TAMAMLANMIS_SONEK), None)

    def kibar_istek():  # v8: kibar emir / rica / öneri kipi; "iade" kelimesi geçmeyen iade
        if r.random() < 0.55:
            diyalog(r.choice(GENEL_BAGLAM + ["Başka bir talebiniz var mı?"]), r.choice(["", "o zaman", "tamam", "bakın"]),
                    r.choice(KIBAR_IPTAL).format(a=r.choice(NESNE_A)), r.choice(["", "lütfen", "efendim"]), "IPTAL")
        else:
            diyalog(r.choice(IADE_BAGLAM + GENEL_BAGLAM), r.choice(["", "o zaman", "tamam", "beğenmedim"]),
                    r.choice(KIBAR_IADE), r.choice(["", "lütfen", "efendim"]), "IADE")

    def durum_sikayet():  # v8: kısa durum bildiren şikâyet
        diyalog(r.choice(ACILIS_BAGLAM + GENEL_BAGLAM), r.choice(ACILIS_ONEK), r.choice(DURUM_SIKAYET),
                r.choice(["", "bakar mısınız", "ne olacak şimdi"]), "SIKAYET")

    def can_sikintisi():  # v8: "canımı sıktı" ŞİKAYET, KÜFÜR değil; "sık-" fiili düz anlamda O
        if r.random() < 0.6:
            diyalog(r.choice(GENEL_BAGLAM + ACILIS_BAGLAM), r.choice(["", "ya", "valla", "bakın"]),
                    r.choice(CAN_SIKINTISI), r.choice(SONEK), "SIKAYET")
        else:
            diyalog(r.choice(DENEME_SORU + GENEL_BAGLAM), r.choice(["", "evet", "şey"]), r.choice(SIKMA_O), "", None)

    def ozne_kosul():  # v8: özneli koşul + şikâyet tehdidi (koşul dahil)
        diyalog(r.choice(GENEL_BAGLAM + ["Ekibimiz en kısa sürede dönecek."]), r.choice(["", "bakın", "tamam ama"]),
                f"{r.choice(OZNE_KOSUL)} {r.choice(SIKAYET_TEHDIT2)}", r.choice(SONEK), "SIKAYET")

    def ayrilma_istek():  # v9: ayrılma, ettirgen, "bitirelim" → IPTAL
        x = r.random()
        if x < 0.35:
            obek = r.choice(AYRILMA).format(y=r.choice(AYRILMA_YER))
        elif x < 0.7:
            obek = r.choice(ETTIRGEN).format(a=r.choice(NESNE_A + NESNE_A2))
        else:
            obek = r.choice(BITIR).format(a=r.choice(NESNE_A + NESNE_A2))
        diyalog(r.choice(GENEL_BAGLAM + ACILIS_BAGLAM + ["Başka bir talebiniz var mı?"]),
                r.choice(["", "artık", "o zaman", "tamam", "bakın", "ben"]), obek, r.choice(["", "lütfen", "efendim"]),
                "IPTAL")

    def geri_gonderme():  # v9: nesneli geri gönderme → IADE (gerekçe öneki O)
        diyalog(r.choice(IADE_BAGLAM + GENEL_BAGLAM), r.choice(GERI_ONEK),
                r.choice(GERI_GONDER).format(u=r.choice(URUN_A)), r.choice(["", "lütfen", "bilginiz olsun"]), "IADE")

    def edilgen_bekleyen():  # v9: edilgen bekleyen iade/iptal → cümleciğin tamamı IADE/IPTAL (K-037)
        if r.random() < 0.6:
            diyalog(r.choice(GENEL_BAGLAM + IADE_BAGLAM), r.choice(["", "bakın", "ya", "hanımefendi"]),
                    r.choice(EDILGEN_IADE).format(x=r.choice(EDILGEN_X)), r.choice(SONEK), "IADE")
        else:
            diyalog(r.choice(GENEL_BAGLAM), r.choice(["", "bakın", "ya", "beyefendi"]),
                    r.choice(EDILGEN_IPTAL).format(a=r.choice(EDILGEN_A)), r.choice(SONEK), "IPTAL")

    def kosullu_iptal2():  # v9: özneli koşul + nesneli iptal tehdidi → IPTAL, koşul dahil
        diyalog(r.choice(GENEL_BAGLAM + ["Sorunu çözmek için ekibimizi yönlendiriyorum."]),
                r.choice(["", "bakın", "tamam ama", "valla"]),
                f"{r.choice(KOSUL_OZNE)} {r.choice(TEHDIT_IPTAL2).format(a=r.choice(NESNE_A + NESNE_A2))}",
                r.choice(SONEK), "IPTAL")

    def defolu():  # v9: "defolu" düz anlam: tamamlanmış/soru O, kusur bildirimi ŞİKAYET
        if r.random() < 0.5:
            diyalog(r.choice(GENEL_BAGLAM + NEG_BAGLAM), r.choice(["", "evet", "merhaba"]), r.choice(DEFOLU_O), "",
                    None)
        else:
            diyalog(r.choice(ACILIS_BAGLAM + GENEL_BAGLAM), r.choice(ACILIS_ONEK), r.choice(DEFOLU_SIKAYET),
                    r.choice(["", "ne yapacağız", "bakar mısınız"]), "SIKAYET")

    def hizmet_durum():  # v9: hizmet/kurulum durum şikâyeti
        diyalog(r.choice(ACILIS_BAGLAM + GENEL_BAGLAM), r.choice(ACILIS_ONEK), r.choice(HIZMET_DURUM),
                r.choice(["", "bakar mısınız", "ne olacak şimdi"]), "SIKAYET")

    def bekleyen_ayrik2():  # v10: başka talep adları ve sitemleri (talep IADE/IPTAL + sitem ŞİKAYET, K-037)
        tur, np = r.choice(BEKLEYEN_NP2)
        iki_obek(r.choice(GENEL_BAGLAM + ACILIS_BAGLAM), r.choice(["", "bakın", "ya", "merhaba", "valla"]),
                 np, tur, r.choice(BEKLEYEN_SITEM + BEKLEYEN_SITEM2), "SIKAYET", r.choice(SONEK))

    def kosullu_sikayet2():  # v10: ikinci kişili koşul + şikâyet tehdidi → ŞİKAYET (koşul dahil)
        diyalog(r.choice(GENEL_BAGLAM + ["Ekibimiz en kısa sürede dönecek.", "Kaydınızı oluşturdum."]),
                r.choice(["", "bakın", "tamam ama", "ama"]),
                f"{r.choice(KOSUL_SIZ + OZNE_KOSUL)} {r.choice(TEHDIT_SIKAYET3 + SIKAYET_TEHDIT2)}",
                r.choice(SONEK), "SIKAYET")

    def ovgu():  # v10: hizmet/kişi övgüsü → O (şikâyet kelimeleri geçse de: "hizmet", "teknisyen", "kargo")
        diyalog(r.choice(MEMNUN_SORU + GENEL_BAGLAM + COZUM_SORU), r.choice(["", "evet", "valla", "açıkçası"]),
                f"{r.choice(OVGU_OZNE)} {r.choice(OVGU_YUKLEM)}", r.choice(OVGU_SON), None)

    def durum_sikayet2():  # v10: kısa, edilgen durum şikâyeti
        diyalog(r.choice(ACILIS_BAGLAM + GENEL_BAGLAM), r.choice(ACILIS_ONEK), r.choice(DURUM_SIKAYET2),
                r.choice(["", "bakar mısınız", "ne olacak şimdi", "bilginiz olsun"]), "SIKAYET")

    # (üretici, pay): olumsuz örneklerin payı korunur ki model her kısa cevabı / soruyu flag sanmasın
    paylar = [(memnun_olumsuz, 0.12), (olumlu, 0.09), (argo, 0.07), (sikayet_ettim, 0.04), (sorun_acilis, 0.09),
              (cozulmedi, 0.05), (kosullu, 0.07), (kapat, 0.03), (iade, 0.06), (hizmet_kotu, 0.03), (bilgi, 0.05),
              (gitme, 0.09), (acilis2, 0.10), (sikayet_talep, 0.06), (olumsuz, 0.05)]
    if surum >= 7:  # v6 paylarından SONRA: aynı tohumla v6 kısmı birebir aynı kalır; toplam adet × 1,28 diyalog
        paylar += [(f, pay * v7_pay) for f, pay in [(olumsuz_genis, 0.10), (olumsuz_ama_sikayet, 0.05),
                                                     (kosullu_sikayet, 0.05), (kosullu_iade, 0.04), (iade_kisa, 0.04)]]
    if surum >= 8:  # v7'den SONRA: aynı tohumla v6+v7 kısmı birebir aynı; toplam adet × 1,53 diyalog
        # 17.12 v8 ölçümü: kibar istek ve kısa durum şikâyeti set 4'te genellemedi (IPTAL kontrol 2/6) → payları artırıldı
        paylar += [(bekleyen_ayrik, 0.04), (bekleyen_fiil, 0.03), (tamamlanmis, 0.02), (kibar_istek, 0.08),
                   (durum_sikayet, 0.04), (ozne_kosul, 0.02), (can_sikintisi, 0.02)]
    if surum >= 9:  # v8'den SONRA: aynı tohumla v6–v8 kısmı birebir aynı; toplam adet × 1,74 diyalog
        paylar += [(ayrilma_istek, 0.06), (geri_gonderme, 0.04), (edilgen_bekleyen, 0.04), (kosullu_iptal2, 0.03),
                   (defolu, 0.02), (hizmet_durum, 0.02)]
    if surum >= 10:  # v9'dan SONRA: aynı tohumla v6–v9 kısmı birebir aynı; toplam adet × 2,0 diyalog
        # 18.12 dörtlü ölçüm: bekleyen iade 14/22, koşullu şikâyet ve kısa durum şikâyeti kaçıyor → v8'in bekleyen
        # payları da (v9 kalıpları arasında seyrelmesin diye) yeniden eklenir
        paylar += [(bekleyen_ayrik2, 0.05), (bekleyen_ayrik, 0.03), (bekleyen_fiil, 0.02), (kosullu_sikayet2, 0.05),
                   (durum_sikayet2, 0.05), (ovgu, 0.06)]
    for f, pay in paylar:
        for _ in range(round(adet * pay)):
            f()
    for x in out:
        if r.random() < 0.6:
            x["tokenler"] = [t.replace("â", "a").replace("î", "i").replace("û", "u") for t in x["tokenler"]]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cikti", default="data/bilou/sablon.jsonl")
    ap.add_argument("--adet", type=int, default=2000, help="diyalog (her biri temsilci + müşteri sırası)")
    ap.add_argument("--tohum", type=int, default=5)
    ap.add_argument("--surum", type=int, default=10, choices=[6, 7, 8, 9, 10],
                    help="6: v6 kalıpları; 7: + olumsuzluk/koşul; 8: + bekleyen iade/iptal, kibar istek (K-037); "
                         "9: + ayrılma/ettirgen istek, nesneli geri gönderme, edilgen bekleyen, koşullu iptal, defolu; "
                         "10: + bekleyen talep çeşitleri, ikinci kişili koşullu şikâyet, kısa durum şikâyeti")
    ap.add_argument("--v7-pay", type=float, default=1.0,
                    help="v7 kalıplarının payı çarpanı (1 = adet × 0,28 ek diyalog; 0,4 = adet × 0,11)")
    a = ap.parse_args()
    satirlar = uret(a.adet, a.tohum, a.surum, a.v7_pay)
    with Path(a.cikti).open("w", encoding="utf-8") as f:
        for s in satirlar:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(f"{len(satirlar)} sıra ({len(satirlar) // 2} diyalog) → {a.cikti}")
    for s in satirlar[1:8:2]:
        print("  ", " ".join(f"{t}/{e}" if e != "O" else t for t, e in zip(s["tokenler"], s["etiketler"])))


if __name__ == "__main__":
    main()
