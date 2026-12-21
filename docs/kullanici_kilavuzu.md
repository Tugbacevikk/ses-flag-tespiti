# Kullanıcı kılavuzu

Çağrı kayıtlarını yükleyip sonuçları inceleyen, flag türlerini ve kelime listelerini yöneten kişiler için.
Kurulum ve işletme: [yonetici_kilavuzu.md](yonetici_kilavuzu.md).

## Sistem ne yapar?

Bir çağrı kaydını yazıya çevirir, kimin konuştuğunu (müşteri / temsilci) ayırır, kişisel bilgileri maskeler ve
müşterinin **şikâyet, iptal, iade** ettiği ya da **küfür** edildiği yerleri işaretler (flag). Firmanın kendi
türleri (ör. "Rakip firma") kelime listesiyle ya da tek cümlelik tanımla eklenir.

Her flag'in yanında **neyin bulduğu** yazar:

| Etiket | Anlamı |
|---|---|
| model | Flag modeli (dört temel tür) |
| liste | Kelime listesi (firmanın eklediği ya da kurulumla gelen hazır küfür listesi) |
| anlam | Anlamdan bul (türün tanımına göre) |
| elle | Bir kullanıcının eklediği |

**Güven** yüzdesi modelin ne kadar emin olduğudur ve gerçeğe yakındır: %90 denen flag'lerin yaklaşık %90'ı
doğrudur. %70'in altındakiler "İncelenecekler"e düşer.

## Ses Analizi

1. **Çağrı kaydını buraya bırak** alanına dosyayı sürükleyin (wav, mp3, m4a, ogg, flac…). Stereo kayıtta kanallar
   ayrı konuşmacıdır; mono kayıtta konuşmacılar sesten ayrılır.
2. Analiz bitince transkript, zaman çizelgesi ve flag listesi açılır. Flag'e tıklayınca kaydın o yerine gider.
   Üstteki tür kartlarına tıklayınca o tür gizlenir / gösterilir. Her flag kartında flag'i neyin bulduğu ve
   güveni yazar; **kontrol edin** yazıyorsa model emin değildir, dinleyip karar verin.
3. **Kayıtlı çağrılar** listesinde her çağrının hangi türlerden kaç flag içerdiği görünür; dosya adıyla aranır.
   Açık bir çağrıdan listeye **← Çağrılar** ile dönülür. Ayrıntılı bilgi (ses tanıma ve model sürümü) çağrı
   adının altındaki **Teknik bilgi**dedir; düzeltme yollarının özeti **Nasıl düzeltirim?** balonundadır.

### İnceleme (doğru sonuç ve modelin öğrenmesi için önemli)

| İşlem | Nasıl |
|---|---|
| Flag doğru | ✓ |
| Flag yanlış | ✗ (flag kalkar) |
| Türü yanlış | **Türü değiştir** menüsü |
| Modelin kaçırdığı flag | **Flag ekle**: ilk ve son kelimeye tıklayın, türü seçin (isterseniz ifadeyi o türün listesine de ekler) |
| Konuşmacı yanlış | satırın konuşmacısına tıklayıp düzeltin |
| İki kişi tek satırda | **Satır böl**: yeni satırın ilk kelimesine tıklayın |
| Bölünmüş satır | **Öncekiyle birleştir** |
| Ses tanıma yanlış yazmış | Satırın solundaki **✎**: duyduğunuzu yazın, Kaydet. Kelime sayısı aynıysa flag'ler de yeni metne göre güncellenir. Düzeltmeler ses tanımanın firmaya göre eğitilmesinde kullanılır ([pilot_kilavuzu.md](pilot_kilavuzu.md)) |

Bir çağrıyı **baştan sona** inceleyin: her flag'e karar verin, kaçanları ekleyin. Tam incelenmiş çağrılar firmanın
kendi verisiyle modeli güncellemekte kullanılır ([firma_ici_ogrenme.md](firma_ici_ogrenme.md)); yarım incelenenler
kullanılmaz. Gerekli sayı: en az 30 çağrı.

**Yeniden flag'le:** çağrıyı güncel model ve listelerle yeniden etiketler (ses yeniden işlenmez; incelemeler korunur).

**Çağrıyı sil:** KVKK silme talebi içindir; ses, metin ve flag'ler kalıcı olarak silinir.

## Flag Arama

Sayfanın üstünde iki seçenek var: **Flag'lerde** ve **Tüm metinde**. İkisi de yalnız arar, **hiçbir şeye flag koymaz**.
Flag'ler çağrı işlenirken ve Kelime Listeleri'nde "Uygula" ile konur; arama sayfası veriyi değiştirmez.

