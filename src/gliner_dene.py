"""GLiNER2.5-Decide-TR (hazır karar modeli) ile bizim flag modelini AYNI doğrulama cümlelerinde karşılaştırır.
Yol haritası Aşama 2. test3 KULLANILMAZ: cümleler ilk modelin bolum.json'undaki "dogrulama" diyaloglarından gelir.

    pip install gliner2
    python src/gliner_dene.py modeller/flag-model-kendi-v6+modeller/flag-model-kendi-v4f \\
        --gliner sevket09/GLiNER2.5-Decide-TR --rapor docs/gliner_deneme.md

Ölçülenler (hepsi yalnız işlemcide):
  1. Cümle düzeyi kıyas: her müşteri cümlesinde "hangi türler var?" (ŞİKAYET / İPTAL / KÜFÜR / İADE).
     Bizim model kelime düzeyinde bulur; burada cümle düzeyine indirilir (cümlede o türden en az bir flag = var).
     GLiNER'in eşiği doğrulamada taranır (bizim modelin eşikleri de doğrulamada seçilmişti).
  2. Eş anlamlı testi: "başka firmaya geçme" niyeti; kelime listesinde (ornek_listeler/gitme_niyeti.txt) OLMAYAN
     söyleyişlerle yazılmış yapay cümleler + ilgisiz yapay cümleler. Liste ile GLiNER'in yakaladığı oran.
  3. Hız: cümle başına ms ve ortalama çağrıya eklenecek süre.
Rapor yalnızca sayı içerir; çağrı metni yazılmaz. --gliner yerel klasör de olabilir (internetsiz çalıştırma).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")

# GLiNER'e verilen tür tanımları (etiket adı → açıklama). Açıklama modelin kararını yönlendirir.
TANIMLAR = {
    "SIKAYET": "Müşteri bir sorundan, hatadan, gecikmeden ya da kötü hizmetten şikâyet ediyor",
    "IPTAL": "Müşteri aboneliğini, siparişini, poliçesini ya da hizmeti iptal etmek istiyor",
    "KUFUR": "Müşteri küfür ya da hakaret ediyor",
    "IADE": "Müşteri ürünü iade etmek ya da parasını geri almak istiyor",
}
RAKIP_IPUCU = ("başka, rakip, rakib, diğer, öbür, öteki, farklı, firma, şirket, operatör, geçme, geçece, geçiş, "
               "geçti, taşı, ayrıl")
RAKIP_TANIM = {"RAKIP": "Müşteri başka bir firmaya, şirkete ya da operatöre geçmekten söz ediyor"}
ESIKLER = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]

# Eş anlamlı testi: gitme_niyeti.txt'deki ifadeleri BİLEREK kullanmayan "gitme" cümleleri ...
GITME = [
    "rakibinize gidiyorum artık",
    "komşu operatörden teklif aldım, oraya taşınıyorum",
    "bu ay sonunda hattımı başka yere aktarıyorum",
    "x şirketi daha uygun fiyat verdi, onlarla anlaştım",
    "sözleşme bitince sizden ayrılacağım",
    "eşim başka bir operatörde, ben de oraya geçiyorum",
    "rakip şirketin kampanyası çok daha iyi, düşünüyorum",
    "artık sizi tercih etmeyeceğim",
    "aboneliği bitirip diğer şirketle devam edeceğim",
    "bir arkadaş öbür firmayı önerdi, oraya yöneleceğim",
    "sizin yerinize başkasıyla çalışacağım",
    "başka bir sigortacıdan poliçe yaptırdım bile",
    "faturam yüksek, ucuz olan yere kaçacağım",
    "numara taşıma başvurusu yaptım",
    "rakipler bana daha iyi bir paket sundu",
    "müşteriniz olmaktan vazgeçiyorum, diğerine gidiyorum",
    "bundan sonra alışverişimi rakip mağazadan yapacağım",
    "hesabımı kapatıp öbür bankaya taşıyacağım",
    "teklif aldığım yer yarı fiyatına veriyor, oraya geçmeyi planlıyorum",
    "sizden umudu kestim, rakibinizle görüşüyorum",
    "kargomu artık başka kargo şirketiyle göndereceğim",
    "internetimi diğer sağlayıcıya aldırdım",
    "evi taşıyınca farklı bir firmayla anlaşacağım",
    "kardeşimin kullandığı şirkete geçiş yapacağım",
    "bir dahaki sefere başka markayı seçeceğim",
    "sizinle yolları ayırıyorum, rakip daha iyi",
    "elektriği başka tedarikçiden almaya karar verdim",
    "rakip operatörün mağazasına gidip hat açtıracağım",
    "üyeliğimi bitirip başka spor salonuna yazılacağım",
    "kontratım dolunca öteki firmaya geçeceğim",
]
# ... ve gitme niyeti OLMAYAN cümleler (benzer konular dahil: yanlış alarmı ölçmek için)
ILGISIZ = [
    "faturamın son ödeme tarihini öğrenebilir miyim",
    "adres bilgimi güncellemek istiyorum",
    "kargom ne zaman gelir acaba",
    "şifremi unuttum, nasıl sıfırlarım",
    "kampanyanızdan yararlanmak istiyorum",
    "başka bir paketiniz var mı, daha büyük olsun",
    "ödememi kredi kartıyla yapabilir miyim",
    "internet hızım düşük, kontrol eder misiniz",
    "siparişime bir ürün daha eklemek istiyorum",
    "hattıma ek paket tanımlar mısınız",
    "fatura adresimi değiştirmem gerekiyor",
    "teşekkür ederim, çok yardımcı oldunuz",
    "poliçemin kapsamını öğrenmek istiyorum",
    "mağazanızın çalışma saatleri nedir",
    "eşimin hattını da benim faturama ekler misiniz",
    "yeni bir cihaz almak istiyorum taksitle",
    "taşınıyorum, yeni adresime hizmet geliyor mu",
    "rakamları tekrar söyler misiniz",
    "başka bir konuda da sormak istiyorum",
    "firma bilgilerimi faturada görmek istiyorum",
    "kargo şirketiniz hangisi",
    "hesabıma giriş yapamıyorum",
    "üyelik ücretim ne kadar",
    "sözleşmemin bitiş tarihini öğrenebilir miyim",
    "telefonla mı internetten mi başvuru yapılıyor",
    "paketimi yükseltmek istiyorum",
    "dün aradım ama kimse açmadı",
    "kart bilgilerimi güncelledim, geçti mi",
    "abonelik numaramı söyleyeyim",
    "operatör değişikliği değil, sadece tarife soracaktım",
]


# ---------- saf yardımcılar (testli; gliner2 gerekmez) ----------

def cumle_turleri(etiketler: list[str]) -> set[str]:
    """BILOU etiketlerinden cümlede geçen türler."""
    return {e.split("-", 1)[1] for e in etiketler if e != "O" and "-" in e}


def sonuc_olasiliklari(sonuc, gorev: str) -> dict[str, float]:
    """GLiNER classify_text çıktısından etiket → olasılık. Biçimler: {"gorev": [{"label","confidence"}, ...]},
    {"gorev": ["A", "B"]}, {"gorev": {"label","confidence"}}, {"gorev": "A"}."""
    deger = sonuc.get(gorev, sonuc) if isinstance(sonuc, dict) else sonuc
    if isinstance(deger, (str, dict)) or (isinstance(deger, tuple) and len(deger) == 2 and isinstance(deger[0], str)):
        deger = [deger]
    olas: dict[str, float] = {}
    for x in deger or []:
        if isinstance(x, dict) and "label" in x:
            olas[x["label"]] = float(x.get("confidence", x.get("score", 1.0)))
        elif isinstance(x, (tuple, list)) and len(x) == 2:
            olas[str(x[0])] = float(x[1])
        elif isinstance(x, str):
            olas[x] = 1.0
    return olas


def cumle_skoru(gercek: list[set[str]], tahmin: list[set[str]], turler=TURLER) -> dict:
    """Tür başına cümle düzeyi kesinlik / duyarlılık / F1 ve yanlış alarm sayısı."""
    s = {}
    for t in turler:
        dp = sum(t in g and t in h for g, h in zip(gercek, tahmin))
        yp = sum(t not in g and t in h for g, h in zip(gercek, tahmin))
        yn = sum(t in g and t not in h for g, h in zip(gercek, tahmin))
        p = dp / (dp + yp) if dp + yp else 0.0
        r = dp / (dp + yn) if dp + yn else 0.0
        s[t] = {"p": p, "r": r, "f1": 2 * p * r / (p + r) if p + r else 0.0, "gercek": dp + yn, "yanlis": yp}
    s["tam_dogru"] = sum(g == h for g, h in zip(gercek, tahmin)) / max(len(gercek), 1)
    return s


def liste_yakalar(ifadeler: list[str], cumle: str) -> bool:
    from flagapi.listeler import ifade_bul, ifade_normal

    kaliplar = [tuple(ifade_normal(x).split()) for x in ifadeler if ifade_normal(x)]
    return bool(ifade_bul(kaliplar, cumle.split()))


# ---------- ölçüm ----------

def dogrulama_cumleleri(model_adi: str, veri: list[str] | None, en_cok: int) -> list[dict]:
    from baglam import baglam_ekle
    from egit import diyalog_id, oku
    from stt_bicimi import satiri_cevir

    ilk = Path(model_adi.split("+")[0])
    bolum = json.loads((ilk / "bolum.json").read_text(encoding="utf-8"))
    if not veri:
        komut = json.loads((ilk / "egitim_komutu.json").read_text(encoding="utf-8"))
        veri = komut["ayarlar"]["veri"]
    tum = [s for y in veri for s in oku(y)]
    baglam_ekle(tum, 30)
    satirlar = [s for s in tum if bolum.get(diyalog_id(s["id"])) == "dogrulama"
                and s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    satirlar = [x for x in (satiri_cevir(s) for s in satirlar) if x["tokenler"]]
    if en_cok:
        satirlar = satirlar[:en_cok]
    if not satirlar:
        sys.exit("doğrulama cümlesi yok (bolum.json bu veriyle mi üretildi? --veri ile dosyaları verin)")
    return satirlar


HICBIRI = {"HICBIRI": "Bunların hiçbiri yok: sıradan bir soru, bilgi verme, onay ya da teşekkür"}
SORU_COKLU = "Müşterinin bu cümlesinde hangileri var?"


def _sema(model, tanimlar: dict, soru: str):
    """soru = "coklu": tek soruda çok etiket (+ "hiçbiri"); "evet-hayir": her tür için ayrı evet/hayır sorusu
    (aynı şemada, tek geçişte). Model sayfasının önerisi: sınırları açık tanımlar, "hiçbiri" seçeneği, eşik 0."""
    sema = model.create_schema()
    if soru == "coklu":
        sema = sema.classification("tur", {**tanimlar, **HICBIRI}, multi_label=True, cls_threshold=0.0,
                                   prompt=SORU_COKLU)
    else:
        for t, tanim in tanimlar.items():
            sema = sema.classification(t, {"yes": tanim, "no": "Hayır, bu cümlede böyle bir şey yok"},
                                       multi_label=True, cls_threshold=0.0, prompt=f"{tanim} mu?")
    return sema


def _olasilik(sonuc: dict, tanimlar: dict, soru: str) -> dict[str, float]:
    if soru == "coklu":
        o = sonuc_olasiliklari(sonuc, "tur")
        return {t: o.get(t, 0.0) for t in tanimlar}
    out = {}
    for t in tanimlar:
        o = sonuc_olasiliklari(sonuc, t)
        evet, hayir = o.get("yes", 0.0), o.get("no", 0.0)
        out[t] = evet / (evet + hayir) if evet + hayir else 0.0
    return out


def gliner_olasiliklari(model, metinler: list[str], tanimlar: dict, toplu: int,
                        soru: str = "coklu") -> tuple[list[dict], float]:
    sema = _sema(model, tanimlar, soru)
    bas = time.perf_counter()
    if len(metinler) > 1 and hasattr(model, "batch_extract"):
        ham = model.batch_extract(metinler, sema, batch_size=toplu, include_confidence=True)
    else:
        ham = [model.extract(m, sema, include_confidence=True) for m in metinler]
    sure = time.perf_counter() - bas
    return [_olasilik(h, tanimlar, soru) for h in ham], sure


def rakip_olc(a, satirlar: list[dict], diyalog_sayisi: int) -> None:
    """Anlamdan bul (K-031) karar yöntemi ve eşiği: yapay gitme/ilgisiz cümleler + doğrulamanın GERÇEK müşteri
    cümlelerinde "rakip firma" alarm oranı (o cümlelerin çok azında rakip söz konusudur: alarmın çoğu yanlıştır)."""
    from flagapi.anlam import HICBIRI as HICBIRI_TANIM
    from flagapi.anlam import SORU, karar, olasiliklar, sicaklik_oku
    from flagapi.listeler import ifade_bul, ipucu_coz
    from gliner2 import AutoExtractor

    gl = AutoExtractor.from_pretrained(a.gliner, map_location="cpu")
    T = sicaklik_oku(a.gliner)
    tanim = {"RAKIP": RAKIP_TANIM["RAKIP"]}
    sema = gl.create_schema().classification("tur", {**tanim, "HICBIRI": HICBIRI_TANIM}, multi_label=True,
                                             cls_threshold=0.0, prompt=SORU)
    gercek = [" ".join(s["tokenler"]) for s in satirlar]
    metinler = GITME + ILGISIZ + gercek
    bas = time.perf_counter()
    ham = [olasiliklar(h) for h in gl.batch_extract(metinler, sema, batch_size=a.toplu, include_confidence=True)]
    ms = 1000 * (time.perf_counter() - bas) / len(metinler)
    ng, ni = len(GITME), len(ILGISIZ)
    ipucu = ipucu_coz(a.ipucu)
    ipuclu = [bool(ifade_bul(ipucu, m.split())) for m in metinler]
    esikler = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]
    s = ["# Anlamdan bul: \"rakip firma\" karar yöntemi ve eşik (doğrulama, işlemci)", "",
         f"- GLiNER: `{a.gliner}` · calibration.json sıcaklığı: {T:.2f} · cümle başına ~{ms:.0f} ms",
         f"- Yapay: {ng} gitme + {ni} ilgisiz cümle. Gerçek: doğrulamadaki {len(gercek)} müşteri cümlesi "
         f"({diyalog_sayisi} diyalog); bunların çok azında rakip firmadan söz edilir, alarmın çoğu yanlış alarmdır.",
         "- **ayri**: tür kendi olasılığıyla · **yaris**: tür ile \"hiçbiri\" yarışır · **ayri+ipucu**: ayri, yalnız ipucu "
         f"kelimesi geçen cümlede ({len(ipucu)} ipucu: {a.ipucu})",
         f"- Yalnız ipucu (modelsiz): gitme {sum(ipuclu[:ng])}/{ng} · ilgisiz {sum(ipuclu[ng:ng + ni])}/{ni} · "
         f"gerçek cümle {sum(ipuclu[ng + ni:])}/{len(gercek)}",
         "", "| Yöntem | Eşik | Yakalanan gitme | Yanlış alarm (ilgisiz) | Gerçek cümlede alarm | Oran |",
         "| --- | --- | --- | --- | --- | --- |"]
    for yontem in ("ayri", "yaris", "ayri+ipucu"):
        for e in esikler:
            k = [bool(karar(o, ["RAKIP"], e, yontem.split("+")[0], T)) and (yontem != "ayri+ipucu" or ip)
                 for o, ip in zip(ham, ipuclu)]
            alarm = sum(k[ng + ni:])
            s.append(f"| {yontem} | {e} | {sum(k[:ng])} / {ng} | {sum(k[ng:ng + ni])} / {ni} | {alarm} / {len(gercek)} | "
                     f"%{100 * alarm / max(len(gercek), 1):.1f} |")
    metin = "\n".join(s) + "\n"
    print(metin)
    if a.rapor:
        Path(a.rapor).write_text(metin, encoding="utf-8")
        print(f"yazıldı → {a.rapor}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="bizim flag modeli: klasör ya da klasör1+klasör2")
    ap.add_argument("--gliner", required=True, help="GLiNER2.5-Decide-TR: Hugging Face kimliği ya da yerel klasör")
    ap.add_argument("--veri", nargs="+", help="BILOU dosyaları (verilmezse modelin egitim_komutu.json'undan)")
    ap.add_argument("--onnx", default="model-int8.onnx")
    ap.add_argument("--en-cok", type=int, default=0, help="en çok kaç doğrulama cümlesi (0 = hepsi)")
    ap.add_argument("--toplu", type=int, default=8, help="GLiNER toplu işleme boyu")
    ap.add_argument("--soru", choices=["coklu", "evet-hayir", "ikisi"], default="ikisi",
                    help="coklu: tek soruda tüm türler; evet-hayir: her tür için ayrı soru; ikisi: ikisini de ölç")
    ap.add_argument("--is-parcacigi", type=int, default=0, help="torch iş parçacığı (0 = varsayılan)")
    ap.add_argument("--liste", default="ornek_listeler/gitme_niyeti.txt", help="eş anlamlı testi için kelime listesi")
    ap.add_argument("--rapor", help="sonuçları bu .md dosyasına da yaz")
    ap.add_argument("--ipucu", default=RAKIP_IPUCU, help="rakip ölçümünde ipucu kelimeleri (virgülle)")
    ap.add_argument("--yalniz-rakip", action="store_true",
                    help="yalnız 'rakip firma' alarm ölçümü (yarış / ayrı yöntem, eşik taraması); dört tür kıyası atlanır")
    a = ap.parse_args()

    import torch
    from gliner2 import AutoExtractor
    from tahmin import model_ac

    if a.is_parcacigi:
        torch.set_num_threads(a.is_parcacigi)

    satirlar = dogrulama_cumleleri(a.model, a.veri, a.en_cok)
    diyalog = {s["id"].rsplit("_", 1)[0] for s in satirlar}
    cumle_per_cagri = len(satirlar) / max(len(diyalog), 1)
    gercek = [cumle_turleri(s["etiketler"]) for s in satirlar]
    print(f"{len(satirlar)} doğrulama müşteri cümlesi, {len(diyalog)} diyalog")

    if a.yalniz_rakip:
        rakip_olc(a, satirlar, len(diyalog))
        return

    # bizim model (eşikleri klasördeki esikler.json / toplu_esikler.json'dan)
    bizim = model_ac(a.model, onnx=a.onnx or None)
    cumleler = [s["tokenler"] for s in satirlar]
    bas = time.perf_counter()
    olas = []
    for i in range(0, len(cumleler), 32):
        olas += bizim.kelime_olasiliklari(cumleler[i: i + 32], [s.get("baglam", []) for s in satirlar[i: i + 32]])
    bizim_sure = time.perf_counter() - bas
    bizim_tahmin = [cumle_turleri(e) for e in bizim.coz(cumleler, olas)]
    bizim_skor = cumle_skoru(gercek, bizim_tahmin)

    # GLiNER: her soru biçimi için ayrı ölçüm
    gl = AutoExtractor.from_pretrained(a.gliner, map_location="cpu")
    metinler = [" ".join(s["tokenler"]) for s in satirlar]
    ifadeler = [x.strip() for x in Path(a.liste).read_text(encoding="utf-8").splitlines() if x.strip()]
    liste_gitme = sum(liste_yakalar(ifadeler, c) for c in GITME)
    liste_ilgisiz = sum(liste_yakalar(ifadeler, c) for c in ILGISIZ)
    bicimler = ["coklu", "evet-hayir"] if a.soru == "ikisi" else [a.soru]
    sonuc = {}
    for bicim in bicimler:
        print(f"GLiNER ({bicim}) ölçülüyor…", flush=True)
        gl_olas, gl_sure = gliner_olasiliklari(gl, metinler, TANIMLAR, a.toplu, bicim)
        tek_sure = []
        for m in metinler[: min(30, len(metinler))]:  # toplu olmadan, tek tek (canlı kullanıma yakın)
            b = time.perf_counter()
            gliner_olasiliklari(gl, [m], TANIMLAR, 1, bicim)
            tek_sure.append(time.perf_counter() - b)
        skorlar = {e: cumle_skoru(gercek, [{t for t, p in o.items() if p >= e} for o in gl_olas]) for e in ESIKLER}
        esik = max(ESIKLER, key=lambda e: statistics.mean(skorlar[e][t]["f1"] for t in TURLER))
        r_olas, _ = gliner_olasiliklari(gl, GITME + ILGISIZ, RAKIP_TANIM, a.toplu, bicim)
        rakip = {}
        for e in ESIKLER:
            evet = [o.get("RAKIP", 0.0) >= e for o in r_olas]
            rakip[e] = (sum(evet[: len(GITME)]), sum(evet[len(GITME):]))
        sonuc[bicim] = {"skorlar": skorlar, "esik": esik, "rakip": rakip,
                        "ms": 1000 * gl_sure / len(metinler), "ms_tek": 1000 * statistics.mean(tek_sure)}

    # rapor (yalnız sayılar)
    ms_biz = 1000 * bizim_sure / len(metinler)
    s = ["# GLiNER2.5-Decide-TR denemesi (doğrulama seti, işlemci)", "",
         f"- Bizim model: `{Path(a.model.split('+')[0]).name}{'+…' if '+' in a.model else ''}` · GLiNER: `{a.gliner}`",
         f"- {len(satirlar)} müşteri cümlesi, {len(diyalog)} diyalog (çağrı başına ~{cumle_per_cagri:.1f} müşteri cümlesi). "
         "test3 kullanılmadı.",
         "- Soru biçimleri: **coklu** = tek soruda tüm türler (+ \"hiçbiri\"); **evet-hayir** = her tür için ayrı soru.",
         "- GLiNER eşiği doğrulamada seçildi: " + " · ".join(f"{b} **{v['esik']}**" for b, v in sonuc.items())
         + " (bizim modelin eşikleri de doğrulamada seçilmişti).", "",
         "## 1. Cümle düzeyi kıyas (P / R / F1 · yanlış alarm)", "",
         "| Tür | Gerçek cümle | Bizim | " + " | ".join(f"GLiNER {b}" for b in sonuc) + " |",
         "| --- | --- | --- | " + " | ".join("---" for _ in sonuc) + " |"]
    for t in TURLER:
        b = bizim_skor[t]
        hucre = [f"{b['p']:.2f} / {b['r']:.2f} / **{b['f1']:.2f}** · {b['yanlis']}"]
        for v in sonuc.values():
            g = v["skorlar"][v["esik"]][t]
            hucre.append(f"{g['p']:.2f} / {g['r']:.2f} / **{g['f1']:.2f}** · {g['yanlis']}")
        s.append(f"| {t} | {b['gercek']} | " + " | ".join(hucre) + " |")
    s += ["", "Cümlenin tür kümesini tam doğru bilme: bizim %" + f"{100 * bizim_skor['tam_dogru']:.1f}" + "".join(
        f" · {b} %{100 * v['skorlar'][v['esik']]['tam_dogru']:.1f}" for b, v in sonuc.items()), ""]
    for b, v in sonuc.items():
        s.append(f"Eşik taraması, {b} (ortalama F1): " + " · ".join(
            f"{e}: {statistics.mean(v['skorlar'][e][t]['f1'] for t in TURLER):.2f}" for e in ESIKLER))
    s += ["", "## 2. Eş anlamlı testi (\"başka firmaya geçme\")", "",
          f"{len(GITME)} gitme cümlesi (listedeki ifadeler kullanılmadan) + {len(ILGISIZ)} ilgisiz cümle, hepsi yapay.", "",
          "| Yöntem | Yakalanan gitme | Yanlış alarm (ilgisiz) |", "| --- | --- | --- |",
          f"| Kelime listesi ({len(ifadeler)} ifade) | {liste_gitme} / {len(GITME)} | {liste_ilgisiz} / {len(ILGISIZ)} |"]
    for b, v in sonuc.items():
        for e in ESIKLER:
            s.append(f"| GLiNER {b}, eşik {e} | {v['rakip'][e][0]} / {len(GITME)} | {v['rakip'][e][1]} / {len(ILGISIZ)} |")
    s += ["", "## 3. Hız (işlemci)", "", f"- Bizim model: cümle başına ~{ms_biz:.1f} ms (toplu)"]
    for b, v in sonuc.items():
        s += [f"- GLiNER {b}: cümle başına ~{v['ms']:.0f} ms (toplu {a.toplu}), tek tek ~{v['ms_tek']:.0f} ms; "
              f"ortalama çağrıya ek ~{v['ms'] * cumle_per_cagri / 1000:.1f} sn"]
    s += [f"- torch iş parçacığı: {torch.get_num_threads()}", ""]
    metin = "\n".join(s)
    print(metin)
    if a.rapor:
        Path(a.rapor).write_text(metin, encoding="utf-8")
        print(f"yazıldı → {a.rapor}")


if __name__ == "__main__":
    main()
