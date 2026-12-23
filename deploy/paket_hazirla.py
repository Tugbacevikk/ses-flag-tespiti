"""İnternetsiz kurulum paketi: internete çıkamayan bir sunucuya (kamu, banka) sistemi taşımak için tek klasör.

İnternete bağlı ve Docker'ı olan bir makinede (repo kökünden):

    python deploy/paket_hazirla.py                    # hazır imajlar GitHub'dan çekilir (sürüm: SURUM dosyası)
    python deploy/paket_hazirla.py --derle            # imajlar bu makinede kaynaktan derlenir
    python deploy/paket_hazirla.py --anlam            # anlamdan bul dahil (imaj ~1 GB büyür + GLiNER modeli)
    python deploy/paket_hazirla.py --izleme           # Prometheus + Grafana imajları da

Çıktı: dist/kurulum/ses-flag-<sürüm>/
    imajlar.tar            bütün Docker imajları (docker load)
    modeller/              çalışmak için gereken modeller (flag topluluğu, Whisper, konuşmacı ayırma, rol, …)
    docker-compose.yml, docker/ (izleme ayarları), .env.ornek
    kur.sh / kur.ps1       Linux / Windows kurulum betiği
    KURULUM.txt, SHA256SUMS
Bu klasörü (USB, iç ağ) hedef sunucuya kopyalayıp kur.sh / kur.ps1 çalıştırın. Ayrıntı: docs/yonetici_kilavuzu.md.
Modellerin lisansları: NOTICE.md (pakete kopyalanır).
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
KAYIT = "ghcr.io/tugbacevikk"
TABAN_IMAJLAR = ["postgres:16-alpine", "redis:7-alpine"]
IZLEME_IMAJLAR = ["prom/prometheus:v2.54.1", "grafana/grafana:11.2.0"]
# çalışmak için gereken modeller (modeller/ altındaki klasör adları); "?" ile bitenler isteğe bağlı
MODELLER = ["flag-model-kendi-v8b", "flag-model-kendi-v8c", "flag-model-kendi-v8d", "flag-model-kendi-v8e", "flag-model-kendi-v8f", "flag-model-kendi-v8g", "whisper-tel2-ct2", "diarizasyon?", "rol-modeli?",
            "konusmaci-metin?"]
ANLAM_MODELI = "gliner-decide-tr"


def calistir(komut: list[str]) -> None:
    print("→", " ".join(komut), flush=True)
    subprocess.run(komut, check=True)


def model_listesi(modeller_kok: Path, anlam: bool) -> tuple[list[Path], list[str]]:
    """(kopyalanacak klasörler, eksik zorunlu modeller)."""
    ad_listesi = MODELLER + ([ANLAM_MODELI] if anlam else [])
    var, eksik = [], []
    for ad in ad_listesi:
        istege_bagli = ad.endswith("?")
        ad = ad.rstrip("?")
        k = modeller_kok / ad
        if k.is_dir():
            var.append(k)
        elif not istege_bagli:
            eksik.append(ad)
    return var, eksik


def ozet(yol: Path) -> str:
    h = hashlib.sha256()
    with yol.open("rb") as f:
        while parca := f.read(1 << 20):
            h.update(parca)
    return h.hexdigest()


def model_atlanacaklar(klasor: str, adlar: list[str]) -> set[str]:
    """Pakete kopyalanmayacaklar. Eğitim kalıntıları (checkpoint-*, *.bin.tmp) hep; tam ağırlıklar (*.safetensors)
    yalnız aynı klasörde çalışan ONNX hâli varsa (flag modelleri). GLiNER gibi ONNX'i olmayan modelin ağırlığı
    kalır (23.12 paket denemesi: gliner-decide-tr ağırlıksız 0,02 GB kopyalanmıştı)."""
    onnx_var = any(a.endswith(".onnx") for a in adlar)
    return {a for a in adlar if a.startswith("checkpoint-") or a.endswith(".bin.tmp")
            or (onnx_var and a.endswith(".safetensors"))}


def env_ornegi(surum: str, anlam: bool) -> str:
    """Paketteki .env.ornek: repo örneği + paket için hazır değerler (modeller paketin içinde)."""
    metin = (KOK / ".env.docker.ornek").read_text(encoding="utf-8")
    # yalnız backend imajının -anlam sürümü var: web imajı SURUM'la, backend SURUM+IMAJ_EK ile (23.12 paket denemesi)
    ek = [f"SURUM={surum}", f"IMAJ_EK={'-anlam' if anlam else ''}", f"IMAJ_KAYIT={KAYIT}", "MODELLER_DIR=./modeller"]
    if anlam:
        ek.append(f"ANLAM_MODELI=/modeller/{ANLAM_MODELI}")
    satirlar = [s for s in metin.splitlines() if not s.startswith(("MODELLER_DIR=", "SURUM=", "IMAJ_EK=", "IMAJ_KAYIT="))]
    return "\n".join(satirlar + ["", "# --- kurulum paketi ---"] + ek) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--surum", default=(KOK / "SURUM").read_text(encoding="utf-8").strip())
    ap.add_argument("--derle", action="store_true", help="imajları kaynaktan derle (varsayılan: GitHub'dan çek)")
    ap.add_argument("--anlam", action="store_true", help="anlamdan bul dahil (backend -anlam imajı + GLiNER modeli)")
    ap.add_argument("--izleme", action="store_true", help="Prometheus + Grafana imajlarını da koy")
    ap.add_argument("--modeller", default=str(KOK / "modeller"), help="modellerin bulunduğu klasör")
    ap.add_argument("--cikti", default=str(KOK / "dist" / "kurulum"))
    a = ap.parse_args()

    if shutil.which("docker") is None:
        sys.exit("docker bulunamadı: paket, Docker kurulu ve internete bağlı bir makinede hazırlanır")
    klasorler, eksik = model_listesi(Path(a.modeller), a.anlam)
    if eksik:
        sys.exit(f"eksik model(ler): {', '.join(eksik)} — önce: python src/modelleri_indir.py"
                 + (f"; GLiNER: hf download sevket09/GLiNER2.5-Decide-TR --local-dir modeller/{ANLAM_MODELI}"
                    if ANLAM_MODELI in eksik else ""))
    etiket = a.surum + ("-anlam" if a.anlam else "")
    backend, web = f"{KAYIT}/ses-flag-backend:{etiket}", f"{KAYIT}/ses-flag-web:{a.surum}"
    if a.derle:
        calistir(["docker", "build", "-f", "docker/backend.Dockerfile", "--build-arg", f"ANLAM={int(a.anlam)}",
                  "-t", backend, str(KOK)])
        calistir(["docker", "build", "-f", "docker/web.Dockerfile", "-t", web, str(KOK)])
    else:
        for imaj in (backend, web):
            calistir(["docker", "pull", imaj])
    imajlar = [backend, web] + TABAN_IMAJLAR + (IZLEME_IMAJLAR if a.izleme else [])
    for imaj in TABAN_IMAJLAR + (IZLEME_IMAJLAR if a.izleme else []):
        calistir(["docker", "pull", imaj])

    hedef = Path(a.cikti) / f"ses-flag-{etiket}"
    if hedef.exists():
        shutil.rmtree(hedef)
    hedef.mkdir(parents=True)
    calistir(["docker", "save", "-o", str(hedef / "imajlar.tar")] + imajlar)
    for k in klasorler:
        print(f"→ model: {k.name}", flush=True)
        shutil.copytree(k, hedef / "modeller" / k.name, ignore=model_atlanacaklar)
    shutil.copy2(KOK / "docker-compose.yml", hedef / "docker-compose.yml")
    shutil.copytree(KOK / "docker" / "izleme", hedef / "docker" / "izleme")
    for ad in ("NOTICE.md", "LICENSE", "SURUM"):
        if (KOK / ad).exists():
            shutil.copy2(KOK / ad, hedef / ad)
    (hedef / ".env.ornek").write_text(env_ornegi(a.surum, a.anlam), encoding="utf-8")
    for betik in ("kur.sh", "kur.ps1"):
        shutil.copy2(Path(__file__).parent / betik, hedef / betik)
    (hedef / "KURULUM.txt").write_text((Path(__file__).parent / "KURULUM.txt").read_text(encoding="utf-8")
                                       .replace("{SURUM}", etiket), encoding="utf-8")
    satirlar = [f"{ozet(p)}  {p.relative_to(hedef).as_posix()}" for p in sorted(hedef.rglob("*"))
                if p.is_file() and p.name != "SHA256SUMS"]
    (hedef / "SHA256SUMS").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    boyut = sum(p.stat().st_size for p in hedef.rglob("*") if p.is_file()) / 1e9
    print(f"\npaket hazır: {hedef} ({boyut:.1f} GB, {len(imajlar)} imaj, {len(klasorler)} model)")


if __name__ == "__main__":
    main()
