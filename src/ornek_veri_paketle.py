"""Yapay (sentetik) örnek veriyi GitHub Release'e yüklenecek zip dosyalarına paketler: incelemek ve denemek için.

    python src/ornek_veri_paketle.py            # → dist/ornek-veri/sentetik-cagrilar.zip + diyaloglar.zip

Sonra:  gh release create ornek-veri-v1 (Get-ChildItem dist\\ornek-veri\\*.zip).FullName --title "Örnek veri v1" ...

YALNIZ bu projenin ürettiği yapay veri alınır, gerçek kayıt ASLA:
  sentetik-cagrilar.zip  ses_uret.py çıktısı: <id>.wav + <id>.json (doğru cevap). Bir .wav ancak yanında ses_uret'in
                         yazdığı biçimde .json varsa ("hat", "kanallar", "siralar") alınır; YouTube, gerçek STT seti,
                         gelen/ ve toplu sonuç klasörleri hiç taranmaz.
  diyaloglar.zip         data/raw/*.jsonl içinden yalnız dil modeliyle üretilmiş diyalog dosyaları (her satırda
                         "diyalog_modeli" alanı olmalı); kişisel veri işaretli diyaloglar çıkarılır.
Sesler Seslen TTS (CC BY-SA 4.0) ile üretildi: zip'e atıf ve lisans notu (BENIOKU.txt) eklenir.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GITHUB_SINIR = 2 * 1024 ** 3
YASAK = ("youtube", "gercek", "gelen", "toplu_sonuc", "flag_sonuclari", "sirket", "kayit")  # klasör adında geçerse atla

BENIOKU_SES = """Sentetik çağrı kayıtları (ses-flag-tespiti)

Bu sesler GERÇEK DEĞİLDİR. Dil modeliyle yazılmış yapay müşteri hizmetleri diyaloglarının yapay zekâ sesiyle
(Seslen TTS) okunmasıyla üretildi; telefon hattı (G.711) ve gürültü yazılımla eklendi. Gerçek kişi ya da şirket
verisi içermez.

<id>.wav   stereo: sol kanal müşteri, sağ kanal temsilci (mono üretilenlerde tek kanal)
<id>.json  doğru cevap: her sıranın konuşmacısı, metni, flag'leri, sesteki başlangıç/bitiş saniyesi

Lisans: CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).
Ses: Seslen TTS sesleri, https://huggingface.co/seslen-tr (CC BY-SA 4.0) — yapay zekâ sesidir.
Kaynak: https://github.com/Tugbacevikk/ses-flag-tespiti (src/uret.py, src/ses_uret.py)
"""

BENIOKU_METIN = """Yapay diyaloglar (ses-flag-tespiti)

Dil modelleriyle (Gemini, Groq üzerindeki açık modeller) üretilmiş yapay müşteri hizmetleri diyalogları ve
etiketleri (ŞİKAYET, İPTAL, KÜFÜR, İADE). Gerçek kişi ya da şirket verisi içermez; kişisel veri işaretli
diyaloglar çıkarıldı. Etiketler dil modelinindir (elle denetlenmiş test setleri repoda: degerlendirme/).
Her dosyanın hangi modelle üretildiği satırlardaki "diyalog_modeli" / "etiket_modeli" alanlarında yazar.

Lisans: CC BY-SA 4.0. Kaynak: https://github.com/Tugbacevikk/ses-flag-tespiti
"""


def yasak_mi(yol: Path, kok: Path) -> bool:
    return any(y in p.lower() for p in yol.relative_to(kok).parts[:-1] for y in YASAK)


def sentetik_mi(wav: Path) -> bool:
    js = wav.with_suffix(".json")
    if not js.is_file():
        return False
    try:
        d = json.loads(js.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    return isinstance(d, dict) and {"hat", "kanallar", "siralar"} <= d.keys()


def sesleri_bul(veri: Path) -> list[Path]:
    return sorted(w for w in veri.rglob("*.wav") if not yasak_mi(w, veri) and sentetik_mi(w))


def diyalog_dosyasi_mi(yol: Path) -> bool:
    satir = 0
    try:
        with yol.open(encoding="utf-8") as f:
            for s in f:
                if not s.strip():
                    continue
                d = json.loads(s)
                if not (isinstance(d, dict) and d.get("diyalog_modeli") and "siralar" in d):
                    return False
                satir += 1
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    return satir > 0


def temiz_satirlar(yol: Path) -> tuple[list[str], int]:
    tut, atilan = [], 0
    for s in yol.read_text(encoding="utf-8").splitlines():
        if not s.strip():
            continue
        if json.loads(s).get("kisisel_veri"):
            atilan += 1
            continue
        tut.append(s)
    return tut, atilan


def paketle_ses(veri: Path, cikti: Path) -> tuple[Path, int] | None:
    sesler = sesleri_bul(veri)
    if not sesler:
        return None
    zip_yol = cikti / "sentetik-cagrilar.zip"
    with zipfile.ZipFile(zip_yol, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("BENIOKU.txt", BENIOKU_SES)
        for w in sesler:
            ic = w.relative_to(veri)
            z.write(w, ic.as_posix())
            z.write(w.with_suffix(".json"), ic.with_suffix(".json").as_posix())
    return zip_yol, len(sesler)


def paketle_metin(veri: Path, cikti: Path) -> tuple[Path, int, int] | None:
    dosyalar = sorted(p for p in (veri / "raw").glob("*.jsonl") if diyalog_dosyasi_mi(p))
    if not dosyalar:
        return None
    zip_yol = cikti / "diyaloglar.zip"
    toplam = atilan = 0
    with zipfile.ZipFile(zip_yol, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("BENIOKU.txt", BENIOKU_METIN)
        for p in dosyalar:
            tut, at = temiz_satirlar(p)
            z.writestr(p.name, "\n".join(tut) + "\n")
            toplam, atilan = toplam + len(tut), atilan + at
    return zip_yol, toplam, atilan


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--veri", default=str(KOK / "data"))
    ap.add_argument("--cikti", default=str(KOK / "dist" / "ornek-veri"))
    a = ap.parse_args()
    veri, cikti = Path(a.veri), Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)

    s = paketle_ses(veri, cikti)
    if s:
        print(f"{s[0]}  {s[1]} sentetik çağrı  {s[0].stat().st_size / 1024 ** 2:.0f} MB")
    else:
        print("sentetik ses bulunamadı (ses_uret.py çıktısı: <id>.wav + <id>.json)")
    m = paketle_metin(veri, cikti)
    if m:
        print(f"{m[0]}  {m[1]} diyalog (kişisel veri işaretli {m[2]} diyalog çıkarıldı)  "
              f"{m[0].stat().st_size / 1024 ** 2:.0f} MB")
    for z in cikti.glob("*.zip"):
        if z.stat().st_size > GITHUB_SINIR:
            sys.exit(f"{z.name} 2 GiB'den büyük: GitHub Release'e sığmaz")
    print("\nZip içindeki klasör listesini yüklemeden önce kontrol et:  "
          "python -c \"import zipfile,sys; [print(n) for n in sorted({x.rsplit('/',1)[0] for x in "
          "zipfile.ZipFile(sys.argv[1]).namelist()})]\" dist/ornek-veri/sentetik-cagrilar.zip")


if __name__ == "__main__":
    main()