### Flag'lerde

Konmuş flag'ler arasında süzer.

- **Süzgeçler:** tür, tarih, "Sözde geçen" kelime, dosya adı, neyin bulduğu (model / liste / anlam),
  konu ve konuşmacı.
- **İncelenecekler:** güveni düşük flag'ler. Önce bunlara bakın; yanlışların çoğu buradadır.
- Her sonuçta flag'in geçtiği **cümlenin tamamı** görünür; tıklayınca çağrı **o flag seçili** açılır.
- Sonuç sayılarının yanındaki tür rozetine (ŞİK 15 gibi) tıklayınca yalnız o tür listelenir; tekrar tıklayınca hepsi.
  **Süzgeçleri temizle** bütün seçimleri sıfırlar.
- **Kaynak** sütunu flag'i neyin bulduğunu, turuncu **Güven** modelin emin olmadığını gösterir.
- **CSV indir:** sonuçlar Excel'de açılır (dosya, saniye, tür, kaynak, güven, cümle).
- **Anlamdan bulunanları görmek:** Kaynak = "Anlamdan (tanım)" seçin; isterseniz türü de seçin (ör. Fatura itirazı).
  Kelime Listeleri'nde türün altındaki "Bu listeden ya da tanımdan flag'lenen çağrılar" bölümü de aynı çağrıları gösterir.

### Tüm metinde

Flag'li olsun olmasın bütün konuşmalarda bir kelime ya da ifade arar (en yeni 1000 çağrı). Eşleşme kelime listesiyle
aynıdır: Türkçe harf ve büyük/küçük harf farkı yok, 4+ harfli kelimeler ekli hâliyle de bulunur ("ücret" → "ücreti").

- **Flag sütunu:** o cümlede hangi flag'ler var. Soluk rozet: flag aynı cümlede ama aranan kelimelerin üstünde değil.
- **Yalnız flag'siz yerler:** aranan kelimelerin üstünde flag olmayan yerler, yani kaçırılmış olabilecekler.
- **+ listeye:** bulunan ifadeyi seçtiğiniz türün "aranacaklar" listesine ekler. İfadeyi eklemeden önce
  düzeltebilirsiniz. Yeni çağrılarda hemen çalışır; eski çağrılar için Kelime Listeleri › **Uygula**.
  Tek ve genel kelimeleri ("ücret") eklemeyin, çok yanlış alarm verir; belirgin bir ifade seçin ("fazladan ücret").

## Kelime Listeleri

### Kelime listesi

Her türün iki listesi var:

- **Aranacaklar:** bu ifade geçince flag konur ("ağzınızı topluyun" → Küfür).
- **Hariç:** bu ifade geçince o tür konmaz (ör. "iptal ettiğim siparişin iadesi" İptal sayılmasın).

4 harf ve üstü kelimeler ekli hâlleriyle de bulunur ("geçeceğim" listede "geçecek" ile). Birden çok ifadeyi tek
seferde yapıştırabilirsiniz (satır, virgül ya da noktalı virgülle). **Önizle** kaydetmeden önce son çağrılarda neyin
bulunacağını gösterir.

### Yeni flag türü

**Yeni flag türü** bölümünde adını, kimin sözünde aranacağını (müşteri / temsilci / herkes) ve rengini seçip
**Ekle**. Sonra aranacak ifadeleri yazın.

### Anlamdan bul (isteğe bağlı)

Listede olmayan söyleyişleri de bulmak için türü tek cümleyle tarif edin. Önerilen sıra:

1. **Tanım:** "Müşteri başka bir firmaya ya da operatöre geçmekten söz ediyor".
2. **İpucu öner:** anlamdan bul açıksa öneri **çağrılardan** gelir: model ipucusuz olarak son çağrıların
   cümlelerine bakar (birkaç on saniye sürebilir), tanıma yakın bulduğu cümlelerde sık, diğer cümlelerde seyrek geçen
   kelimeleri önerir ve kaç cümleyi kapsadığını yazar. Model yakın cümle bulamazsa ya da anlamdan bul kapalıysa
   öneri kelime listesinden, liste boşsa tanımın kelimelerinden gelir. İpucu, aramayı yalnız bu kelimelerin geçtiği
   cümlelerle sınırlar. Virgül = seçenek, `+` = ikisi birden gerekli. Ör. `başka, rakip + geç, taşı`: "başka" ya da
   "rakip" **ve** "geç" ya da "taşı" geçen cümleler.
