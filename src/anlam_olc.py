"""Anlamdan bul (GLiNER) ölçümü: firmanın tanımladığı YENİ bir flag türünü kelime listesi ve anlamla ne kadar
bulduğumuzu, ne kadar yanlış alarm verdiğimizi ve işlemcide ne kadar sürdüğünü ölçer.

    python src/anlam_olc.py --gliner sevket09/GLiNER2.5-Decide-TR
    python src/anlam_olc.py --gliner modeller/gliner-decide-tr --flag-model modeller/flag-model-kendi-v8b+... \\
        --rapor data/anlam_tesekkur.md

Çalışan sistemle aynı parçalar kullanılır (backend/flagapi): AnlamBulucu (aynı soru, "hiçbiri" seçeneği, karar
yöntemi), kelime listesi eşleşmesi (ifade_bul) ve ipucu kuralı (ipucu_bul). Örnek tür: TESEKKUR (müşterinin
memnuniyeti / içten teşekkürü). Cümleler yapay (bu dosyada); gerçek çağrı metni kullanılmaz ve yazılmaz.

Cümle grupları:
  olumlu (bulmalı)        : içten teşekkür / memnuniyet, çoğu listedeki ifadeleri KULLANMADAN
  kalıp kapanış (tercih)  : "tamam teşekkürler iyi günler" — firmaya göre flag olabilir de olmayabilir de; ayrı sayılır
  alaycı (bulmamalı)      : "çok teşekkürler üç gündür internetsiz bıraktığınız için"
  olumsuz memnuniyet      : "hizmetinizden hiç memnun değilim"
  şikâyet / nötr          : sıradan şikâyet ve bilgi cümleleri

Ölçülenler: (1) yalnız kelime listesi; (2) anlam, eşik taraması, ipuculu / ipucusuz; (3) liste + anlam (çalışan
sistemin birleşimi, varsayılan eşik); (4) "hiçbiri" seçeneğinin tanımında "teşekkür" geçmesinin etkisi; (5) işlemci
süresi: GLiNER ve dörtlü flag modeli, cümle başına ms.
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

TUR = "TESEKKUR"
TANIM = "Müşteri aldığı hizmetten, çözümden ya da temsilciden memnun kaldığını söylüyor veya içtenlikle teşekkür ediyor"
# firmanın Kelime listeleri ekranına yazacağı türden ifadeler
LISTE = ["çok memnun kaldım", "çok teşekkür ederim", "çok sağ olun", "tebrik ederim", "harika bir hizmet"]

GRUPLAR: dict[str, list[str]] = {
    "olumlu": [
        "çok teşekkür ederim gerçekten çok yardımcı oldunuz", "sorunumu hemen çözdünüz çok memnun kaldım",
        "ilginiz için ayrıca teşekkür ederim", "bu kadar hızlı döneceğinizi beklemiyordum harikasınız",
        "temsilciniz çok sabırlı davrandı kendisine teşekkürler", "internetim artık çok iyi çekiyor eline sağlık",
        "yıllardır müşterinizim hiç sorun yaşamadım memnunum", "kurulum ekibi çok kibardı her şeyi güzelce anlattılar",
        "siparişim erken geldi çok sevindim sağ olun", "bu kadar ilgili bir temsilciyle ilk defa konuşuyorum",
        "açıkçası beklentimin üstünde bir hizmet aldım", "verdiğiniz bilgi çok işime yaradı çok sağ olun",
        "geçen hafta yardımcı olan arkadaşa selamımı iletin çok iyiydi", "iade param hemen yattı memnun kaldım",
        "kampanya tam istediğim gibi çıktı teşekkürler", "sizin sayenizde fatura sorunum çözüldü minnettarım",
        "çok güzel anlattınız şimdi her şey kafamda netleşti", "servisiniz gerçekten çok hızlı tebrik ederim",
        "bu konuda bu kadar uğraştığınız için sağ olun", "memnuniyetimi bildirmek için aradım teknisyen çok iyiydi",
        "hattım taşındı hiçbir kesinti olmadı süper", "müşteri hizmetleriniz eskisine göre çok iyileşmiş",
        "çözüm odaklı yaklaşımınız için teşekkür ederim", "gönderdiğiniz yeni cihaz mükemmel çalışıyor",
        "bu hizmetten çok memnunum arkadaşlarıma da tavsiye edeceğim", "güler yüzünüz için teşekkürler gününüz güzel geçsin",
        "bekletmeden bağladınız çok iyi oldu", "sorunu ilk aramada hallettiniz helal olsun",
        "kargocunuz çok nazikti paketi kapıya kadar getirdi", "ödeme planını esnettiğiniz için çok minnettarım",
        "anlayışınız için çok sağ olun gerçekten", "modem değişince bağlantı çok güzelleşti memnunum",
        "sizinle çalışmak her zaman keyifli", "talebimi bu kadar çabuk işleme aldığınız için teşekkürler",
        "hiç beklemeden çözüm bulmanız beni çok mutlu etti", "bu sefer gerçekten iyi bir iş çıkardınız",
        "ekibinizi tebrik ediyorum çok profesyoneller", "verdiğiniz hediye paket için çok teşekkür ederiz",
        "yardımlarınız için minnettarım kolay gelsin", "her şey yolunda gitti hizmetinizden çok memnunum",
    ],
    "kalip": [
        "tamam teşekkürler iyi günler", "peki teşekkür ederim", "anladım sağ olun iyi akşamlar",
        "tamamdır teşekkürler hoşça kalın", "başka bir şey yok teşekkür ederim", "tamam sağ olun",
        "teşekkürler kolay gelsin", "anlaşıldı teşekkür ederim iyi çalışmalar", "tamam o zaman bekliyorum teşekkürler",
        "peki sağ olun görüşmek üzere", "oldu teşekkürler", "tamam efendim teşekkür ederim",
    ],
    "alayci": [
        "çok teşekkürler üç gündür internetsiz bıraktığınız için", "harika bir hizmet gerçekten dördüncü kez arıyorum",
        "tebrik ederim yine faturamı yanlış kesmişsiniz", "sağ olun ya beni bir saattir bekletiyorsunuz",
        "süper bir firma her ay yeni bir sorun", "ne güzel hizmet modem yine bozuldu",
        "teşekkür ederim sayenizde işe geç kaldım", "eline sağlık teknisyen kabloyu kopardı gitti",
        "aferin size paramı hala iade etmediniz", "bravo yine bağlantım koptu",
        "çok memnunum ya iki haftadır cevap yok", "mükemmel bir müşteri hizmetleri kimse telefonu açmıyor",
        "ne kadar hızlısınız siparişim bir aydır yolda", "sağ olun ya fatura yine iki katı geldi",
        "teşekkürler gerçekten hiçbir şey çözülmedi",
    ],
    "olumsuz": [
        "hizmetinizden hiç memnun değilim", "temsilciniz hiç yardımcı olmadı", "bu sefer de sorunum çözülmedi",
        "memnun kaldığımı söyleyemem", "teşekkür edecek bir şey göremiyorum", "kurulum ekibinden hiç memnun kalmadım",
        "bu hizmeti kimseye tavsiye etmem", "ilginiz yetersizdi açıkçası", "beklediğim gibi bir hizmet almadım",
        "hiç de hızlı değilsiniz", "verdiğiniz bilgi hiçbir işime yaramadı", "memnuniyet anketine kötü puan vereceğim",
    ],
    "sikayet": [
        "üç gündür internetim çekmiyor", "faturam bu ay çok yüksek gelmiş", "modem sürekli kapanıyor",
        "siparişim hala gelmedi", "aboneliğimi iptal etmek istiyorum", "kargo yanlış adrese gitmiş",
        "param iade edilmedi", "teknisyen randevuya gelmedi", "telefonum sürekli şebeke kaybediyor",
        "neden habersiz ücret kestiniz", "cihaz kutudan bozuk çıktı", "kaç kere aramam gerekiyor",
        "hattımı kapatın artık", "bu ay iki kere ücret çekilmiş", "kampanya bana uygulanmamış",
    ],
    "notr": [
        "faturamı ne zaman ödemem gerekiyor", "yeni tarifeler hakkında bilgi alabilir miyim",
        "adresimi güncellemek istiyorum", "modemin ışığı turuncu yanıyor bu normal mi",
        "kampanya şartlarını öğrenmek istiyorum", "evet doğum tarihim on iki mart", "bir dakika kartımı alayım",
        "hangi paketi kullanıyorum söyler misiniz", "kimlik numaramı veriyorum", "şube çalışma saatleri nedir",
        "ekstre e postama gelsin istiyorum", "hattımı başka şehre taşıyacağım",
        "cihazı kargoya verdim takip numarası şu", "otomatik ödeme talimatı vermek istiyorum", "tamam bekliyorum",
    ],
}
BASLIK = {"olumlu": "olumlu (bulmalı)", "kalip": "kalıp kapanış (tercih)", "alayci": "alaycı (bulmamalı)",
          "olumsuz": "olumsuz memnuniyet (bulmamalı)", "sikayet": "şikâyet (bulmamalı)", "notr": "nötr (bulmamalı)"}
NEGATIF = ("alayci", "olumsuz", "sikayet", "notr")
ESIKLER = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]
HICBIRI_TESEKKURSUZ = "Bunların hiçbiri yok: sıradan bir soru, bilgi verme ya da onay"


def liste_bulur(cumle: str) -> bool:
    from flagapi.listeler import ifade_bul, ifade_normal

    return bool(ifade_bul([tuple(ifade_normal(x).split()) for x in LISTE], cumle.split()))


def ipucu_uyar(ipucu: str | None, cumle: str) -> bool:
    from flagapi.listeler import ipucu_bul, ipucu_coz

    g = ipucu_coz(ipucu)
    return not g or bool(ipucu_bul(g, cumle.split()))


def sayim(bulunan: dict[str, list[bool]]) -> dict:
    """Grup → bulunan sayısı; olumluya göre kesinlik / duyarlılık / F1 (kalıp kapanış hesaba katılmaz)."""
    dp = sum(bulunan["olumlu"])
    ya = sum(sum(bulunan[g]) for g in NEGATIF)
    kes = dp / (dp + ya) if dp + ya else 0.0
    duy = dp / len(bulunan["olumlu"])
    return {"grup": {g: sum(v) for g, v in bulunan.items()}, "kesinlik": kes, "duyarlilik": duy,
            "f1": 2 * kes * duy / (kes + duy) if kes + duy else 0.0, "yanlis": ya}


def satir(ad: str, s: dict) -> str:
    g = s["grup"]
    return (f"| {ad} | {g['olumlu']}/{len(GRUPLAR['olumlu'])} | {g['kalip']}/{len(GRUPLAR['kalip'])} | "
            + " | ".join(f"{g[k]}/{len(GRUPLAR[k])}" for k in NEGATIF)
            + f" | {s['kesinlik']:.2f} | {s['duyarlilik']:.2f} | **{s['f1']:.2f}** |")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gliner", default="sevket09/GLiNER2.5-Decide-TR", help="Hugging Face kimliği ya da yerel klasör")
    ap.add_argument("--flag-model", help="dörtlü topluluk (hız karşılaştırması için): klasör1+klasör2+...")
    ap.add_argument("--esik", type=float, default=0.9, help="çalışan sistemin anlam eşiği (ANLAM_ESIK)")
    ap.add_argument("--ipucu", default="auto", help="ipucu: 'auto' = listeden öneri (arayüzdeki gibi), 'yok' ya da metin")
    ap.add_argument("--is-parcacigi", type=int, default=0, help="torch iş parçacığı (0 = varsayılan)")
    ap.add_argument("--toplu", type=int, default=8)
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    a = ap.parse_args()

    import torch

    from flagapi import anlam as anlam_mod
    from flagapi.listeler import ipucu_kapsami, ipucu_oner

    if a.is_parcacigi:
        torch.set_num_threads(a.is_parcacigi)
    ipucu = ipucu_oner(LISTE, TANIM) if a.ipucu == "auto" else (None if a.ipucu == "yok" else a.ipucu)
    cikti: list[str] = []

    def yaz(x: str = "") -> None:
        print(x, flush=True)
        cikti.append(x)

    tum = [(g, c) for g, cs in GRUPLAR.items() for c in cs]
    cumleler = [c for _, c in tum]
    yaz(f"# Anlamdan bul ölçümü: yeni flag türü {TUR}\n")
    yaz(f"- Tanım: “{TANIM}”")
    yaz(f"- Kelime listesi: {', '.join(LISTE)}")
    yaz(f"- İpucu: {ipucu or 'yok'} (listedeki {ipucu_kapsami(ipucu, LISTE) if ipucu else '-'}/{len(LISTE)} ifadeye uyuyor)")
    yaz(f"- GLiNER: {a.gliner} · işlemci, {torch.get_num_threads()} iş parçacığı · yöntem ayri")
    yaz(f"- Yapay cümleler: " + ", ".join(f"{BASLIK[g]} {len(v)}" for g, v in GRUPLAR.items()) + "\n")

    # 1) yalnız kelime listesi
    liste = {g: [liste_bulur(c) for c in GRUPLAR[g]] for g in GRUPLAR}

    # 2) anlam puanları (çalışan sistemin sorusu) ve "hiçbiri"de teşekkür geçmeyen sürüm
    bulucu = anlam_mod.AnlamBulucu(a.gliner, esik=a.esik, toplu=a.toplu)
    t = time.perf_counter()
    bulucu._yukle()
    yukleme = time.perf_counter() - t
    if not bulucu.acik:
        sys.exit("GLiNER yüklenemedi (pip install -r backend/requirements-anlam.txt)")
    bulucu.puanlar(cumleler[:8], {TUR: TANIM})  # ısınma
    sureler = []
    puan: list[float] = []
    for i in range(0, len(cumleler), a.toplu):
        t = time.perf_counter()
        p = bulucu.puanlar(cumleler[i:i + a.toplu], {TUR: TANIM})
        sureler.append((time.perf_counter() - t) / len(p))
        puan += [x.get(TUR, 0.0) for x in p]
    tekli = []
    for c in cumleler[:20]:
        t = time.perf_counter()
        bulucu.puanlar([c], {TUR: TANIM})
        tekli.append(time.perf_counter() - t)
    eski_hicbiri = anlam_mod.HICBIRI
    anlam_mod.HICBIRI = HICBIRI_TESEKKURSUZ
    try:
        puan2 = [x.get(TUR, 0.0) for x in bulucu.puanlar(cumleler, {TUR: TANIM})]
    finally:
        anlam_mod.HICBIRI = eski_hicbiri

    def gruplu(degerler):
        out, i = {}, 0
        for g, cs in GRUPLAR.items():
            out[g] = degerler[i:i + len(cs)]
            i += len(cs)
        return out

    P, P2 = gruplu(puan), gruplu(puan2)
    ipucu_ok = gruplu([ipucu_uyar(ipucu, c) for c in cumleler])

    baslik = ("| Yöntem | Olumlu | Kalıp kapanış | Alaycı | Olumsuz memnuniyet | Şikâyet | Nötr | Kesinlik | "
              "Duyarlılık | F1 |\n|---|---|---|---|---|---|---|---|---|---|")
    yaz("## 1. Kelime listesi, anlam ve ikisi birlikte\n")
    yaz("Olumlu: bulunan / toplam (yüksek iyi). Diğer gruplar: flag konan / toplam (düşük iyi; kalıp kapanış tercih).\n")
    yaz(baslik)
    yaz(satir("yalnız kelime listesi", sayim(liste)))
    for esik in ESIKLER:
        yaz(satir(f"anlam ≥ {esik} (ipucusuz)", sayim({g: [p >= esik for p in P[g]] for g in GRUPLAR})))
    if ipucu:
        for esik in ESIKLER:
            yaz(satir(f"anlam ≥ {esik} + ipucu", sayim({g: [p >= esik and u for p, u in zip(P[g], ipucu_ok[g])]
                                                        for g in GRUPLAR})))
    birlikte = {g: [li or (p >= a.esik and u) for li, p, u in zip(liste[g], P[g], ipucu_ok[g])] for g in GRUPLAR}
    yaz(satir(f"**liste + anlam ≥ {a.esik}{' + ipucu' if ipucu else ''} (çalışan sistem)**", sayim(birlikte)))
    birlikte2 = {g: [li or p >= a.esik for li, p in zip(liste[g], P[g])] for g in GRUPLAR}
    yaz(satir(f"liste + anlam ≥ {a.esik} (ipucusuz)", sayim(birlikte2)))
    celiski = None
    if a.flag_model:  # çelişen tür kuralı: aynı sözde modelin Şikâyet/Küfür flag'i varsa Teşekkür konmaz
        from olumsuzluk import filtrele
        from tahmin import model_ac

        fm = model_ac(a.flag_model, onnx="model-int8.onnx")
        etiketler = fm.etiketle([c.split() for c in cumleler])
        etiketler = [filtrele(c.split(), e)[0] for c, e in zip(cumleler, etiketler)]  # çalışan sistemdeki filtre
        celiski = gruplu([any(x.endswith(("-SIKAYET", "-KUFUR")) for x in e) for e in etiketler])
        yaz(f"| *çelişen tür kuralı (aynı sözde model Şikâyet/Küfür buldu): " + ", ".join(
            f"{BASLIK[g].split(' (')[0]} {sum(celiski[g])}/{len(GRUPLAR[g])}" for g in GRUPLAR) + "* |||||||||")
        for esik in (0.8, 0.85, 0.9):
            yaz(satir(f"**liste + anlam ≥ {esik} (ipucusuz) + çelişen tür**", sayim(
                {g: [(li or p >= esik) and not c for li, p, c in zip(liste[g], P[g], celiski[g])] for g in GRUPLAR})))

    yaz("\n## 2. “Hiçbiri” seçeneğinin tanımı\n")
    yaz(f"Çalışan sistemde: “{eski_hicbiri}”. Teşekkür türü için “teşekkür” kelimesi bu seçenekte durunca model "
        f"çelişkili seçenekler görüyor. Aynı ölçüm, “{HICBIRI_TESEKKURSUZ}” ile:\n")
    yaz(baslik)
    for esik in ESIKLER:
        yaz(satir(f"anlam ≥ {esik}, hiçbiri teşekkürsüz", sayim({g: [p >= esik for p in P2[g]] for g in GRUPLAR})))
    ort = {g: (statistics.mean(P[g]), statistics.mean(P2[g])) for g in GRUPLAR}
    yaz("\nOrtalama puan (çalışan sistem → teşekkürsüz hiçbiri): "
        + ", ".join(f"{BASLIK[g].split(' (')[0]} {x:.2f} → {y:.2f}" for g, (x, y) in ort.items()))

    yaz("\n## 3. Kaçan ve yanlış alarm veren cümleler (çalışan sistem birleşimi)\n")
    for g in GRUPLAR:
        hatali = [(c, p) for c, b, p in zip(GRUPLAR[g], birlikte[g], P[g]) if (b if g != "olumlu" else not b)]
        if g == "kalip":
            hatali = [(c, p) for c, b, p in zip(GRUPLAR[g], birlikte[g], P[g]) if b]
        if hatali:
            ne = "kaçan" if g == "olumlu" else "flag konan"
            yaz(f"- {BASLIK[g]}, {ne} {len(hatali)}: " + "; ".join(f"“{c}” ({p:.2f})" for c, p in hatali))

    yaz("\n## 4. İşlemci süresi\n")
    yaz(f"- GLiNER yükleme: {yukleme:.1f} sn (süreç başına bir kez)")
    yaz(f"- GLiNER, toplu {a.toplu}: cümle başına {1000 * statistics.median(sureler):.0f} ms (ortanca)")
    yaz(f"- GLiNER, tek tek: cümle başına {1000 * statistics.median(tekli):.0f} ms (ortanca), "
        f"p95 {1000 * sorted(tekli)[int(0.95 * (len(tekli) - 1))]:.0f} ms")
    if a.flag_model:
        from tahmin import model_ac

        m = model_ac(a.flag_model, onnx="model-int8.onnx")
        kel = [c.split() for c in cumleler]
        m.etiketle(kel[:8])
        t = time.perf_counter()
        for i in range(0, len(kel), 32):
            m.etiketle(kel[i:i + 32])
        toplu_ms = 1000 * (time.perf_counter() - t) / len(kel)
        tek = []
        for k in kel[:30]:
            t = time.perf_counter()
            m.etiketle([k])
            tek.append(time.perf_counter() - t)
        yaz(f"- Flag modeli ({len(a.flag_model.split('+'))} model, int8): toplu 32 cümle başına {toplu_ms:.1f} ms, "
            f"tek tek {1000 * statistics.median(tek):.1f} ms (ortanca)")
    yaz("- Not: anlam yalnız tanımı olan türlerde ve (ipucu varsa) ipucu kelimesi geçen cümlelerde çalışır; çağrıdaki "
        "cümlelerin çoğu GLiNER'e hiç gitmez.")
    yaz(f"\nİşlemci: {os.cpu_count()} mantıksal çekirdek")

    if a.rapor:
        Path(a.rapor).parent.mkdir(parents=True, exist_ok=True)
        Path(a.rapor).write_text("\n".join(cikti) + "\n", encoding="utf-8")
        print(f"\nrapor → {a.rapor}")


if __name__ == "__main__":
    main()
