"""YouTube'dan Türkçe çağrı merkezi / müşteri hizmetleri kayıtlarını arar ve ses olarak indirir (demo ve ölçüm için).
Şirket gerçek çağrı vermediği için: sistemin gerçek insan sesinde, telefon kalitesinde nasıl çalıştığını görmek.

    pip install yt-dlp          (bir kez; ffmpeg de kurulu olmalı: winget install ffmpeg)
    python src/youtube_indir.py                         # varsayılan aramalar, her birinden en çok 8 video
    python src/youtube_indir.py --ara "kargo müşteri hizmetleri kaydı" --adet 15
    python src/youtube_indir.py --url https://www.youtube.com/watch?v=...   # belirli videolar
    sonra: python src/klasor_analiz.py data/youtube --adet 20

Çıktı: data/youtube/<video_kimliği>.wav (16 kHz mono) + data/youtube/liste.jsonl (başlık, kanal, adres, süre).
Daha önce indirilen video tekrar indirilmez.

UYARI: Bu kayıtlarda gerçek kişilerin sesi var. Yalnız bu bilgisayarda test/demo için kullan; git'e ekleme
(data/youtube/ .gitignore'da), eğitim verisine ve paylaşılan rapora ses/kişisel bilgi koyma.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

KOK = Path(__file__).parent.parent
CIKTI = KOK / "data" / "youtube"

ARAMALAR = [
    "müşteri hizmetleri ses kaydı",
    "müşteri hizmetleri tartışma ses kaydı",
    "çağrı merkezi sinirli müşteri ses kaydı",
    "müşteri temsilcisi ile kavga telefon kaydı",
    "operatör müşteri hizmetleri şikayet arama",
    "abonelik iptal müşteri hizmetleri konuşma",
    "kargo müşteri hizmetleri arama kaydı",
    "banka müşteri hizmetleri telefon kaydı",
    "internet arızası müşteri hizmetleri arama",
    "müşteri hizmetlerini aradım kayıt",
]


# başlığa göre ele: nasıl yapılır / numara / eğitim videoları, TV skeçleri, yapay ses
DISLA = re.compile(
    r"nasıl|bağlanma|hızlı bağlan|numara|iletişim (bilgi|kanal)|eğitim|kampanya|connect|how to|tuzağa|"
    r"güldür güldür|olacak o kadar|çok güzel hareketler|recep ivedik|tahsin hasoğlu|bölüm|montaj|yapay zeka|"
    r"arıza kaydı (bırak|oluştur)|kullanılmaması gereken", re.IGNORECASE)
SAKA = re.compile(r"şaka|şakası|prank|there is no such phone call", re.IGNORECASE)


def _kucuk(m: str) -> str:
    return m.replace("I", "ı").replace("İ", "i").lower()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ara", nargs="*", help="arama ifadeleri (verilmezse varsayılan liste)")
    ap.add_argument("--url", nargs="*", default=[], help="doğrudan video adresleri")
    ap.add_argument("--adet", type=int, default=8, help="her aramadan en çok kaç video")
    ap.add_argument("--en-kisa", type=float, default=0.5, help="dakika; daha kısa videolar alınmaz")
    ap.add_argument("--en-uzun", type=float, default=20, help="dakika; daha uzun videolar alınmaz (vlog/film elenir)")
    ap.add_argument("--cikti", default=str(CIKTI))
    ap.add_argument("--saka-dahil", action="store_true", help="telefon şakalarını da al (müşteri hizmetleri değil)")
    a = ap.parse_args()

    try:
        import yt_dlp
    except ImportError:
        sys.exit("yt-dlp kurulu değil:  pip install yt-dlp")
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg bulunamadı. Windows: winget install ffmpeg  (sonra PowerShell'i kapatıp yeniden aç)")

    cikti = Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    liste = cikti / "liste.jsonl"
    indirilen = {json.loads(l)["id"] for l in liste.open(encoding="utf-8")} if liste.exists() else set()

    # 1) aday videolar (yalnız bilgi; indirme yok)
    adaylar: dict[str, dict] = {}
    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "extract_flat": "in_playlist",
                           "ignoreerrors": True}) as ydl:
        # --url tek başına verildiyse arama yapılmaz; --ara verilmediyse varsayılan aramalar
        aramalar = a.ara if a.ara else ([] if a.url else ARAMALAR)
        for ifade in aramalar:
            sonuc = ydl.extract_info(f"ytsearch{a.adet * 3}:{ifade}", download=False) or {}
            n = 0
            for v in sonuc.get("entries") or []:
                if not v or not v.get("id"):
                    continue
                sure = (v.get("duration") or 0) / 60
                if v["id"] in indirilen or v["id"] in adaylar or not a.en_kisa <= sure <= a.en_uzun:
                    continue
                baslik = _kucuk(v.get("title") or "")
                if DISLA.search(baslik) or (SAKA.search(baslik) and not a.saka_dahil):
                    continue
                adaylar[v["id"]] = {"id": v["id"], "baslik": v.get("title"), "kanal": v.get("channel") or v.get("uploader"),
                                    "adres": f"https://www.youtube.com/watch?v={v['id']}", "sure_dk": round(sure, 1),
                                    "arama": ifade}
                n += 1
                if n >= a.adet:
                    break
            print(f"'{ifade}': {n} yeni aday")
    for u in a.url:
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True}) as ydl:
            v = ydl.extract_info(u, download=False)
        if v and v["id"] not in indirilen:
            adaylar[v["id"]] = {"id": v["id"], "baslik": v.get("title"), "kanal": v.get("channel"),
                                "adres": v.get("webpage_url", u), "sure_dk": round((v.get("duration") or 0) / 60, 1),
                                "arama": "url"}
    if not adaylar:
        print("indirilecek yeni video yok")
        return

    # 2) indir → 16 kHz mono wav (sistemin beklediği; telefon sesi zaten dar bantlı)
    ayar = {"quiet": True, "no_warnings": True, "ignoreerrors": True, "format": "bestaudio/best",
            "outtmpl": str(cikti / "%(id)s.%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}],
            "postprocessor_args": {"extractaudio": ["-ar", "16000", "-ac", "1"]}}
    tamam = 0
    with yt_dlp.YoutubeDL(ayar) as ydl, liste.open("a", encoding="utf-8") as f:
        for i, (vid, bilgi) in enumerate(adaylar.items(), 1):
            print(f"[{i}/{len(adaylar)}] {bilgi['sure_dk']} dk · {bilgi['baslik']}", flush=True)
            ydl.download([bilgi["adres"]])
            if (cikti / f"{vid}.wav").exists():
                f.write(json.dumps({**bilgi, "dosya": f"{vid}.wav"}, ensure_ascii=False) + "\n")
                tamam += 1
    print(f"\n{tamam}/{len(adaylar)} video indirildi → {cikti}\n"
          f"Sonra: python src/klasor_analiz.py {cikti.relative_to(KOK) if cikti.is_relative_to(KOK) else cikti} --adet {tamam}\n"
          "Başlıklara bak: çağrı kaydı olmayanları (tepki videosu, haber) silebilirsin.")


if __name__ == "__main__":
    main()
