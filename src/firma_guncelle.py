"""Firma içi öğrenme: arayüzde incelenip onaylanan çağrılarla flag modelini FİRMANIN KENDİ SUNUCUSUNDA günceller.

Hiçbir veri dışarı çıkmaz; internet gerekmez. Çalışan sistem değiştirilmez: yeni model ayrı klasöre yazılır,
eskisiyle aynı testlerde karşılaştırılır ve yalnız KABUL çıkarsa geçiş komutu verilir. Geçiş elle yapılır
(FLAG_MODEL_DIR), geri dönmek için eski değere çevirmek yeterli.

    # 1) Önce ne kadar incelenmiş veri olduğunu gör (eğitim yok, birkaç saniye):
    python src/firma_guncelle.py --mevcut modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g --kuru

    # 2) Yeterliyse güncelle (ekran kartıyla ~5–15 dk, işlemciyle daha uzun):
    python src/firma_guncelle.py --mevcut modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g \\
        --cikti modeller/flag-model-firma-2026-12

Adımlar:
  1. İncelenmiş çağrılar veritabanından alınır (src/inceleme_aktar.py ile aynı kural: her flag'ine karar verilmiş
     çağrılar). Çağrı düzeyinde kalıcı ayrım: %80 eğitim, %20 firma testi. Dosyalar data/firma/ altında kalır.
  2. Yeterlilik: en az --en-az-cagri incelenmiş çağrı ve eğitimde en az --en-az-flag flag. Azsa durur.
  3. Mevcut topluluğun İLK modeli, firma verisi + şablon verisi (unutmayı azaltır) ile düşük öğrenme oranında
     birkaç epok ince ayarlanır (src/egit.py). Diğer modeller (ör. küfürde güçlü v4f) aynen kalır.
  4. ONNX int8 (src/onnx_cevir.py). Tür eşikleri varsayılan olarak ÇALIŞAN modelden aynen alınır: küçük firma
     doğrulama payında yeniden seçilen eşikler uç değerlere kaçabiliyor (16.12: v7'de İADE −3,0 seçildi ve test2'de
     İADE 0,90 → 0,83 düştü; örneği olmayan türe −3,0). --esik-ayarla ile yine de yeniden seçilir.
  5. Karşılaştırma: eski ve yeni topluluk (a) firma testinde, (b) --genel-test verildiyse genel testte.
  6. Karar (karar() fonksiyonu): firma testinde ortalama esnek F1 düşmemeli ve yeterli örneği olan hiçbir tür
     --en-cok-dusus'ten fazla düşmemeli; genel testte de hiçbir tür bundan fazla düşmemeli. Rapor:
     <cikti>/guncelleme_raporu.md (yalnız sayılar).

Notlar:
  - PyTorch ağırlığı (model.safetensors) gerekir: çalışma paketi yalnız ONNX içerir; eğitilebilir paket için
    src/modelleri_paketle.py --egitilebilir.
  - Yalnız modelin dört temel türü (ŞİKAYET / İPTAL / KÜFÜR / İADE) eğitilir. Firmanın kendi türleri (kelime listesi,
    anlamdan bul) modelsizdir; onlar arayüzden ayarlanır.
  - Firma testi her güncellemede yeniden kullanıldığı için zamanla "kör" olmaktan çıkar; yeni incelenen çağrılar
    testi büyüttükçe bu etki azalır.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
sys.path.insert(0, str(KOK / "backend"))

TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")


# ---------------------------------------------------------------- saf yardımcılar (testli)

def veri_ozeti(satirlar: list[dict]) -> dict:
    """Müşteri/temsilci sıra sayısı, çağrı sayısı, tür başına flag (öbek) sayısı."""
    from bilou import bilou_to_spans

    cagri = {s["id"].rsplit("_", 1)[0] for s in satirlar}
    tur = dict.fromkeys(TURLER, 0)
    for s in satirlar:
        for sp in bilou_to_spans(s["tokenler"], s["etiketler"]):
            tur[sp["tur"]] = tur.get(sp["tur"], 0) + 1
    return {"cagri": len(cagri), "sira": len(satirlar), "flag": sum(tur.values()), "tur": tur}


def yeterli_mi(egitim: dict, test: dict, en_az_cagri: int, en_az_flag: int) -> tuple[bool, str]:
    if egitim["cagri"] + test["cagri"] < en_az_cagri:
        return False, (f"incelenmiş çağrı {egitim['cagri'] + test['cagri']} < {en_az_cagri}: arayüzde daha çok çağrıyı "
                       "baştan sona inceleyin (her flag'e ✓ / ✗ / Tür, kaçanlara 'Flag / listeye ekle')")
    if egitim["flag"] < en_az_flag:
        return False, f"eğitim payında flag {egitim['flag']} < {en_az_flag}: daha çok incelenmiş çağrı gerekli"
    if test["flag"] == 0:
        return False, "firma testinde hiç flag yok: karşılaştırma yapılamaz (daha çok incelenmiş çağrı gerekli)"
    return True, "yeterli"


def karar(eski: dict, yeni: dict, eski_genel: dict | None = None, yeni_genel: dict | None = None,
          en_cok_dusus: float = 0.03, en_az_ornek: int = 5) -> tuple[bool, list[str]]:
    """Skorlar karsilastir.skorla() biçiminde ({"f1": {tür: f1|None}, "gercek": {tür: n}, ...}).
    Kabul: firma testinde ortalama F1 düşmez ve (yeterli örnekli) hiçbir tür en_cok_dusus'ten fazla düşmez;
    genel test verildiyse orada da hiçbir tür en_cok_dusus'ten fazla düşmez."""
    nedenler: list[str] = []

    def turler(s: dict) -> list[str]:
        return [t for t in TURLER if s["f1"].get(t) is not None and s["gercek"].get(t, 0) >= en_az_ornek]

    ortak = turler(eski)
    if not ortak:
        return False, [f"firma testinde {en_az_ornek}+ örnekli tür yok: karar verilemez (daha çok incelenmiş çağrı)"]
    ort_e = sum(eski["f1"][t] for t in ortak) / len(ortak)
    ort_y = sum(yeni["f1"][t] or 0.0 for t in ortak) / len(ortak)
    if ort_y < ort_e:
        nedenler.append(f"firma testi ortalama F1 düştü: {ort_e:.3f} → {ort_y:.3f}")
    for t in ortak:
        if (yeni["f1"][t] or 0.0) < eski["f1"][t] - en_cok_dusus:
            nedenler.append(f"firma testi {t}: {eski['f1'][t]:.2f} → {yeni['f1'][t] or 0:.2f}")
    if eski_genel is not None and yeni_genel is not None:
        for t in turler(eski_genel):
            if (yeni_genel["f1"][t] or 0.0) < eski_genel["f1"][t] - en_cok_dusus:
                nedenler.append(f"genel test {t}: {eski_genel['f1'][t]:.2f} → {yeni_genel['f1'][t] or 0:.2f}")
    return not nedenler, nedenler


