"""deploy/paket_hazirla.py saf yardımcıları (Docker gerekmez)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "deploy"))
import paket_hazirla as ph  # noqa: E402


def test_model_listesi(tmp_path):
    for ad in ("flag-model-kendi-v8b", "flag-model-kendi-v8c", "flag-model-kendi-v8d", "flag-model-kendi-v8e", "flag-model-kendi-v8f", "flag-model-kendi-v8g", "whisper-tel2-ct2", "rol-modeli"):
        (tmp_path / ad).mkdir()
    var, eksik = ph.model_listesi(tmp_path, anlam=False)
    assert eksik == [] and {k.name for k in var} == {"flag-model-kendi-v8b", "flag-model-kendi-v8c", "flag-model-kendi-v8d", "flag-model-kendi-v8e", "flag-model-kendi-v8f", "flag-model-kendi-v8g", "whisper-tel2-ct2",
                                                     "rol-modeli"}  # isteğe bağlılar eksik olabilir
    _, eksik = ph.model_listesi(tmp_path, anlam=True)
    assert eksik == [ph.ANLAM_MODELI]
    (tmp_path / "whisper-tel2-ct2").rmdir()
    assert ph.model_listesi(tmp_path, anlam=False)[1] == ["whisper-tel2-ct2"]


def test_env_ornegi():
    e = ph.env_ornegi("1.2.3", anlam=True)
    assert "SURUM=1.2.3\n" in e and "IMAJ_EK=-anlam" in e and "MODELLER_DIR=./modeller" in e and "ANLAM_MODELI=/modeller/" in e
    assert e.count("\nMODELLER_DIR=") == 1 and "POSTGRES_SIFRE=" in e
    assert "SURUM=1.2.3\n" in ph.env_ornegi("1.2.3", anlam=False)


def test_compose_ayni_proje_adi_ve_hazir_imaj():
    m = (ph.KOK / "docker-compose.yml").read_text(encoding="utf-8")
    assert "\nname: ses-flag-tespiti\n" in m  # güncellemede veri birimleri aynı kalır
    assert m.count("/ses-flag-backend:${SURUM:-1.0.0}${IMAJ_EK:-}") == 2
    assert "/ses-flag-web:${SURUM:-1.0.0}\n" in m  # web imajının -anlam sürümü yok (23.12 paket denemesi)


def test_model_atlanacaklar():
    flag = ["model-int8.onnx", "model.safetensors", "tokenizer.json", "checkpoint-500"]
    assert ph.model_atlanacaklar("x", flag) == {"model.safetensors", "checkpoint-500"}
    gliner = ["model.safetensors", "gliner_config.json", "tokenizer.json"]
    assert ph.model_atlanacaklar("x", gliner) == set()  # ONNX yok: ağırlık pakete girer


def test_kur_ps1_bom():
    # Windows PowerShell 5.1 BOM'suz UTF-8'i ANSI okur, Türkçe karakterler bozulur
    assert (ph.KOK / "deploy" / "kur.ps1").read_bytes().startswith(b"\xef\xbb\xbf")
