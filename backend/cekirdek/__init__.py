"""Flag modelinin çekirdeği: BILOU etiketleme, model yükleme/tahmin, öbek toparlama, bağlam, STT biçimi, olumsuzluk,
metinden rol ve konuşmacı modelleri.

Hem çalışan sistem (flagapi) hem eğitim/ölçüm betikleri (src/) bunu kullanır; böylece eğitimdeki ön/son işleme ile
canlıdaki birebir aynıdır. Yalnız numpy/tokenizers'a dayanır; flagapi'ye ve src/'ye bağımlı değildir.
src/<modül>.py dosyaları buraya yönlendiren ince yönlendiricilerdir (eski komutlar aynen çalışır).
"""