def egitim_komutu(ilk_model: str, cikti: str, egitim: str, test: str, sablon: str | None, baglam: int,
                  epok: float, ogrenme_orani: float, tohum: int) -> list[str]:
    k = [sys.executable, str(KOK / "src" / "egit.py"), "--veri", egitim, "--test-veri", test, "--model", ilk_model,
         "--cikti", cikti, "--epok", str(epok), "--ogrenme-orani", str(ogrenme_orani), "--dogrulama-orani", "0.15",
         "--sabir", "2", "--tohum", str(tohum)]
    if sablon:
        k += ["--ek-egitim", sablon]
    if baglam:
        k += ["--baglam", str(baglam)]
    return k


def rapor_yaz(yol: Path, bilgi: dict) -> str:
    def tablo(baslik: str, eski: dict, yeni: dict) -> list[str]:
        s = [f"### {baslik}", "", "| | eski | yeni |", "|---|---|---|"]
        for t in TURLER:
            if eski["gercek"].get(t):
                f = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
                s.append(f"| {t} (örnek {eski['gercek'][t]}) | {f(eski['f1'][t])} | {f(yeni['f1'][t])} |")
        s += [f"| cümle düzeyi doğru | %{100 * eski['cumle']:.0f} | %{100 * yeni['cumle']:.0f} |",
              f"| yanlış alarm | {eski['yanlis']} | {yeni['yanlis']} |",
              f"| kaçırılan | {eski['kacan']} | {yeni['kacan']} |", ""]
        return s

    m = ["# Firma içi model güncellemesi", "",
         f"Tarih: {bilgi['tarih']} · eski: `{bilgi['eski']}` · yeni: `{bilgi['yeni']}`", "",
         f"Veri: eğitim {bilgi['egitim']['cagri']} çağrı / {bilgi['egitim']['flag']} flag · "
         f"firma testi {bilgi['test']['cagri']} çağrı / {bilgi['test']['flag']} flag", ""]
    m += tablo("Firma testi", bilgi["skor"]["eski"], bilgi["skor"]["yeni"])
    if bilgi["skor"].get("eski_genel"):
        m += tablo("Genel test", bilgi["skor"]["eski_genel"], bilgi["skor"]["yeni_genel"])
    m += [f"**Karar: {'KABUL' if bilgi['kabul'] else 'RET'}**", ""]
    m += [f"- {n}" for n in bilgi["nedenler"]]
    if bilgi["kabul"]:
        m += ["", f"Geçmek için backend ayarında `FLAG_MODEL_DIR={bilgi['ortam']}` yapıp arka ucu yeniden başlatın.",
              f"Geri dönmek için: `FLAG_MODEL_DIR={bilgi['eski_ortam']}`."]
    metin = "\n".join(m) + "\n"
    yol.write_text(metin, encoding="utf-8")
    return metin