3. **Önizle:** son çağrılarda bulunacakları ve **Eşiğin biraz altında kalanlar**ı gösterir. Yanlış bulunan varsa
   ipucunu daraltın ya da eşiği yükseltin. Kaçan doğru cümle varsa eşiği düşürün.
4. **Eşik:** önizlemedeki sayılara bakarak seçin (örnek: rakip firmada 0,85).
5. **Kaydet**, sonra en altta **Uygula**.

### Eski çağrılara uygula

Liste ve tanım değişiklikleri yeni analizlerde hemen geçerlidir. Eski çağrılar için **Uygula**: bitmiş çağrılar
güncel listelerle yeniden etiketlenir. İnsan incelemesi olan çağrılara dokunulmaz; bunlar ayrıca listelenir ve
istenirse tek tek yeniden flag'lenir.

## Ayarlar

Üst menüdeki **Ayarlar** sekmesi; soldaki menüden bölüme atlanır. Yeniden başlatma gerekmez, kaydettikten birkaç
saniye sonra bütün işçilerde geçerli olur. Yalnız yönetici kaydedebilir.

- **Flag'ler:** düşük güven sınırı, olumsuz cümle filtresi, bozuk yazılmış küfürü de bul.
- **Anlamdan bul:** tanımlı özel türler için eşik.
- **Ses tanıma:** şüpheli kelimenin altının çizilme sınırı.
- **Kapasite:** stereo kayıtta yalnız müşteriyi yazıya çevirme.
- **Yükleme:** en uzun çağrı (dakika); daha uzun dosya yüklenirken reddedilir.
- **Veri saklama:** ses dosyalarını saklama, ses saklama süresi ve metin/flag saklama süresi (gün). Temizlik her
  gece çalışır; süre kısaltılırsa eski çağrılar da bir sonraki temizlikte silinir.
- **Ayar dosyası:** özel türler, anlamdan bul ayarları ve bütün listeler tek dosyada. **Ayarları indir** yedek ya
  da başka sunucu için; **Dosyadan yükle** ile **birleştir** (var olanlar kalır) ya da **değiştir** (önce hepsi
  silinir). Hatalı dosyada hiçbir şey değişmez.

Değiştirdiğiniz ayar mavi çizgiyle işaretlenir; alttaki çubuktan **Kaydet** (ya da Ctrl+S), vazgeçmek için Esc.
Her ayarda ölçüme dayalı bir not ve varsayılan değer yazar; **Varsayılana dön** ile geri alınır.

## Sistem

Üst menüdeki **Sistem** sekmesi:

- **Sistem durumu:** modeller, veritabanı, kuyruk, depo ve giriş ayarı denetlenir; sorun ya da uyarı varsa çözümüyle
  birlikte yazar (yalnız yönetici görür). **Yeniden denetle** ile tekrarlanır.
- **Kurulum ayarları:** maskeleme, modeller, kuyruk, giriş. Kurulumda ortam değişkeniyle ayarlanır, burada yalnız
  gösterilir; dikkat isteyenler turuncu görünür.

## Çağrı incelerken kısayollar

| Tuş | Ne yapar |
|---|---|
| J / K | Sonraki / önceki flag'e git (sesi oradan çalar) |
| D | Seçili flag doğru (sonrakine geçer) |
| X | Seçili flag yanlış (kaldırır) |
| Boşluk | Sesi oynat / durdur |

Kısayollar bir yazı alanındayken çalışmaz.

## Sık sorulanlar

**Neden "iptal etmek istemiyorum" cümlesine flag konmadı?** Olumsuzluk filtresi: müşterinin iptal ya da iade
niyetini olumsuzladığı cümlelerden flag kalkar. "Bir daha almam", "hizmetinizi istemiyorum" gibi gitme niyeti olan
cümlelere dokunmaz.

**Bir flag sürekli yanlış çıkıyor.** O kalıbı ilgili türün **Hariç** listesine ekleyin, ardından **Uygula**.

**Model bir ifadeyi hep kaçırıyor.** **Aranacaklar** listesine ekleyin. Kalıcı çözüm için çağrıları baştan sona
inceleyin: firma içi öğrenme bu örneklerle modeli günceller.

**Transkriptte kelimeler yanlış.** Telefon sesinde ses tanıma hatası olur (doğal konuşmada ~%35 kelime). Önemli bir
ifade hep aynı yanlış biçimde yazılıyorsa (ör. "iptal" → "ip tal"), o yanlış biçimi ilgili türün **Aranacaklar**
listesine ekleyin; flag yine konur.
