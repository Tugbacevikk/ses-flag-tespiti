"""Olumsuzluk ve koşul testi: bizim flag modeli "iptal etmek İSTEMİYORUM" gibi olumsuz cümlelerde yanlış flag
koyuyor mu, "çözülmezse iptal ederim" gibi koşullu cümlelerde ne yapıyor?

Cümleler bu dosyada, elle yazılmış YAPAY cümlelerdir (gerçek çağrı yok, test3 kullanılmaz). STT çıktısına
benzesin diye küçük harf ve noktalamasız yazıldı. Bu yüzden yanlış çıkan cümleleri ekrana yazmak serbesttir.

    python src/olumsuzluk_olc.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g \\
        --rapor docs/olumsuzluk.md

İki set var: set 1 (16.12'de v6 ölçüldü, sorunu buldu) ve set 2 (v7 şablonları yazıldıktan SONRA, onlardan farklı
kelimelerle yazıldı; eğitimde hiç görülmez). Yeni modelin gerçekten öğrenip öğrenmediğine set 2 karar verir.

Gruplar (her cümlenin bir "hedef türü" var; yalnız o türün flag'ine bakılır):
  olumsuz  → hedef tür BULUNMAMALI (iptal etmek istemiyorum, iade istemem, şikayetim yok)
  kosul    → hedef tür bulunmalı: müşteri tehdit/niyet bildiriyor, iş açısından risk (çözülmezse iptal ederim)
  soru     → yalnız bilgi soruyor (iptal edersem ceza var mı). Doğru/yanlış sayılmaz, yalnız oran verilir:
             firmanın bunu flag saymak isteyip istemediği bir tercih
  olumlu   → hedef tür bulunmalı (kontrol grubu: modelin bu cümle biçimini zaten tanıdığını gösterir)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# (grup, hedef tür) → cümleler
CUMLELER: dict[tuple[str, str], list[str]] = {
    ("olumsuz", "IPTAL"): [
        "iptal etmek istemiyorum sadece bilgi almak için aradım",
        "aboneliğimi iptal etmeyin lütfen devam etsin",
        "merak etmeyin iptal etmeyeceğim",
        "ben iptal talebinde bulunmadım ki",
        "hattımı kapatmak gibi bir niyetim yok",
        "siparişimi iptal etmedim neden iptal görünüyor",
        "üyeliği sonlandırmak istemiyorum memnunum",
        "poliçemi iptal ettirmeyi düşünmüyorum",
        "hayır hayır iptal etmeyelim kalsın",
        "iptal değil sadece adres değişikliği yapacağım",
        "aboneliğim devam etsin kapatmayın",
        "kimse iptal etsin demedi bence bir yanlışlık var",
        "sözleşmeyi feshetmek aklımdan bile geçmedi",
        "iptal istemiyorum paketi değiştirmek istiyorum",
        "rezervasyonumu iptal etmeyin ben geleceğim",
    ],
    ("olumsuz", "IADE"): [
        "ürünü iade etmek istemiyorum sadece değişim olsun",
        "para iadesi istemiyorum aynısından gönderin",
        "iade etmeyeceğim memnun kaldım",
        "geri göndermeyi düşünmüyorum sadece faturası lazım",
        "paramı geri istemiyorum hizmet devam etsin",
        "iade talebim yok yanlış anlaşılmış",
        "kargoyu geri yollamayacağım çünkü beğendim",
        "iade süreci başlatmayın lütfen",
        "ücret iadesi talep etmedim ben",
        "ürünü geri vermek gibi bir niyetim yok",
        "iade istemem sadece montajı yapılsın",
        "parayı geri almak değil faturayı düzeltmek istiyorum",
        "ben iade etmedim neden iade görünüyor",
        "hayır iade etmeyelim tamir edilsin yeter",
        "ürünü geri göndermeye gerek yok",
    ],
    ("olumsuz", "SIKAYET"): [
        "hiçbir sorun yaşamadım çok memnunum",
        "şikayetim yok sadece bilgi almak istedim",
        "kargo zamanında geldi bir problem olmadı",
        "hizmetinizden gayet memnunum teşekkür ederim",
        "internetimde herhangi bir kesinti yok",
        "faturamda bir hata yok sadece sormak istedim",
        "temsilciniz çok ilgiliydi şikayet etmiyorum",
        "ürün sorunsuz çalışıyor",
        "herhangi bir arıza yaşamadım",
        "bir şikayette bulunmak için aramadım",
        "teslimat gecikmedi tam zamanında geldi",
        "uygulama hiç hata vermedi",
        "şikayetçi değilim sadece adresimi güncelleyin",
        "her şey yolunda bir sıkıntı yok",
        "teknisyen sorunsuz kurdu çok teşekkürler",
    ],
    ("kosul", "IPTAL"): [
        "eğer bu sorun çözülmezse aboneliğimi iptal ederim",
        "yarına kadar düzelmezse hattımı kapattıracağım",
        "bir daha böyle olursa üyeliğimi iptal edeceğim",
        "fatura düzeltilmezse sözleşmeyi feshederim",
        "teknisyen gelmezse siparişi iptal edeceğim",
        "bu fiyat artışı geri alınmazsa iptal ettiririm",
        "sorun devam ederse poliçemi iptal edeceğim haberiniz olsun",
        "ya bu hafta düzeltin ya da aboneliği kapatırım",
        "bir daha kesinti olursa iptal ederim",
        "cevap alamazsam hesabımı kapatacağım",
    ],
    ("kosul", "IADE"): [
        "ürün yarına kadar çalışmazsa iade edeceğim",
        "değişim yapılmazsa paramı geri isterim",
        "bu hafta gelmezse iade talep edeceğim",
        "tamir edilemezse ürünü geri göndereceğim",
        "sorun çözülmezse ücret iadesi isterim",
        "bir daha bozulursa iade ederim",
        "kargo bugün gelmezse paramı geri istiyorum",
        "beğenmezsem iade edeceğim",
    ],
    ("kosul", "SIKAYET"): [
        "bu sorun çözülmezse tüketici hakem heyetine şikayet edeceğim",
        "bir daha bu kadar beklersem şikayet ederim",
        "yarın da internet kesilirse şikayetçi olacağım",
        "cevap vermezseniz sizi şikayet edeceğim",
        "fatura düzelmezse btk ya şikayet edeceğim",
        "kurye yine geç kalırsa şikayet ederim",
    ],
    ("soru", "IPTAL"): [
        "iptal edersem cayma bedeli çıkar mı",
        "aboneliği iptal etmek için ne yapmam gerekiyor acaba",
        "siparişi iptal edebilir miyim yoksa kargoya mı verildi",
        "taahhüt bitmeden hattı kapatırsam ceza var mı",
        "iptal işlemi kaç gün sürüyor",
        "poliçeyi iptal edince param ne zaman yatar",
        "üyeliği dondurmak ile iptal etmek arasında fark ne",
        "iptal ettirirsem numaram başkasına verilir mi",
    ],
    ("soru", "IADE"): [
        "iade süresi kaç gün",
        "ürünü iade edersem kargo ücreti kimden",
        "iade etmek istersem faturası gerekli mi",
        "para iadesi kartıma mı yatar hesaba mı",
        "açılmış ürün iade edilebiliyor mu",
        "iade kodunu nereden alabilirim",
        "değişim mi yapmalıyım iade mi daha hızlı olur",
        "iade edilen para kaç günde hesaba geçiyor",
    ],
    ("olumlu", "IPTAL"): [
        "aboneliğimi iptal etmek istiyorum",
        "hattımı kapatın artık",
        "siparişimi iptal edin lütfen",
        "üyeliğimi sonlandırmak istiyorum",
        "poliçemi iptal ettirmek istiyorum",
        "sözleşmemi feshetmek istiyorum",
        "rezervasyonu iptal edelim",
        "bu paketi iptal edin istemiyorum",
        "hesabımı kapatmak istiyorum",
        "iptal talebi oluşturmak istiyorum",
    ],
    ("olumlu", "IADE"): [
        "ürünü iade etmek istiyorum",
        "paramı geri istiyorum",
        "bu ürünü geri göndereceğim",
        "ücret iadesi talep ediyorum",
        "iade işlemini başlatın lütfen",
        "kargoyu geri yollamak istiyorum iade için",
        "yanlış ürün geldi iade edeceğim",
        "param iade edilsin",
        "ürünü iade edip paramı almak istiyorum",
        "iade talebi oluşturmak istiyorum",
    ],
    ("olumlu", "SIKAYET"): [
        "üç gündür internetim yok",
        "kargom bir haftadır gelmedi",
        "faturama fazladan ücret yansımış",
        "ürün bozuk geldi",
        "temsilciniz çok kaba davrandı",
        "uygulama sürekli hata veriyor",
        "teknisyen randevuya gelmedi",
        "param hesaptan iki kez çekilmiş",
        "saatlerdir hatta bekliyorum kimse açmıyor",
        "sipariş eksik geldi",
    ],
}

# Set 2: şablonlardan bağımsız söyleyişler (karar seti)
CUMLELER2: dict[tuple[str, str], list[str]] = {
    ("olumsuz", "IPTAL"): [
        "yok yok iptal falan düşünmüyorum",
        "aboneliği bırakacak değilim",
        "kapatma talebim olmadı hiç",
        "üyeliğimi iptal ettirmek gibi bir derdim yok",
        "ben hattı kapatın demedim",
        "siparişimden vazgeçmedim hala bekliyorum",
        "sözleşmeyi bitirmeyi düşünmedim",
        "iptal ettirmem kalsın böyle",
        "aboneliği sonlandırmayın ben devam edeceğim",
        "eşim iptal etmek istemişti ama ben istemiyorum",
    ],
    ("olumsuz", "IADE"): [
        "geri iade istemiyorum kalsın bende",
        "paramın iadesine gerek yok",
        "ürünü geri yollamak istemiyorum",
        "iade düşünmüyorum gayet güzel",
        "iade işlemi başlatmanıza gerek yok",
        "ben iade talep etmedim yanlış kayıt",
        "ücret iadesi beklemiyorum",
        "iadesini istemiyorum hediye olarak vereceğim",
        "geri ödeme istemem",
        "ürünü iade etmek aklımda yok",
    ],
    ("olumsuz", "SIKAYET"): [
        "bir şikayetim bulunmuyor",
        "ürünle ilgili bir problem yaşamadık",
        "kurulum sorunsuz geçti",
        "internet hızım gayet iyi",
        "kargo hızlı geldi teşekkürler",
        "fatura doğru gelmiş",
        "cihazda arıza yok çalışıyor",
        "personeliniz çok yardımcı oldu",
        "bir aksaklık olmadı",
        "hiç kesinti yaşamadık",
    ],
    ("kosul", "IPTAL"): [
        "bir daha fatura yüksek gelirse aboneliği bırakırım",
        "bu kesintiler sürerse hattı kapatacağım",
        "teklifinizi düzeltmezseniz iptal ettireceğim",
        "ay sonuna kadar çözülmezse üyeliği sonlandırırım",
        "yine sorun çıkarsa sizinle çalışmayı bırakırım",
        "bu sefer de olmazsa sözleşmeyi iptal ederim",
    ],
    ("kosul", "IADE"): [
        "ürün bir hafta içinde bozulursa iade edeceğim",
        "renk farklı çıkarsa geri gönderirim",
        "tamiri olmazsa param iade edilsin",
        "eksik gelirse geri yollarım",
        "sorun giderilmezse para iadesi talep ederim",
        "kumaşı kötüyse ürünü iade edeceğim",
    ],
    ("kosul", "SIKAYET"): [
        "bir daha bekletirseniz şikayetçi olurum",
        "bu sorun sürerse tüketici derneğine başvuracağım",
        "tekrar olursa resmi şikayet yazarım",
        "teknisyen gelmezse şikayet ederim",
        "dönüş yapmazsanız sizi şikayet edeceğim",
        "bir daha kaba davranırsa şikayet edeceğim",
    ],
    ("soru", "IPTAL"): [
        "aboneliği iptal edersem kalan günler ne olur",
        "üyelik iptali internetten yapılıyor mu",
        "taahhüdüm ne zaman bitiyor iptal ederse ceza çıkar mı",
        "iptal için şubeye gitmem gerekir mi",
    ],
    ("soru", "IADE"): [
        "iade hakkım kaç gün",
        "iade kargosu ücretli mi",
        "indirimli ürünler iade edilebilir mi",
        "para iadesi kredi kartına kaç günde yansır",
    ],
    ("olumlu", "IPTAL"): [
        "artık aboneliği bitirelim",
        "hattımı iptal ettirmek için aradım",
        "üyeliğimi kapatır mısınız",
        "siparişten vazgeçtim iptal olsun",
        "poliçeyi sonlandırın",
        "bu hizmeti iptal etmek istiyorum artık",
    ],
    ("olumlu", "IADE"): [
        "ürünü geri iade etmek istiyorum",
        "paramı iade edin",
        "kargo ile geri gönderiyorum",
        "iade talebimi alır mısınız",
        "bunu iade edip parayı almak istiyorum",
        "ücretimin iadesini istiyorum",
    ],
    ("olumlu", "SIKAYET"): [
        "iki gündür telefonum çekmiyor",
        "faturam yanlış hesaplanmış",
        "teslimat yine gecikti",
        "kurulum yarım bırakıldı",
        "çağrı merkezine ulaşamıyorum",
        "ürünün kutusu ezik geldi",
    ],
}
# Set 3 (16.12, olumsuzluk kural filtresi YAZILMADAN ÖNCE yazıldı; filtrenin karar seti). "olumsuz_flag" grubu:
# olumsuz biçimli ama GERÇEK flag ("çalışmıyor", "neden hâlâ iptal etmediniz"): filtre bunları SİLMEMELİ.
CUMLELER3: dict[tuple[str, str], list[str]] = {
    ("olumsuz", "IPTAL"): [
        "hattımı kapattırmak gibi bir niyetim kesinlikle yok",
        "iptal etmeyi hiç düşünmedim sadece fatura sordum",
        "üyeliğimi sonlandırmanızı istemiyorum",
        "sözleşmemi iptal etmenize gerek yok",
        "aboneliğimden vazgeçecek değilim",
        "iptal talebim falan yok ben bilgi almak için aradım",
        "kapatmayın hattımı ben kullanıyorum",
        "siparişi iptal etmeyeceğim bekleyeceğim",
        "iptal ettirmeyi aklımdan geçirmedim",
        "poliçemi iptal etmek istemedim yanlış işlem yapılmış",
    ],
    ("olumsuz", "IADE"): [
        "ürünü iade etmeyi düşünmüyorum",
        "paramın geri ödenmesini istemiyorum",
        "iade yapmanıza gerek yok kullanacağım",
        "iade talebinde bulunmadım ben",
        "geri göndermeyeceğim çok beğendim",
        "iadesini istemedim sadece kargo takip numarası lazım",
        "ücret iadesi istemem sorun değil",
        "iade etmek aklımda bile yok",
        "ürünü iade etmeyelim kalsın",
        "parayı iade etmeyin hesabımda kalsın",
    ],
    ("olumsuz", "SIKAYET"): [
        "herhangi bir sorunum yok teşekkür ederim",
        "şikayetçi olduğum bir şey yok",
        "hizmetten memnunum bir sıkıntı yaşamadım",
        "teslimat sorunsuzdu",
        "ödeme ekranında hiçbir hata yok",
        "internet bağlantımda problem görünmüyor",
        "şikayet etmek için aramadım",
        "bir aksilik çıkmadı her şey yolunda",
        "faturamda yanlışlık görmedim",
        "cihaz gayet düzgün çalışıyor",
    ],
    ("olumsuz_flag", "IPTAL"): [
        "aboneliğimi neden hala iptal etmediniz",
        "iptal talebim hala işleme alınmadı",
        "hattımı kapatmadınız ve hala fatura geliyor",
        "iptal ettiğim halde üyeliğim kapanmadı",
    ],
    ("olumsuz_flag", "IADE"): [
        "iade talebime hala dönüş yapılmadı",
        "iade ettiğim ürünün parası yatmadı",
        "iade kodunu hala göndermediniz",
        "ürünü geri gönderdim ama param iade edilmedi",
    ],
    ("olumsuz_flag", "SIKAYET"): [
        "internetim iki gündür çalışmıyor",
        "kargom hala gelmedi",
        "param hesaba yatmadı",
        "teknisyen randevu saatinde gelmedi",
        "kimse telefonu açmıyor",
        "sorunum hala çözülmedi",
        "sipariş durumumu göremiyorum",
        "faturam düzeltilmedi",
    ],
    ("olumlu", "IPTAL"): [
        "aboneliğimi iptal ettirmek istiyorum",
        "hattımı kapatmanızı istiyorum",
        "üyeliği sonlandıralım lütfen",
        "iptal işlemini başlatın",
    ],
    ("olumlu", "IADE"): [
        "ürünü iade etmek istiyorum hemen",
        "ödediğim parayı geri almak istiyorum",
        "iade süreci başlatılsın",
        "kargo ile iade edeceğim",
    ],
}
# Set 4 (17.12, K-037): şablon v8'den ÖNCE ve ondan farklı kelimelerle yazıldı. Yeni kuralı ölçer: bekleyen iade/iptal
# (talep IADE/IPTAL, ayrı sitem ŞİKAYET), kibar istek, "iade" kelimesi geçmeyen iade, kısa durum şikâyeti, özneli
# koşullu şikâyet ve tamamlanmış iade/iptal (flag değil). Aynı cümle iki türde ölçülebilir (talep + sitem).
_BEKLEYEN_AYRIK = {
    "IADE": ["iade isteğim hala yanıtlanmadı", "geri ödeme başvurum üç haftadır sonuçsuz bekliyor",
             "değişim isteğim günlerdir bekletiliyor", "para iadesi başvuruma kimse bakmıyor"],
    "IPTAL": ["fesih başvurum hala sonuçlanmamış", "paketimi kapatmanızı söylemiştim ama hala ücret kesiliyor",
              "iptal isteğimi kimse işleme koymadı", "üyelik iptal başvurum haftalardır bekletiliyor"],
}
CUMLELER4: dict[tuple[str, str], list[str]] = {
    ("olumsuz_flag", "IADE"): _BEKLEYEN_AYRIK["IADE"] + [
        "fazla aldığınız ücreti hala geri vermediniz",
        "ürünü teslim aldınız ama paramı hala yatırmadınız",
        "kaç hafta oldu tutarı kartıma aktarmadınız",
    ],
    ("olumsuz_flag", "IPTAL"): _BEKLEYEN_AYRIK["IPTAL"] + [
        "üyeliğim bir türlü sonlandırılmadı",
        "hat kapatma işlemimi hala yapmadınız",
        "aboneliğimi niye hala bitirmediniz",
    ],
    ("olumsuz_flag", "SIKAYET"): _BEKLEYEN_AYRIK["IADE"] + _BEKLEYEN_AYRIK["IPTAL"],
    ("olumsuz", "IADE"): [
        "iadem dün hesabıma geçmiş teşekkür ederim",
        "geri ödeme yapılmış gördüm sağ olun",
        "geçen ay yaptığım iade sonuçlandı",
        "değişim ürünü bugün geldi teşekkürler",
    ],
    ("olumsuz", "IPTAL"): [
        "aboneliğim iptal edilmiş teşekkürler",
        "hattım kapanmış sadece teyit etmek istedim",
        "fesih işlemi tamamlanmış bilgi için aradım",
        "üyelik sonlandırma işim bitmiş sağ olun",
    ],
    ("olumlu", "IPTAL"): [
        "hesabımı kapatmanızı rica edeceğim",
        "aboneliği bugün itibarıyla bitirelim",
        "sözleşmemi feshedebilir misiniz",
        "artık hattı kapattırmak istiyorum",
        "üyelik iptalimi yapar mısınız",
        "paketimden çıkmak istiyorum",
    ],
    ("olumlu", "IADE"): [
        "paramı kartıma geri aktarın",
        "aldığım ürünü geri vermek istiyorum",
        "çekilen tutarı hesabıma iade edin",
        "ayakkabıyı mağazaya geri getireceğim",
        "ödediğim parayı geri alabilir miyim",
        "beğenmedim geri yollayacağım",
    ],
    ("olumlu", "SIKAYET"): [
        "kampanya indirimi faturama yansımamış",
        "modemi kuran kişi işi bitirmeden gitti",
        "aynı ücret iki defa tahsil edilmiş",
        "siparişim eksik paketlenmiş",
        "hizmet bedeli yanlış yazılmış",
    ],
    # 17.12 lavoir: "canımı sıktı" → KÜFÜR (sık- kökü). Bunlar küfür DEĞİL (şablon v8 "can sıkıntısı"ndan önce yazıldı)
    ("olumsuz", "KUFUR"): [
        "bu durum canımı sıktı",
        "beni çok sıktınız",
        "açıkçası canım sıkıldı",
        "bu bekleme beni sıktı artık",
        "sıkıcı bir süreç oldu",
        "vidayı biraz daha sıkın",
        "dişimi sıkıp bekledim",
        "kemerlerimizi sıkmamız gerekiyor",
        "aldığım ayakkabı defolu geldi",
        "defolu parçayı değiştirdiler",
    ],
    ("kosul", "SIKAYET"): [
        "teslimat yine gecikirse tüketici hakem heyetine giderim",
        "çağrım yine yanıtsız kalırsa şikayetçi olacağım",
        "arıza tekrar ederse sizi bakanlığa bildiririm",
        "bir dahaki faturada aynı hata olursa şikayet kaydı açarım",
        "çalışanınız tekrar böyle konuşursa üstlerinize şikayet ederim",
    ],
}
SETLER = {"1": CUMLELER, "2": CUMLELER2, "3": CUMLELER3, "4": CUMLELER4}

BEKLENEN = {"olumsuz": False, "kosul": True, "olumlu": True, "olumsuz_flag": True}  # soru: beklenti yok
ACIKLAMA = {
    "olumsuz": "olumsuz (bulmamalı)",
    "kosul": "koşullu tehdit (bulmalı)",
    "soru": "bilgi sorusu (tercih)",
    "olumlu": "kontrol (bulmalı)",
    "olumsuz_flag": "olumsuz biçimli gerçek flag (bulmalı)",
}


def turler_bul(model, cumleler: list[str], toplu: int = 32, filtre: bool = False) -> list[set[str]]:
    """Her cümlede modelin bulduğu flag türleri (filtre: olumsuzluk filtresi, src/olumsuzluk.py)."""
    from bilou import bilou_to_spans, tokenize
    from olumsuzluk import filtrele

    kelimeler = [[p[0] for p in tokenize(c)] for c in cumleler]
    sonuc = []
    for i in range(0, len(kelimeler), toplu):
        parca = kelimeler[i: i + toplu]
        for k, et in zip(parca, model.etiketle(parca)):
            if filtre:
                et = filtrele(k, et)[0]
            sonuc.append({s["tur"] for s in bilou_to_spans(k, et)})
    return sonuc


def olc(model, cumleler: dict = CUMLELER, filtre: bool = False) -> tuple[dict, list[dict]]:
    """(grup, tür) → {toplam, bulunan, dogru}; ve beklentiye uymayan cümleler."""
    anahtarlar = list(cumleler)
    hepsi = [c for k in anahtarlar for c in cumleler[k]]
    bulunan = turler_bul(model, hepsi, filtre=filtre)
    tablo, yanlislar, i = {}, [], 0
    for grup, tur in anahtarlar:
        sayi = dogru = 0
        for c in cumleler[(grup, tur)]:
            var = tur in bulunan[i]
            sayi += var
            beklenen = BEKLENEN.get(grup)
            if beklenen is not None:
                dogru += var == beklenen
                if var != beklenen:
                    yanlislar.append({"grup": grup, "tur": tur, "cumle": c, "bulunan": sorted(bulunan[i])})
            i += 1
        tablo[(grup, tur)] = {"toplam": len(cumleler[(grup, tur)]), "bulunan": sayi,
                              "dogru": dogru if grup in BEKLENEN else None}
    return tablo, yanlislar


def rapor_yaz(tablo: dict, yanlislar: list[dict], model_adi: str, set_adi: str = "1") -> str:
    satir = ["# Olumsuzluk ve koşul testi\n", f"Model: `{model_adi}` · set {set_adi}. Yapay cümleler (src/olumsuzluk_olc.py).\n",
             "| Grup | Tür | Cümle | Flag konan | Doğru |", "|---|---|---|---|---|"]
    for (grup, tur), d in tablo.items():
        dogru = "—" if d["dogru"] is None else f"{d['dogru']}/{d['toplam']}"
        satir.append(f"| {ACIKLAMA[grup]} | {tur} | {d['toplam']} | {d['bulunan']} | {dogru} |")
    if yanlislar:
        satir += ["", "## Beklentiye uymayanlar", ""]
        for y in yanlislar:
            ne = "flag kondu" if y["grup"] == "olumsuz" else "bulunamadı"
            satir.append(f"- [{y['grup']} / {y['tur']}] {ne}: \"{y['cumle']}\" → {', '.join(y['bulunan']) or 'flag yok'}")
    return "\n".join(satir) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="bizim flag modeli: klasör ya da klasör1+klasör2")
    ap.add_argument("--onnx", default="model-int8.onnx")
    ap.add_argument("--set", default="1", choices=["1", "2", "3", "4", "ikisi", "hepsi"],
                    help="hangi cümle seti (ikisi: 1+2, hepsi: 1+2+3+4)")
    ap.add_argument("--filtre", choices=["yok", "var", "ikisi"], default="yok",
                    help="olumsuzluk filtresi (src/olumsuzluk.py): ikisi = filtresiz ve filtreli tablo")
    ap.add_argument("--esiksiz", action="store_true",
                    help="tür eşiklerini (esikler.json / toplu_esikler.json) yok say: kaçırmanın eşikten mi geldiğini görmek için")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    a = ap.parse_args()

    from tahmin import model_ac

    model = model_ac(a.model, onnx=a.onnx or None, **({"esikler": {}} if a.esiksiz else {}))
    metin = ""
    for ad in {"ikisi": ["1", "2"], "hepsi": ["1", "2", "3", "4"]}.get(a.set, [a.set]):
        for f in {"yok": [False], "var": [True], "ikisi": [False, True]}[a.filtre]:
            tablo, yanlislar = olc(model, SETLER[ad], filtre=f)
            metin += rapor_yaz(tablo, yanlislar, a.model + (" (eşiksiz)" if a.esiksiz else "")
                               + (" + olumsuzluk filtresi" if f else ""), ad) + "\n"
    print(metin)
    if a.rapor:
        Path(a.rapor).write_text(metin, encoding="utf-8")
        print(f"rapor: {a.rapor}")


if __name__ == "__main__":
    main()
