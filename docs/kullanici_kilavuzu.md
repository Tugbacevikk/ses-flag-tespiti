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

Bütün çağrılarda flag arar.

- **Süzgeçler:** tür, tarih, "Sözde geçen" kelime, dosya adı, neyin bulduğu (model / liste / anlam),
  konu ve konuşmacı.
- **İncelenecekler:** güveni düşük flag'ler. Önce bunlara bakın; yanlışların çoğu buradadır.
- Her sonuçta flag'in geçtiği **cümlenin tamamı** görünür; tıklayınca çağrı **o flag seçili** açılır.
- Sonuç sayılarının yanındaki tür rozetine (ŞİK 15 gibi) tıklayınca yalnız o tür listelenir; tekrar tıklayınca hepsi.
  **Süzgeçleri temizle** bütün seçimleri sıfırlar.
- **Kaynak** sütunu flag'i neyin bulduğunu, turuncu **Güven** modelin emin olmadığını gösterir.
- **CSV indir:** sonuçlar Excel'de açılır (dosya, saniye, tür, kaynak, güven, cümle).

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
2. **İpucu öner:** listedeki ifadelerden ipucu kelimeleri çıkarır. İpucu, aramayı yalnız bu kelimelerin geçtiği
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

## Sistem sayfası

Üst menüdeki **Sistem** sekmesi:

- **Sistem durumu:** modeller, veritabanı, kuyruk, depo ve giriş ayarı denetlenir; sorun ya da uyarı varsa çözümüyle
  birlikte yazar (yalnız yönetici görür). **Yeniden denetle** ile tekrarlanır.
- **Canlı ayarlar:** düşük güven sınırı, olumsuz cümle filtresi, anlamdan bul eşiği, ses tanıma şüphe sınırı ve ses
  saklama. Kaydırıcıyı ya da anahtarı değiştirin; altta çıkan çubuktan **Kaydet**. Yeniden başlatma gerekmez, birkaç
  saniye içinde bütün işçilerde geçerli olur. Her kartta ölçüme dayalı bir not ve varsayılan değer yazar; değiştirilmiş
  ayar **Varsayılana dön** ile geri alınır. Yalnız yönetici kaydedebilir.
- **Sunucu ayarları:** maskeleme, saklama süreleri, modeller, kuyruk, giriş. Kurulumda ayarlanır, burada yalnız
  gösterilir; dikkat isteyenler turuncu görünür.
- **Ayarları taşı:** özel türler, anlamdan bul ayarları ve bütün listeler tek dosyada. **Ayarları indir** yedek ya
  da başka sunucu için; **Dosyadan yükle** ile **birleştir** (var olanlar kalır) ya da **değiştir** (önce hepsi
  silinir). Hatalı dosyada hiçbir şey değişmez. Yükledikten sonra eski çağrılar için Kelime Listeleri › **Uygula**.
  Canlı ayarlar bu dosyaya dahil değildir.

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
