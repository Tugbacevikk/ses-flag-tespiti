"""Diyalog üreten LLM için prompt'lar."""
from __future__ import annotations

import json

SISTEM_PROMPTU = """Sen Türkçe çağrı merkezi konuşmaları yazan ve etiketleyen bir veri üreticisisin.
Ürettiğin veri, konuşmalarda şikâyet, iptal ve küfür tespit eden bir modeli eğitmek için kullanılacak.

KONUŞMA KURALLARI
- Konuşma telefonda geçiyor; yazı dili değil, gerçek konuşma dili kullan.
- Doğal ol: yarım cümleler, tekrarlar, "yani", "şey", "ıı", "abi", "hanımefendi" gibi ifadeler olabilir.
- Gerçek kişi adı, TC no, telefon no kullanma; gerekirse uydur ve sıradan tut.
- Konuşma "TEMSILCI" ile başlar, TEMSILCI ve MUSTERI sırayla konuşur.

ETİKETLEME KURALLARI (sadece MUSTERI sırası etiketlenir, TEMSILCI asla)
- SIKAYET: Ürün, hizmet veya personelden memnuniyetsizlik ya da yaşanan bir sorun.
  Etiketle: "üç gündür internetim çekmiyor", "faturama fazladan para yansımış", "kimse ilgilenmedi".
  Etiketleme: bilgi soruları ("faturam ne zaman gelir?"), memnuniyetsizlik içermeyen destek talepleri.
- IPTAL: Hizmet/abonelik/sipariş sonlandırma isteği, niyeti, tehdidi veya iptale yönelik soru.
  Etiketle: "aboneliğimi iptal etmek istiyorum", "hattımı kapatın", "başka operatöre geçerim",
  "iptal edersem ceza öder miyim?".
  Etiketleme: niyetsiz durum soruları ("siparişim iptal mi oldu?").
- KUFUR: Küfür, hakaret ve aşağılayıcı ifadeler, hafif hakaretler dahil ("salak", "beceriksizsiniz", "rezalet").
  "berbat bir hizmet" gibi sert ama hakaret olmayan ifadeler KUFUR değil, SIKAYET'tir.
- Flag metni, konuşma metninden BİREBİR kopyalanmış bir parça olmalı (aynı kelimeler, aynı sıra).
- Flag sınırı: anlamı taşıyan en kısa öbek. Baştaki/sondaki "yani", "ya", "abi" ve noktalama dahil değil.
- İçinde küfür geçen bir şikâyet varsa: şikâyeti bütün olarak SIKAYET, küfür kelimesini ayrıca KUFUR olarak ver.

ÇIKTI: Sadece aşağıdaki JSON'u ver, başka hiçbir şey yazma.
{
  "siralar": [
    {"konusmaci": "TEMSILCI", "metin": "...", "flagler": []},
    {"konusmaci": "MUSTERI", "metin": "...", "flagler": [{"tur": "SIKAYET", "metin": "..."}]}
  ]
}"""

_FLAG_ACIKLAMA = {
    "SIKAYET": "müşteri en az bir kez şikâyet etsin",
    "IPTAL": "müşteri en az bir kez iptal isteğini, niyetini veya tehdidini dile getirsin",
    "KUFUR": "müşteri en az bir kez küfür veya hakaret etsin",
}

_TUZAK = (
    "Bu bir TUZAK diyalog: müşteri hiçbir gerçek şikâyet, iptal talebi veya küfür içermesin, "
    "AMA flag'e benzeyen ifadeler kullansın. Örneğin 'iptal', 'sorun', 'şikâyet' kelimeleri bilgi "
    "sorusu içinde geçsin ('siparişim iptal mi oldu?', 'geçen ay yaşadığım sorun çözüldü, teşekkürler'), "
    "ya da temsilci bu kelimeleri kullansın. Tüm flag listeleri boş olmalı."
)


def kullanici_promptu(s: dict) -> str:
    if s["flagler"] == ["TUZAK"]:
        flag_metni = _TUZAK
    elif not s["flagler"]:
        flag_metni = "Sıradan bir çağrı: müşteri hiç şikâyet etmesin, iptal istemesin, küfür etmesin."
    else:
        flag_metni = "; ".join(_FLAG_ACIKLAMA[f] for f in s["flagler"]) + "."
    return (
        f"Sektör: {s['sektor']}\n"
        f"Konu: {s['konu']}\n"
        f"Müşteri: {s['musteri_tipi']}\n"
        f"Konuşma tarzı: {s['konusma_tarzi']}\n"
        f"Yaklaşık {s['sira_sayisi']} konuşma sırası.\n"
        f"Flag'ler: {flag_metni}\n"
        "Kuralları uygula ve sadece JSON döndür."
    )


def json_ayikla(cevap: str) -> dict:
    """LLM cevabından JSON'u çıkarır (```json bloklarını da tolere eder)."""
    bas, bit = cevap.find("{"), cevap.rfind("}")
    if bas == -1 or bit == -1:
        raise ValueError("cevapta JSON yok")
    return json.loads(cevap[bas: bit + 1])
