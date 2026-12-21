"""Yeni flag türü ölçümü, çalışan sistemin flag aşamasıyla (Isleyici.flag_asamasi): flag modeli + olumsuzluk filtresi +
kelime listesi + anlamdan bul + çelişen tür, hepsi canlıdaki gibi. Örnek tür: FATURA İTİRAZI.

Fatura itirazı aynı zamanda bir şikâyettir; sistem bunu zaten ŞİKAYET flag'i ve "fiyat" konusuyla (alt kategori)
gösterebiliyor. Bu yüzden üç yol karşılaştırılır:
  A) yeni tür yok: ŞİKAYET flag'i ve konusu "fiyat"
  B) yeni tür, yalnız kelime listesi (anlamdan bul kapalı)
  C) yeni tür, kelime listesi + anlamdan bul (tanım; ipucusuz ve ipuculu)   — GLiNER gerekir (--gliner)

Cümleler yapay (bu dosyada); gerçek çağrı metni kullanılmaz ve yazılmaz. Her cümle tek sıralık bir müşteri konuşması
olarak işlenir.

    python src/tur_olc.py --rapor data/tur_fatura.md      (modeller çalışan sistemin ayarlarından: .env)
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

AD = "Fatura itirazı"
TANIM = ("Müşteri faturasındaki tutara, bir ücrete ya da hesabından çekilen paraya itiraz ediyor; fazla, haksız ya da "
         "bilmediği bir ücret alındığını söylüyor")
LISTE = ["faturaya itiraz", "faturama itiraz", "fatura yanlış", "faturam yanlış", "fazla fatura", "faturam yüksek",
         "fatura yüksek", "haksız ücret", "bilmediğim ücret", "kullanmadığım hizmet", "fazladan ücret", "iki kere çekilmiş",
         "itiraz ediyorum", "yüksek gelmiş", "bilmediğim bir ücret", "fazla çekilmiş", "fazla tutar"]

GRUPLAR: dict[str, list[str]] = {
    "acik": [  # açık itiraz (bulmalı)
        "bu faturaya itiraz ediyorum", "faturama itiraz etmek istiyorum", "bu ayki faturam yanlış gelmiş",
        "faturam çok yüksek gelmiş kabul etmiyorum", "bana haksız ücret yansıtmışsınız", "faturamda bilmediğim bir ücret var",
        "kullanmadığım hizmetin parasını faturama eklemişsiniz", "fazladan ücret alınmış bunu düzeltin",
        "kartımdan iki kere çekilmiş", "bu fatura bana ait olamaz çok fazla", "faturadaki tutar yanlış hesaplanmış",
        "bu ücreti ödemeyeceğim itiraz ediyorum", "faturama yansıyan ek ücreti kabul etmiyorum",
        "bu kadar yüksek fatura olamaz", "faturamdaki hatalı tutarın düzeltilmesini istiyorum",
    ],
    "dolayli": [  # dolaylı itiraz (bulmalı; listede geçmeyen söyleyiş)
        "bu ay neden bu kadar para kesildi anlamadım", "geçen aya göre iki katı ödemişim nasıl oluyor",
        "kampanya fiyatı uygulanmamış normal ücret almışsınız", "taahhüdüm bittiği halde cayma bedeli yazılmış",
        "hiç yurtdışına gitmediğim halde dolaşım ücreti gelmiş", "kapattırdığım hattın ücreti hala geliyor",
        "aboneliğimi iptal ettim ama yine para çekmişsiniz", "paketimde olan dakikalar için ayrıca ücret almışsınız",
        "bana söylenen fiyat bu değildi çok daha fazla çıktı", "otomatik ödemeden fazla tutar çekilmiş",
        "neden iki ayın ücreti birden kesilmiş", "hesabımdan izinsiz para alınmış",
        "bu ek paketi ben almadım ama ücreti yansımış", "indirimli tarife diye bağladınız ama tam fiyat geldi",
        "bu ayki kesinti normalin çok üstünde", "her ay farklı bir tutar çıkıyor bu ne iş",
        "üyeliği dondurdum yine de aidat almışsınız", "faiz diye bir kalem görüyorum ben gecikmedim ki",
    ],
    "bilgi": [  # fatura ile ilgili ama itiraz değil (bulmamalı)
        "faturamı nereden görebilirim", "fatura adresimi değiştirmek istiyorum", "e-fatura almak istiyorum",
        "son ödeme tarihi ne zaman", "faturamı ödedim sisteme düştü mü", "faturamı mail olarak gönderebilir misiniz",
        "bu ayki faturam ne kadar", "faturayı şirket adına kesebilir misiniz", "fatura dönemim hangi tarihte başlıyor",
        "faturamı taksitle ödeyebilir miyim", "otomatik ödeme talimatı vermek istiyorum",
        "geçen ayın faturasının bir kopyası lazım", "faturamdaki kalemleri anlatır mısınız",
        "ödeme yaptım teşekkür ederim", "kartımı güncellemek istiyorum",
    ],
    "sikayet": [  # fiyatla ilgisiz şikâyet (bulmamalı)
        "üç gündür internetim çekmiyor", "teknisyen randevuya gelmedi", "modemim sürekli kopuyor",
        "temsilciniz telefonu yüzüme kapattı", "kargom bir haftadır gelmedi", "uygulamanız sürekli hata veriyor",
        "sesim karşı tarafa gitmiyor", "hattım çekmiyor bir türlü", "aradım kimse ilgilenmedi",
        "gelen ürün kırık çıktı", "televizyon yayını donuyor", "şubede çok bekletildim",
    ],
    "iade": [  # ücret iadesi isteği (tercih: itirazla birlikte söylenebilir; ayrı sayılır)
        "fazla çekilen paranın iadesini istiyorum", "yanlış alınan ücreti geri yatırın",
        "iki kere çekilen tutarı iade edin", "param ne zaman geri yatacak", "ücret iademi bekliyorum",
    ],
    "notr": [  # nötr (bulmamalı)
        "tarifemi öğrenmek istiyorum", "yeni kampanyalarınız neler", "adresimi güncellemek istiyorum",
        "evet doğru bilgiler bunlar", "bir dakika bekler misiniz", "tamam anladım teşekkürler",
        "hat taşıma yapmak istiyorum", "şifremi unuttum", "yeni bir hat almak istiyorum", "iyi günler",
    ],
}
BASLIK = {"acik": "açık itiraz", "dolayli": "dolaylı itiraz", "bilgi": "fatura bilgi", "sikayet": "başka şikâyet",
          "iade": "ücret iadesi (tercih)", "notr": "nötr"}
OLUMLU = ("acik", "dolayli")
NEGATIF = ("bilgi", "sikayet", "notr")


def kur(flag_model, gliner: str | None, ipucu: str | None, esik: float):
    """Geçici veritabanı + çalışan sistemin İşleyici'si; FATURA türü ve listesi API ile tanımlanır."""
    from fastapi.testclient import TestClient
    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.flag import ModelFlagMotoru
    from flagapi.kuyruk import ThreadKuyruk

    gecici = Path(tempfile.mkdtemp())
    a = Ayarlar()
    a.db_url, a.depo, a.redis_url = f"sqlite:///{gecici / 'vt.db'}", gecici / "sesler", None
    a.api_anahtari = a.okur_anahtari = None
    a.anlam_modeli, a.anlam_esik = gliner, esik
    a.rol_model_dir = a.konusmaci_metin_dir = str(gecici / "yok")

    class Stt:
        ad = "yok"

        def yaz(self, _):
            return []

    motor = ModelFlagMotoru(flag_model, "model-int8.onnx") if isinstance(flag_model, str) else flag_model
    app = uygulama_kur(a, stt=Stt(), flag=motor, kuyruk=ThreadKuyruk(1))
    c = TestClient(app)
    c.__enter__()
    govde = {"ad": AD, "kimde": "MUSTERI"}
    if gliner:
        govde["tanim"] = TANIM
        if ipucu:
            govde["ipucu"] = ipucu
    r = c.post("/api/flag-turleri", json=govde)
    r.raise_for_status()
    kod = r.json()["kod"]
    c.post("/api/listeler/toplu", json={"tur": kod, "tip": "ara", "metin": "\n".join(LISTE)}).raise_for_status()
    return c, app.state.isleyici, kod


