"""Çalışmak için gereken bütün modelleri indirir → modeller/

    python src/modelleri_indir.py                  # hepsi (eksik olanlar)
    python src/modelleri_indir.py --yalniz diarizasyon flag-model-kendi-v8b
    python src/modelleri_indir.py --yalniz whisper-tel-ct2   # önceki sürüm

1) Kendi modellerimiz: bu reponun GitHub Release'inden (docs/modeller_listesi.json'daki sürüm etiketleri: modeller-v5, modeller-v4, modeller-v3, modeller-v2);
   indirilen zip'in sha256'sı listeyle doğrulanır. Repo gizliyse `gh` (GitHub CLI) girişiyle indirilir.
   flag-model-kendi-v8b … v8g (altılı flag topluluğu, modeller-v5; önceki v7 + v4f --yalniz ile), whisper-tel2-ct2 (gerçek konuşma + telefon sesine ince ayarlı Whisper, modeller-v3),
   rol-modeli ve konusmaci-metin (mono kayıtta konuşmacı rolü). "varsayilan": false olan eski sürümler yalnız --yalniz ile iner.
2) Hazır modeller, kendi kaynağından: konuşmacı ayırma (sherpa-onnx sürümleri) → modeller/diarizasyon/ (~33 MB).
   Lisans: pyannote segmentation-3.0 MIT, WeSpeaker Apache-2.0.

Sonra backend/.env (yerel çalıştırma; Docker'da compose bu yolları kendisi verir):
    FLAG_MODEL_DIR=flag-model-kendi-v8b+flag-model-kendi-v8c+flag-model-kendi-v8d+flag-model-kendi-v8e+flag-model-kendi-v8f+flag-model-kendi-v8g
    DIARIZASYON_SEGMENT=<kök>/modeller/diarizasyon/sherpa-onnx-pyannote-segmentation-3-0/model.onnx
    DIARIZASYON_GOMME=<kök>/modeller/diarizasyon/wespeaker_en_voxceleb_resnet34.onnx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
MODELLER = KOK / "modeller"
REPO = "Tugbacevikk/ses-flag-tespiti"
LISTE = KOK / "docs" / "modeller_listesi.json"
SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
DIARIZASYON = [
    (f"{SHERPA}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2", True),
    (f"{SHERPA}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx", False),  # 'recongition' sic
]


def ozet(yol: Path) -> str:
    h = hashlib.sha256()
    with yol.open("rb") as f:
        while parca := f.read(1 << 20):
            h.update(parca)
    return h.hexdigest()


def _ssl_baglami():
    """certifi varsa onun kök sertifikaları: Windows'ta sistem deposu bazen ara sertifikayı bulamıyor
    (CERTIFICATE_VERIFY_FAILED). Doğrulama hiçbir durumda kapatılmaz."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def guvenli_ac(t: tarfile.TarFile, hedef: Path) -> None:
    """Arşivi hedefin dışına yazmadan açar. Python 3.11.4+/3.12: filter="data"; daha eskide aynı denetim elle."""
    try:
        t.extractall(hedef, filter="data")
        return
    except TypeError:  # Python < 3.11.4: filter parametresi yok
        pass
    kok = hedef.resolve()
    for uye in t.getmembers():
        yol = (hedef / uye.name).resolve()
        if not (uye.isfile() or uye.isdir()) or (yol != kok and kok not in yol.parents):
            raise ValueError(f"güvensiz arşiv üyesi: {uye.name}")
    t.extractall(hedef)


def indir(url: str, hedef: Path) -> None:
    gecici = hedef.with_suffix(hedef.suffix + ".iniyor")
    with urllib.request.urlopen(url, context=_ssl_baglami()) as r, gecici.open("wb") as f:
        toplam, alinan = int(r.headers.get("Content-Length") or 0), 0
        while parca := r.read(1 << 20):
            f.write(parca)
            alinan += len(parca)
            if toplam:
                print(f"\r  {alinan / 1024 ** 2:7.1f} / {toplam / 1024 ** 2:.1f} MB", end="", flush=True)
    print()
    gecici.replace(hedef)


