"""YouTube'daki GERÇEK Türkçe konuşmalardan şikâyet / iptal / küfür geçen kesitleri bulur ve sesini indirir.

Kaynak: YODAS (espnet/yodas, CC BY 3.0) — Creative Commons lisanslı YouTube videolarının sesi + altyazısı.
  tr000: elle yüklenmiş altyazı (~589 saat)   tr100: otomatik altyazı (~4068 saat)

İki adım (bant genişliği için: önce yalnız altyazılar, sonra yalnız gereken ses paketleri):

    python src/yodas_ara.py ara    --alt-kume tr000             # ~50-100 MB altyazı indirir, aday listesini yazar
    python src/yodas_ara.py indir  --en-iyi 30 --en-cok-paket 2  # adayların sesini çıkarır (paket başına ~1 GB akış)

Çıktı: data/yodas/adaylar.jsonl (adım 1), data/yodas/*.wav + data/yodas/bulunan.jsonl (adım 2).
Wav'lar arayüzde Ses Analizi'ne sürüklenebilir (tek kanal: hepsi müşteri sayılır).
Not: altyazılar doğru cevap değildir (elle yüklenmiş olsa da hatalı olabilir); flag doğru cevabı için
Veri İnceleme'de elle etiketlenmelidir. Ses ve metin videoların sahiplerine aittir: atıf için video kimliği saklanır.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import tarfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import tokenize  # noqa: E402
from gercek_etiketle import DISLA  # noqa: E402
from kufur_sozluk import kufur_bul  # noqa: E402

KOK = Path(__file__).parent.parent
CIKTI = KOK / "data" / "yodas"
REPO = "espnet/yodas"

KALIPLAR = {
    "SIKAYET": re.compile(
        r"müşteri hizmet|şikayet|şikâyet|rezalet|mağdur|berbat|kimse (ilgilen|dönmedi|dönüş|açmıyor|cevap)|"
        r"(saatlerdir|günlerdir|haftalardır|aylardır) (bekl|arıyor|ulaşam)|ulaşamıyorum|çözülmedi|çözmediler|"
        r"kargo\w* (gelmedi|gelmiyor|kayboldu)|param\w* (iade|yatmadı|geri)|iade (etmiyor|etmediler|yapmıyor)|"
        r"fatura\w* (fazla|yanlış|yüksek)|arıza|kesinti|bozuk geldi|dolandır|hizmet\w* (kötü|berbat|rezil)"),
    "IPTAL": re.compile(
        r"iptal (et|ett|edin|edeceğim|etmek|ettir)|abonel\w* (iptal|sonlandır|bitir)|"
        r"hattımı (kapat|taşı)|başka (operatöre|firmaya|şirkete|bankaya) geç|cayma bedel|taahhüd?\w* (boz|iptal)"),
    "IADE": re.compile(
        r"(param\w*|ücret\w*|ürün\w*) (iade|geri) (et|ist|yap|ver|gönder)|iade (etmek|edin|istiyorum|talep)|"
        r"iadesini (ist|talep|yap)|geri ödeme"),
}
# videoların büyük kısmı ilgisiz (oyun, ders, haber); çağrı/tüketici bağlamı puanı yükseltir
BAGLAM = re.compile(r"müşteri|temsilci|operatör|abone|fatura|kargo|sipariş|çağrı merkez|aradım|telefon|"
                    r"tüketici|hakem heyeti|internet|banka|kart")


def _kucuk(m: str) -> str:
    return m.replace("I", "ı").replace("İ", "i").lower()


def puanla(metin: str) -> dict | None:
    """Bir altyazı satırı için bulunan türler; ilgisizse None."""
    k = _kucuk(metin)
    if DISLA.search(k):
        return None
    # konuşma olmayan altyazılar: etiket/anahtar kelime listesi ("türknet,türknet nasıl,..."), şarkı sözü
    if k.count(",") >= 6 or "♪" in k or "[müzik]" in k:
        return None
    turler = {t: [m.group(0) for m in r.finditer(k)] for t, r in KALIPLAR.items()}
    kelimeler = [t[0] for t in tokenize(k)]
    kufur = [" ".join(kelimeler[b: e + 1]) for b, e in kufur_bul(kelimeler)]
    if kufur:
        turler["KUFUR"] = kufur
    turler = {t: v for t, v in turler.items() if v}
    if not turler:
        return None
    return {"turler": turler, "puan": sum(len(v) for v in turler.values()) + (2 if BAGLAM.search(k) else 0)}


def video_kimligi(utt_id: str) -> str:
    """YODAS kesit kimliği YouTube video kimliğiyle (11 karakter) başlar."""
    return utt_id[:11]


def _hf():
    from huggingface_hub import HfApi, hf_hub_download, hf_hub_url

    return HfApi(), hf_hub_download, hf_hub_url


def ara(alt_kume: str, en_cok_dosya: int | None) -> None:
    api, indir_, _ = _hf()
    dosyalar = sorted(f for f in api.list_repo_files(REPO, repo_type="dataset")
                      if f.startswith(f"data/{alt_kume}/text/") and f.endswith(".txt"))[:en_cok_dosya]
    print(f"{alt_kume}: {len(dosyalar)} altyazı dosyası taranacak")
    CIKTI.mkdir(parents=True, exist_ok=True)
    adaylar, satir = [], 0
    for yol in dosyalar:
        paket = Path(yol).stem
        yerel = indir_(REPO, yol, repo_type="dataset")
        kesitler = []
        for l in open(yerel, encoding="utf-8"):
            p = l.strip().split(maxsplit=1)
            if len(p) == 2:
                kesitler.append(p)
        satir += len(kesitler)
        video = defaultdict(list)
        for utt, metin in kesitler:
            video[video_kimligi(utt)].append(utt)
        metinler = dict(kesitler)
        for utt, metin in kesitler:
            p = puanla(metin)
            if p:
                ayni = sorted(video[video_kimligi(utt)])
                i = ayni.index(utt)
                adaylar.append({"utt_id": utt, "video": video_kimligi(utt), "alt_kume": alt_kume, "paket": paket,
                                "metin": metin, **p, "komsular": ayni[max(0, i - 1): i + 2],
                                "baglam_metni": " ".join(metinler[u] for u in ayni[max(0, i - 1): i + 2])})
        print(f"  {yol}: {len(kesitler)} kesit, toplam aday {len(adaylar)}")
    adaylar.sort(key=lambda a: -a["puan"])
    yol = CIKTI / f"adaylar_{alt_kume}.jsonl"
    yol.write_text("".join(json.dumps(a, ensure_ascii=False) + "\n" for a in adaylar), encoding="utf-8")
    sayac = defaultdict(int)
    for a in adaylar:
        for t in a["turler"]:
            sayac[t] += 1
    print(f"\n{satir} kesit tarandı → {len(adaylar)} aday ({dict(sayac)}) → {yol}\nEn yüksek puanlı 15:")
    for a in adaylar[:15]:
        print(f"  [{a['puan']}] {a['utt_id']} {sorted(a['turler'])}: {a['metin'][:120]}")


def iyi_aday(a: dict, min_puan: int) -> bool:
    """Ses indirmeye değer mi: yeterli puan ve (küfür ya da müşteri/çağrı bağlamı). Bağlamsız «şikayet» çoğu zaman
    hukuk/tıp anlatımıdır («şikayette bulunarak dava açmak», «dışkılama şikayetleri»)."""
    return a["puan"] >= min_puan and ("KUFUR" in a["turler"] or bool(BAGLAM.search(_kucuk(a["baglam_metni"]))))


def _paket_sec(adaylar: list[dict], en_iyi: int, en_cok_paket: int, min_puan: int = 3) -> list[dict]:
    """İyi adayları en çok içeren birkaç ses paketini (her biri ~1 GB) seçer; video başına en çok 2 kesit."""
    iyi = [a for a in adaylar if iyi_aday(a, min_puan)]
    sayi: dict[tuple, int] = defaultdict(int)
    for a in iyi:
        sayi[(a["alt_kume"], a["paket"])] += 1
    secili = set(sorted(sayi, key=lambda p: -sayi[p])[:en_cok_paket])
    sonuc, video = [], defaultdict(int)
    for a in iyi:
        if (a["alt_kume"], a["paket"]) in secili and video[a["video"]] < 2:
            sonuc.append(a)
            video[a["video"]] += 1
    print(f"{len(iyi)}/{len(adaylar)} aday iyi (puan>={min_puan}, küfür ya da çağrı bağlamı); "
          f"seçilen paketlerde {len(sonuc)}")
    return sonuc[:en_iyi]


def indir(alt_kume: str, en_iyi: int, en_cok_paket: int, min_puan: int = 3) -> None:
    import numpy as np
    import requests
    import soundfile as sf

    _, _, url_ = _hf()
    adaylar = [json.loads(l) for l in (CIKTI / f"adaylar_{alt_kume}.jsonl").open(encoding="utf-8")]
    secilen = _paket_sec(adaylar, en_iyi, en_cok_paket, min_puan)
    gerekli = defaultdict(set)
    for a in secilen:
        gerekli[a["paket"]] |= set(a["komsular"])
    print(f"{len(secilen)} aday, {len(gerekli)} ses paketi: {sorted(gerekli)}")
    ses: dict[str, tuple] = {}
    basliklar = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"} if os.getenv("HF_TOKEN") else {}
    for paket, idler in sorted(gerekli.items()):
        url = url_(REPO, f"data/{alt_kume}/audio/{paket}.tar.gz", repo_type="dataset")
        print(f"  {paket}.tar.gz akıştan okunuyor (yalnız {len(idler)} kesit alınır; tüm paket indirilmez ama "
              f"sona kadar okunabilir)...")
        with requests.get(url, headers=basliklar, stream=True, timeout=60) as r:
            if r.status_code in (401, 403):
                sys.exit("Erişim reddedildi: Hugging Face'te veri setinin sayfasında koşulları kabul edip "
                         "$env:HF_TOKEN ayarlayın.")
            r.raise_for_status()
            with tarfile.open(fileobj=r.raw, mode="r|gz") as tar:
                for uye in tar:
                    utt = Path(uye.name).stem
                    if uye.isfile() and utt in idler:
                        dizi, oran = sf.read(io.BytesIO(tar.extractfile(uye).read()), dtype="float32")
                        ses[utt] = (dizi if dizi.ndim == 1 else dizi.mean(axis=1), oran)
                        if idler <= ses.keys():
                            break
    CIKTI.mkdir(parents=True, exist_ok=True)
    sonuc = []
    for a in secilen:
        parcalar = [ses[u] for u in a["komsular"] if u in ses]
        if not parcalar:
            continue
        oran = parcalar[0][1]
        dizi = np.concatenate([p[0] for p in parcalar if p[1] == oran])
        dosya = CIKTI / f"{a['utt_id']}.wav"
        sf.write(dosya, dizi, oran)
        sonuc.append({**a, "dosya": dosya.name, "sure": round(len(dizi) / oran, 1),
                      "kaynak": f"https://www.youtube.com/watch?v={a['video']} (YODAS, CC BY 3.0)"})
        print(f"  {dosya.name}  {len(dizi) / oran:5.1f} sn  {sorted(a['turler'])}: {a['baglam_metni'][:100]}")
    yol = CIKTI / "bulunan.jsonl"  # birikir: önceki indirmelerin test videoları eğitimden dışlanmaya devam etsin
    eski = {}
    if yol.exists():
        eski = {json.loads(l)["dosya"]: l for l in yol.open(encoding="utf-8") if l.strip()}
    for x in sonuc:
        eski[x["dosya"]] = json.dumps(x, ensure_ascii=False) + "\n"
    yol.write_text("".join(eski.values()), encoding="utf-8")
    print(f"\n{len(sonuc)} ses → {CIKTI}  (arayüzde Ses Analizi'ne sürükle)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("adim", choices=["ara", "indir"])
    ap.add_argument("--alt-kume", default="tr000", help="tr000 (elle altyazı) | tr100 (otomatik altyazı, çok daha büyük)")
    ap.add_argument("--en-cok-dosya", type=int, help="ara: taranacak altyazı dosyası sınırı (deneme için)")
    ap.add_argument("--en-iyi", type=int, default=30)
    ap.add_argument("--min-puan", type=int, default=3)
    ap.add_argument("--en-cok-paket", type=int, default=2, help="indir: okunacak ses paketi (her biri ~1 GB)")
    a = ap.parse_args()
    if a.adim == "ara":
        ara(a.alt_kume, a.en_cok_dosya)
    else:
        indir(a.alt_kume, a.en_iyi, a.en_cok_paket, a.min_puan)


if __name__ == "__main__":
    sys.exit(main())
