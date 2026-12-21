"""Kendi modellerimizi GitHub Release'e yüklenecek zip dosyalarına paketler (yalnız çalışmak için gereken dosyalar).

    python src/modelleri_paketle.py                 # → dist/modeller/*.zip + docs/modeller_listesi.json
    python src/modelleri_paketle.py --dil-modeli    # temel Türkçe dil modelini de ekle (yeniden eğitim için)

Sonra GitHub'da: Releases → "Draft a new release" → etiket: modeller-v1 → dist/modeller/ içindeki zip'leri sürükle →
Publish. (GitHub Release'te dosya başına sınır 2 GiB; repo boyutuna sayılmaz.)
docs/modeller_listesi.json'u commit'le: modelleri_indir.py indirdiği dosyanın özetini (sha256) onunla doğrular.

Paketlenmeyenler: PyTorch ağırlıkları (çalışmada ONNX kullanılır; --egitilebilir flag modellerine ekler), ara kayıtlar (checkpoint-*), eğitim verisi.
Hazır (başkasının) modeller paketlenmez: modelleri_indir.py onları kendi kaynağından indirir.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GITHUB_SINIR = 2 * 1024 ** 3  # Release dosyası başına

# BERT türü modellerimiz (flag, rol, metinden konuşmacı): tokenizer + config + int8 ONNX + ayar dosyaları
BERT_DOSYALARI = ("config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt",
                  "tokenizer.model",
                  "model-int8.onnx", "esikler.json", "toplu_esikler.json", "baglam.json", "bolum.json",
                  "egitim_komutu.json", "metrikler.json")
MODELLER = {  # topluluk: v8b+v8c+v8d+v8e+v8f+v8g (K-043, modeller-v5); önceki v7+v4f geri dönüş için listede kalır
    "flag-model-kendi-v8b": BERT_DOSYALARI,  # toplu_esikler.json (topluluk eşikleri) bunda: ilk model okunur
    "flag-model-kendi-v8c": BERT_DOSYALARI,
    "flag-model-kendi-v8d": BERT_DOSYALARI,  # K-040: dörtlü topluluk v8b+v8c+v8d+v8e (eşikler v8b'de)
    "flag-model-kendi-v8e": BERT_DOSYALARI,
    "flag-model-kendi-v8f": BERT_DOSYALARI,  # K-043: altılı topluluk (+v8f+v8g: şablon v10, ses tanıma hatası taklidi)
    "flag-model-kendi-v8g": BERT_DOSYALARI,
    "flag-model-kendi-v7": BERT_DOSYALARI,
    "flag-model-kendi-v4f": BERT_DOSYALARI,
    "rol-modeli": BERT_DOSYALARI,
    "konusmaci-metin": BERT_DOSYALARI,
    "whisper-tel-ct2": None,  # None: klasördeki her dosya (CTranslate2: model.bin, config, tokenizer, preprocessor)
    # K-041: firma içi Whisper ince ayarının başlangıcı (transformers, eğitilebilir; çalışmada kullanılmaz,
    # modelleri_indir.py --yalniz whisper-tel2 ile iner)
    "whisper-tel2": ("config.json", "generation_config.json", "model.safetensors", "processor_config.json",
                     "preprocessor_config.json", "tokenizer_config.json", "tokenizer.json", "special_tokens_map.json",
                     "added_tokens.json", "vocab.json", "merges.txt", "normalizer.json"),
}
# --dil-modeli ile: sıfırdan eğittiğimiz Türkçe dil modeli (PyTorch ağırlığı gerekir: üstüne yeni model eğitmek için)
DIL_MODELI = ("kendi-dil-modeli-v2-alan", ("config.json", "tokenizer.json", "tokenizer_config.json",
                                           "special_tokens_map.json", "vocab.txt", "model.safetensors"))


def ozet(yol: Path) -> str:
    h = hashlib.sha256()
    with yol.open("rb") as f:
        while parca := f.read(1 << 20):
            h.update(parca)
    return h.hexdigest()


def dosyalari_sec(klasor: Path, izinli: tuple[str, ...] | None) -> list[Path]:
    if izinli is None:
        return sorted(p for p in klasor.rglob("*") if p.is_file() and not p.name.startswith("."))
    return [klasor / ad for ad in izinli if (klasor / ad).is_file()]


def paketle(klasor: Path, izinli: tuple[str, ...] | None, cikti: Path) -> dict:
    dosyalar = dosyalari_sec(klasor, izinli)
    if not dosyalar:
        raise FileNotFoundError(f"{klasor}: paketlenecek dosya yok")
    zip_yol = cikti / f"{klasor.name}.zip"
    # ONNX ve model.bin zaten sıkışmaz; STORED hızlı ve aynı boyutta
    with zipfile.ZipFile(zip_yol, "w", compression=zipfile.ZIP_STORED) as z:
        for p in dosyalar:
            z.write(p, f"{klasor.name}/{p.relative_to(klasor).as_posix()}")
    return {"ad": klasor.name, "dosya": zip_yol.name, "boyut": zip_yol.stat().st_size, "sha256": ozet(zip_yol),
            "icerik": [p.relative_to(klasor).as_posix() for p in dosyalar]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modeller", type=Path, default=KOK / "modeller")
    ap.add_argument("--cikti", type=Path, default=KOK / "dist" / "modeller")
    ap.add_argument("--liste", type=Path, default=KOK / "docs" / "modeller_listesi.json")
    ap.add_argument("--etiket", default="modeller-v2", help="GitHub Release etiketi")
    ap.add_argument("--dil-modeli", action="store_true", help="temel Türkçe dil modelini de paketle")
    ap.add_argument("--egitilebilir", action="store_true",
                    help="flag modellerine PyTorch ağırlığını (model.safetensors) da koy: firma içi güncelleme "
                         "(src/firma_guncelle.py) için gerekir; zip'ler ~4 kat büyür")
    ap.add_argument("--yalniz", nargs="+", metavar="MODEL",
                    help="yalnız bu modelleri paketle ve listede yalnız onları güncelle (diğer kayıtlar ve sürüm "
                         "etiketleri korunur; yeni kayıtlar --etiket ile işaretlenir). Ör. --yalniz flag-model-kendi-v7 "
                         "--etiket modeller-v4")
    a = ap.parse_args()

    secim = dict(MODELLER)
    if a.yalniz:
        bilinmeyen = [x for x in a.yalniz if x not in secim and x != DIL_MODELI[0]]
        if bilinmeyen:
            sys.exit(f"bilinmeyen model: {bilinmeyen} (MODELLER içinde olmalı)")
        secim = {x: (DIL_MODELI[1] if x == DIL_MODELI[0] else secim[x]) for x in a.yalniz}
    if a.egitilebilir:
        secim = {ad: (izinli + ("model.safetensors",) if ad.startswith("flag-model") else izinli)
                 for ad, izinli in secim.items()}
    if a.dil_modeli:
        secim[DIL_MODELI[0]] = DIL_MODELI[1]
    a.cikti.mkdir(parents=True, exist_ok=True)
    kayitlar, eksik = [], []
    for ad, izinli in secim.items():
        klasor = a.modeller / ad
        if not klasor.is_dir():
            eksik.append(ad)
            continue
        k = paketle(klasor, izinli, a.cikti)
        kayitlar.append(k)
        uyari = "  ← 2 GiB'tan büyük, GitHub Release kabul etmez!" if k["boyut"] > GITHUB_SINIR else ""
        print(f"{k['dosya']:<36} {k['boyut'] / 1024 ** 2:8.1f} MB  {len(k['icerik'])} dosya{uyari}")
    a.liste.parent.mkdir(parents=True, exist_ok=True)
    if a.yalniz and a.liste.exists():  # var olan listeye ekle / güncelle
        eski = json.loads(a.liste.read_text(encoding="utf-8"))
        yeni = {k["ad"]: {**k, "etiket": a.etiket} for k in kayitlar}
        modeller = [yeni.pop(m["ad"], m) for m in eski["modeller"]] + list(yeni.values())
        liste = {"etiket": eski["etiket"], "modeller": modeller}
    else:
        liste = {"etiket": a.etiket, "modeller": kayitlar}
    a.liste.write_text(json.dumps(liste, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nliste: {a.liste}  (commit'le)\nzip'ler: {a.cikti}  (GitHub Release '{a.etiket}' olarak yükle)")
    if eksik:
        print("bulunamadı (atlandı):", ", ".join(eksik))
    if any(k["boyut"] > GITHUB_SINIR for k in kayitlar):
        sys.exit(1)


if __name__ == "__main__":
    main()