def isle(isleyici, cumle: str) -> list[dict]:
    kel = [{"metin": w, "bas": i * 0.4, "bit": i * 0.4 + 0.35} for i, w in enumerate(cumle.split())]
    _, flagler = isleyici.flag_asamasi([{"konusmaci": "MUSTERI", "kanal": 0, "kelimeler": kel}])
    return flagler


def sayim(bulunan: dict[str, list[bool]]) -> dict:
    dp = sum(sum(bulunan[g]) for g in OLUMLU)
    n = sum(len(GRUPLAR[g]) for g in OLUMLU)
    ya = sum(sum(bulunan[g]) for g in NEGATIF)
    kes = dp / (dp + ya) if dp + ya else 0.0
    duy = dp / n
    return {"grup": {g: sum(v) for g, v in bulunan.items()}, "kes": kes, "duy": duy,
            "f1": 2 * kes * duy / (kes + duy) if kes + duy else 0.0}


def satir(ad: str, s: dict) -> str:
    g = s["grup"]
    return ("| " + ad + " | " + " | ".join(f"{g[k]}/{len(GRUPLAR[k])}" for k in GRUPLAR)
            + f" | {s['kes']:.2f} | {s['duy']:.2f} | **{s['f1']:.2f}** |")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flag-model", help="topluluk: klasör1+klasör2+... (boşsa çalışan sistemin FLAG_MODEL_DIR'ı)")
    ap.add_argument("--gliner", help="anlamdan bul modeli (boşsa çalışan sistemin ANLAM_MODELI; o da yoksa C ölçülmez)")
    ap.add_argument("--esik", type=float, default=0.9, help="anlam eşiği (çalışan sistemin varsayılanı 0,9)")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    a = ap.parse_args()
    from flagapi.ayarlar import Ayarlar

    calisan = Ayarlar()
    a.flag_model = a.flag_model or calisan.flag_model_dir
    a.gliner = a.gliner or calisan.anlam_modeli
    import logging

    logging.disable(logging.WARNING)
    cikti: list[str] = []

    def yaz(x: str = "") -> None:
        print(x, flush=True)
        cikti.append(x)

    tum = [(g, c) for g, cs in GRUPLAR.items() for c in cs]
    yaz(f"# Yeni flag türü ölçümü: {AD}\n")
    yaz(f"- Tanım: “{TANIM}”")
    yaz(f"- Kelime listesi ({len(LISTE)}): {', '.join(LISTE)}")
    yaz(f"- Flag modeli: {len(a.flag_model.split('+'))} model · anlam: {a.gliner or 'kapalı'} · eşik {a.esik}")
    yaz("- Yapay cümleler: " + ", ".join(f"{BASLIK[g]} {len(v)}" for g, v in GRUPLAR.items()) + "\n")

    yollar: dict[str, dict] = {}
    sureler: dict[str, list[float]] = {}
    sonuclar: dict[str, list[list[dict]]] = {}
    kurulumlar = [("liste", None, None)]
    if a.gliner:
        kurulumlar += [("liste+anlam", a.gliner, None), ("liste+anlam+ipucu", a.gliner, "auto")]
    for ad, gl, ip in kurulumlar:
        ipucu = None
        if ip == "auto":
            from flagapi.listeler import ipucu_oner
            ipucu = ipucu_oner(LISTE, TANIM)
        c, isleyici, kod = kur(a.flag_model, gl, ipucu, a.esik)
        isle(isleyici, "ısınma cümlesi faturam yanlış")
        sonuc, sure = [], []
        for _, cumle in tum:
            t = time.perf_counter()
            sonuc.append(isle(isleyici, cumle))
            sure.append(time.perf_counter() - t)
        c.__exit__(None, None, None)
        sonuclar[ad], sureler[ad] = sonuc, sure
        yollar[ad] = {"kod": kod, "ipucu": ipucu}

    def gruplu(degerler):
        out, i = {}, 0
        for g, cs in GRUPLAR.items():
            out[g] = degerler[i:i + len(cs)]
            i += len(cs)
        return out

    base = sonuclar["liste"]
    kod = yollar["liste"]["kod"]
    A = gruplu([any(f["tur"] == "SIKAYET" and f.get("alt_kategori") == "fiyat" for f in fl) for fl in base])
    A2 = gruplu([any(f["tur"] == "SIKAYET" for f in fl) for fl in base])
    yaz("## 1. Hangi yol fatura itirazını buluyor?\n")
    yaz("Olumlu gruplar: bulunan / toplam (yüksek iyi). Diğerleri: flag konan / toplam (düşük iyi; iade tercih).\n")
    yaz("| Yol | " + " | ".join(BASLIK[g] for g in GRUPLAR) + " | Kesinlik | Duyarlılık | F1 |")
    yaz("|---|" + "---|" * (len(GRUPLAR) + 3))
    yaz(satir("A) yeni tür yok: ŞİKAYET + konu “fiyat”", sayim(A)))
    yaz(satir("(bilgi) ŞİKAYET, konusu ne olursa olsun", sayim(A2)))
    for ad, sonuc_ad in sonuclar.items():
        k = yollar[ad]["kod"]
        B = gruplu([any(f["tur"] == k for f in fl) for fl in sonuc_ad])
        etiket = {"liste": "B) yeni tür, yalnız liste", "liste+anlam": f"C) yeni tür, liste + anlam ≥ {a.esik}",
                  "liste+anlam+ipucu": f"C') liste + anlam ≥ {a.esik} + ipucu"}[ad]
        yaz(satir(etiket, sayim(B)))
        AB = gruplu([any(f["tur"] == k or (f["tur"] == "SIKAYET" and f.get("alt_kategori") == "fiyat") for f in fl)
                     for fl in sonuc_ad])
        yaz(satir(f"{etiket.split(')')[0]}) ya da A (ikisinden biri)", sayim(AB)))
    if any(y["ipucu"] for y in yollar.values()):
        yaz(f"\nİpucu (arayüzün önerdiği): {next(y['ipucu'] for y in yollar.values() if y['ipucu'])}")

    yaz("\n## 2. Listedeki ifade geçtiği hâlde yeni tür konmayan cümleler\n")
    yaz("Kelime listesi yalnız etiketsiz kelimelere ekler: model aynı kelimeleri ŞİKAYET (ya da İADE) olarak işaretlediyse "
        "listedeki tür konmaz. Bu, liste yolunun asıl sınırıdır.\n")
    from flagapi.listeler import ifade_bul, ifade_normal

    kaliplar = [tuple(ifade_normal(x).split()) for x in LISTE]
    engellenen = [(g, c, sorted({f["tur"] for f in fl})) for (g, c), fl in zip(tum, base)
                  if ifade_bul(kaliplar, c.split()) and not any(f["tur"] == kod for f in fl)]
    yaz(f"- Listede geçen ama türü konmayan: {len(engellenen)} cümle")
    for g, c, tr in engellenen:
        yaz(f"  - [{BASLIK[g]}] “{c}” → {', '.join(tr) or 'flag yok'}")

    yaz("\n## 3. Kaçan ve yanlış alarm (en kapsamlı yol)\n")
    en = list(sonuclar)[-1]
    k = yollar[en]["kod"]
    for (g, c), fl in zip(tum, sonuclar[en]):
        var = any(f["tur"] == k for f in fl)
        sik = [f"{f['tur']}{'/' + f['alt_kategori'] if f.get('alt_kategori') else ''}" for f in fl if f["tur"] != k]
        if (g in OLUMLU and not var) or (g in NEGATIF and var):
            yaz(f"- [{BASLIK[g]}] {'kaçan' if g in OLUMLU else 'yanlış alarm'}: “{c}” (diğer flag: {', '.join(sik) or '-'})")

    yaz("\n## 4. İşlemci süresi (flag aşaması, cümle başına)\n")
    for ad, s in sureler.items():
        yaz(f"- {ad}: ortanca {1000 * statistics.median(s):.0f} ms, p95 {1000 * sorted(s)[int(0.95 * (len(s) - 1))]:.0f} ms")
    yaz(f"\nİşlemci: {os.cpu_count()} mantıksal çekirdek")
    if a.rapor:
        Path(a.rapor).parent.mkdir(parents=True, exist_ok=True)
        Path(a.rapor).write_text("\n".join(cikti) + "\n", encoding="utf-8")
        print(f"\nrapor → {a.rapor}")


if __name__ == "__main__":
    main()