def esik_kopyala(mevcut: str, yeni: str) -> dict:
    """Çalışan modelin tür eşiklerini yeni modele yazar (tek model: esikler.json; topluluk: ilk klasörün
    toplu_esikler.json'unda topluluk adıyla). Döner: kopyalanan eşikler ({} = eşiksiz)."""
    from tahmin import topluluk_adi

    def oku(ad: str) -> dict:
        k = ad.split("+")
        if len(k) == 1:
            y = Path(k[0]) / "esikler.json"
            return json.loads(y.read_text(encoding="utf-8-sig")) if y.exists() else {}
        y = Path(k[0]) / "toplu_esikler.json"
        return json.loads(y.read_text(encoding="utf-8-sig")).get(topluluk_adi(k), {}) if y.exists() else {}

    esik = oku(mevcut)
    k = yeni.split("+")
    if len(k) == 1:
        (Path(k[0]) / "esikler.json").write_text(json.dumps(esik, ensure_ascii=False), encoding="utf-8")
    else:
        y = Path(k[0]) / "toplu_esikler.json"
        hepsi = json.loads(y.read_text(encoding="utf-8-sig")) if y.exists() else {}
        hepsi[topluluk_adi(k)] = esik
        y.write_text(json.dumps(hepsi, ensure_ascii=False, indent=1), encoding="utf-8")
    return esik


# ---------------------------------------------------------------- ölçüm (model gerekir)

def test_satirlari(yollar: list[str]) -> list[dict]:
    """karsilastir.py --hepsi ile aynı hazırlık: bağlam, yalnız müşteri, STT biçimi."""
    from baglam import baglam_ekle
    from egit import oku
    from stt_bicimi import satiri_cevir

    tum = [s for y in yollar for s in oku(y)]
    baglam_ekle(tum, 30, kaynak=tum)
    sat = [s for s in tum if s.get("konusmaci", "MUSTERI") == "MUSTERI"]
    return [x for x in (satiri_cevir(s) for s in sat) if x["tokenler"]]


def skor(model_yolu: str, satirlar: list[dict]) -> dict:
    from karsilastir import skorla
    from tahmin import model_ac

    model = model_ac(model_yolu, onnx="model-int8.onnx")
    tahmin = []
    for i in range(0, len(satirlar), 32):
        p = satirlar[i: i + 32]
        tahmin += model.etiketle([s["tokenler"] for s in p], baglamlar=[s["baglam"] for s in p])
    return skorla(satirlar, tahmin)