def diarizasyon_indir() -> None:
    hedef = MODELLER / "diarizasyon"
    hedef.mkdir(parents=True, exist_ok=True)
    for url, arsiv in DIARIZASYON:
        ad = url.rsplit("/", 1)[1]
        yol = hedef / ad
        if (hedef / ad.removesuffix(".tar.bz2")).exists() if arsiv else yol.exists():
            print(f"var: diarizasyon/{ad.removesuffix('.tar.bz2')}")
            continue
        print("indiriliyor:", url)
        indir(url, yol)
        if arsiv:
            with tarfile.open(yol, "r:bz2") as t:
                guvenli_ac(t, hedef)
            yol.unlink()


def release_indir(etiket: str, dosya: str, hedef: Path) -> None:
    url = f"https://github.com/{REPO}/releases/download/{etiket}/{dosya}"
    try:
        indir(url, hedef)
    except urllib.error.HTTPError as e:
        if e.code not in (401, 403, 404) or not shutil.which("gh"):
            raise SystemExit(f"{dosya} indirilemedi ({e.code}). Repo gizliyse GitHub CLI kur ve 'gh auth login' yap.")
        print("  doğrudan indirilemedi (gizli repo?); gh ile deneniyor")
        subprocess.run(["gh", "release", "download", etiket, "-R", REPO, "-p", dosya, "-D", str(hedef.parent),
                        "--clobber"], check=True)


def kendi_modellerimiz(yalniz: set[str] | None) -> None:
    if not LISTE.exists():
        sys.exit(f"{LISTE} yok: önce modelleri_paketle.py çalıştırılıp Release yüklenmeli")
    liste = json.loads(LISTE.read_text(encoding="utf-8"))
    MODELLER.mkdir(parents=True, exist_ok=True)
    for m in liste["modeller"]:
        if yalniz and m["ad"] not in yalniz:
            continue
        if not yalniz and not m.get("varsayilan", True):
            continue
        if (MODELLER / m["ad"]).is_dir():
            print(f"var: {m['ad']}")
            continue
        zip_yol = MODELLER / m["dosya"]
        print(f"indiriliyor: {m['dosya']} ({m['boyut'] / 1024 ** 2:.0f} MB)")
        etiket = m.get("etiket", liste["etiket"])
        release_indir(etiket, m["dosya"], zip_yol)
        if ozet(zip_yol) != m["sha256"]:
            zip_yol.unlink()
            sys.exit(f"{m['dosya']}: sha256 tutmadı (bozuk ya da farklı sürüm indirildi)")
        with zipfile.ZipFile(zip_yol) as z:
            z.extractall(MODELLER)
        zip_yol.unlink()
        print(f"  açıldı: modeller/{m['ad']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yalniz", nargs="*", help="yalnız bu modeller (ör. diarizasyon whisper-tel-ct2)")
    a = ap.parse_args()
    yalniz = set(a.yalniz) if a.yalniz else None
    if not yalniz or (yalniz - {"diarizasyon"}):
        kendi_modellerimiz(yalniz - {"diarizasyon"} if yalniz else None)
    if not yalniz or "diarizasyon" in yalniz:
        diarizasyon_indir()
    print("\ntamam. Yerel çalıştırma için backend/.env:\n"
          "FLAG_MODEL_DIR=flag-model-kendi-v8b+flag-model-kendi-v8c+flag-model-kendi-v8d+flag-model-kendi-v8e+flag-model-kendi-v8f+flag-model-kendi-v8g\n"
          f"DIARIZASYON_SEGMENT={MODELLER / 'diarizasyon/sherpa-onnx-pyannote-segmentation-3-0/model.onnx'}\n"
          f"DIARIZASYON_GOMME={MODELLER / 'diarizasyon/wespeaker_en_voxceleb_resnet34.onnx'}")


if __name__ == "__main__":
    main()