def calistir(komut: list[str]) -> None:
    print("→", " ".join(Path(x).name if i == 0 else x for i, x in enumerate(komut)), flush=True)
    r = subprocess.run(komut, cwd=KOK)
    if r.returncode:
        sys.exit(f"adım başarısız (çıkış kodu {r.returncode}); yeni model kullanılmayacak, çalışan sistem değişmedi")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mevcut", required=True, help="çalışan flag modeli (FLAG_MODEL_DIR ile aynı): a ya da a+b")
    ap.add_argument("--cikti", help="yeni modelin klasörü (ör. modeller/flag-model-firma-2026-12)")
    ap.add_argument("--kuru", action="store_true", help="yalnız veriyi çıkar ve yeterliliği söyle, eğitme")
    ap.add_argument("--db", help="varsayılan: backend ayarındaki veritabanı")
    ap.add_argument("--veri-klasoru", default=str(KOK / "data" / "firma"))
    ap.add_argument("--genel-test", nargs="*", default=[],
                    help="ek genel test (BILOU), ör. data/bilou/test2_altin.jsonl: genel başarının düşmediğini görmek için")
    ap.add_argument("--en-az-cagri", type=int, default=30)
    ap.add_argument("--en-az-flag", type=int, default=100)
    ap.add_argument("--en-cok-dusus", type=float, default=0.03, help="tür başına izin verilen en çok F1 düşüşü")
    ap.add_argument("--sablon-adet", type=int, default=1000, help="unutmayı azaltan şablon diyaloğu (0 = yok)")
    ap.add_argument("--epok", type=float, default=3)
    ap.add_argument("--ogrenme-orani", type=float, default=2e-5)
    ap.add_argument("--tohum", type=int, default=42)
    ap.add_argument("--esik-ayarla", action="store_true",
                    help="tür eşiklerini firma verisinde yeniden seç (varsayılan: çalışan modelinkini koru)")
    a = ap.parse_args()

    from inceleme_aktar import aktar, yaz

    from flagapi.ayarlar import Ayarlar
    from flagapi.db import baglan

    klasorler = a.mevcut.split("+")
    ilk = Path(klasorler[0])
    vk = Path(a.veri_klasoru)
    _, Oturum = baglan(a.db or Ayarlar().db_url)
    egitim, test, say = aktar(Oturum, 0.2)
    eg_yol, te_yol = vk / "incelenmis_egitim.jsonl", vk / "incelenmis_test.jsonl"
    yaz(eg_yol, egitim)
    yaz(te_yol, test)
    oz_e, oz_t = veri_ozeti(egitim), veri_ozeti(test)
    print(f"incelenmiş çağrı: {say['alinan']} (yarım incelenmiş, alınmadı: {say['yarim']}; hiç incelenmemiş: "
          f"{say['incelenmemis']})")
    print(f"eğitim: {oz_e['cagri']} çağrı, {oz_e['flag']} flag {oz_e['tur']}")
    print(f"test  : {oz_t['cagri']} çağrı, {oz_t['flag']} flag {oz_t['tur']}")
    tamam, neden = yeterli_mi(oz_e, oz_t, a.en_az_cagri, a.en_az_flag)
    print("yeterlilik:", neden)
    if a.kuru:
        return
    if not tamam:
        sys.exit(2)
    if not a.cikti:
        sys.exit("--cikti gerekli (yeni modelin klasörü)")
    if not (ilk / "model.safetensors").exists():
        sys.exit(f"{ilk}/model.safetensors yok: ince ayar için PyTorch ağırlığı gerekir "
                 "(eğitilebilir paket: src/modelleri_paketle.py --egitilebilir)")
    cikti = Path(a.cikti)
    if cikti.exists() and any(cikti.iterdir()):
        sys.exit(f"{cikti} boş değil: başka bir klasör adı verin (eski modeller silinmez)")

    from baglam import baglam_ayari

    sablon = None
    if a.sablon_adet:
        from sablon_veri import uret

        sablon = vk / "sablon.jsonl"
        yaz(sablon, uret(a.sablon_adet, a.tohum, surum=6))
    t0 = time.time()
    calistir(egitim_komutu(str(ilk), str(cikti), str(eg_yol), str(te_yol), str(sablon) if sablon else None,
                           baglam_ayari(ilk), a.epok, a.ogrenme_orani, a.tohum))
    calistir([sys.executable, str(KOK / "src" / "onnx_cevir.py"), str(cikti)])
    yeni = "+".join([str(cikti)] + klasorler[1:])
    if a.esik_ayarla:
        calistir([sys.executable, str(KOK / "src" / "esik_ayarla.py"), yeni, "--veri", str(eg_yol)])
    else:
        print("eşikler çalışan modelden alındı:", esik_kopyala(a.mevcut, yeni))

    firma = test_satirlari([str(te_yol)])
    skorlar = {"eski": skor(a.mevcut, firma), "yeni": skor(yeni, firma)}
    if a.genel_test:
        genel = test_satirlari(a.genel_test)
        skorlar["eski_genel"], skorlar["yeni_genel"] = skor(a.mevcut, genel), skor(yeni, genel)
    kabul, nedenler = karar(skorlar["eski"], skorlar["yeni"], skorlar.get("eski_genel"), skorlar.get("yeni_genel"),
                            a.en_cok_dusus)
    if kabul:
        nedenler = ["firma testinde düşüş yok" + (", genel testte de düşüş yok" if a.genel_test else "")]
    ad = lambda yol: "+".join(Path(x).name for x in yol.split("+"))  # noqa: E731
    bilgi = {"tarih": time.strftime("%Y-%m-%d %H:%M"), "eski": a.mevcut, "yeni": yeni, "egitim": oz_e, "test": oz_t,
             "skor": skorlar, "kabul": kabul, "nedenler": nedenler, "ortam": ad(yeni), "eski_ortam": ad(a.mevcut),
             "sure_dk": round((time.time() - t0) / 60, 1)}
    (cikti / "guncelleme.json").write_text(json.dumps(bilgi, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + rapor_yaz(cikti / "guncelleme_raporu.md", bilgi))


if __name__ == "__main__":
    main()
