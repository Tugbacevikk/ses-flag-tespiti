import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.konusmaci import KonusmaBolutu  # noqa: E402
from flagapi.temsilci_ses import TemsilciTanima, normal  # noqa: E402

A, B = normal(np.array([1.0, 0.0])), normal(np.array([0.0, 1.0]))


class SahteGommeci:
    """Sesin ortalama genliği düşükse A sesi, yüksekse B sesi (iki ayrı kişi)."""

    def gomme(self, x):
        if x.size < 16000:
            return None
        return A if float(np.abs(x).mean()) < 0.3 else B


def sinyal(parcalar, sure):
    x = np.zeros(int(sure * 16000), np.float32)
    for bas, bit, genlik in parcalar:
        x[int(bas * 16000): int(bit * 16000)] = genlik
    return x


def test_kume_tanima_ve_roller():
    t = TemsilciTanima(SahteGommeci(), {"ayse": B}, esik=0.5)
    x = sinyal([(0.5, 2.5, 0.1), (3.0, 5.0, 0.8)], 6)
    bol = [KonusmaBolutu(0.5, 2.5, 0), KonusmaBolutu(3.0, 5.0, 1), KonusmaBolutu(5.2, 5.5, 1)]  # kısa bölüt alınmaz
    tanima = t.kumeleri_tani(x, bol)
    assert tanima[1] == ("ayse", 1.0) and tanima[0][1] < 0.5
    roller, bilgi = t.roller(tanima)
    assert roller == {0: "MUSTERI", 1: "TEMSILCI"} and bilgi["ad"] == "ayse"
    assert TemsilciTanima(SahteGommeci(), {"ayse": B}).roller({0: ("ayse", 0.2), 1: ("ayse", 0.3)}) == ({}, None)
    # iki küme de aynı derecede benziyor (müşteri sesi de yakın): ayırt edilemez → eski yol
    assert TemsilciTanima(SahteGommeci(), {"ayse": B}).roller({0: ("ayse", 0.7), 1: ("ayse", 0.75)}) == ({}, None)
    r, _ = TemsilciTanima(SahteGommeci(), {"ayse": B}).roller({0: ("ayse", 0.55), 1: ("ayse", 0.9)})
    assert r == {0: "MUSTERI", 1: "TEMSILCI"}


def test_ses_tanima_kaliptan_once_gelir(tmp_path):
    """Metin kalıbı ilk konuşanı temsilci sanıyor; ses tanıma ikinci konuşanın temsilci olduğunu biliyor."""
    import soundfile as sf
    from fastapi.testclient import TestClient
    from test_api import SahteFlag, SahteStt, bekle

    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.kuyruk import ThreadKuyruk
    from flagapi.stt import Kelime

    class SahteAyirici:
        def ayir(self, ornekler):
            return [KonusmaBolutu(0.5, 2.5, 0), KonusmaBolutu(3.0, 5.0, 1)]

    class RolStt(SahteStt):
        def yaz(self, ornekler):
            # ilk bölüt temsilci kalıbı söylüyor ama sesi müşterinin (yanıltıcı metin)
            metin = "nasıl yardımcı olabilirim aboneliğimi iptal edin" if abs(ornekler).mean() < 0.3 else \
                "kaydınızı aldım efendim"
            return [Kelime(k, i * 0.2, i * 0.2 + 0.1) for i, k in enumerate(metin.split())]

    a = Ayarlar()
    a.db_url, a.depo, a.redis_url = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None
    a.api_anahtari = a.okur_anahtari = None
    a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "model-yok")
    app = uygulama_kur(a, stt=RolStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1, max_deneme=1))
    app.state.isleyici.ayirici = SahteAyirici()
    app.state.isleyici.temsilci_tanima = TemsilciTanima(SahteGommeci(), {"ayse": B}, esik=0.5)
    b = io.BytesIO()
    sf.write(b, sinyal([(0.5, 2.5, 0.1), (3.0, 5.0, 0.8)], 6), 16000, format="WAV", subtype="FLOAT")
    with TestClient(app) as c:
        r = c.post("/api/calls", files={"dosya": ("t.wav", b.getvalue())}).json()
        d = bekle(c, r["is_id"])
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()
        cagri = c.get(f"/api/calls/{r['cagri_id']}").json()
    assert d["durum"] == "bitti", d
    assert [s["konusmaci"] for s in tr["siralar"]] == ["MUSTERI", "TEMSILCI"]
    assert d["sureler"]["temsilci_ses"]["ad"] == "ayse" and cagri["ek_bilgi"]["temsilci"] == "ayse"


def test_klasorden_gercek_gomme_modeliyle(tmp_path):
    """Gerçek WeSpeaker modeli varsa (modeller/diarizasyon) klasör okuma ve gömme uçtan uca çalışır."""
    import pytest
    import soundfile as sf

    model = Path(__file__).parents[2] / "modeller" / "diarizasyon" / "wespeaker_en_voxceleb_resnet34.onnx"
    if not model.exists():
        pytest.skip("konuşmacı gömme modeli indirilmemiş")
    g = np.random.default_rng(0)
    (tmp_path / "mehmet").mkdir()
    sf.write(tmp_path / "ayse.wav", (g.standard_normal(16000 * 3) * 0.05).astype(np.float32), 16000)
    sf.write(tmp_path / "mehmet" / "1.wav", (g.standard_normal(16000 * 2) * 0.05).astype(np.float32), 16000)
    sf.write(tmp_path / "kisa.wav", np.zeros(8000, np.float32), 16000)  # 1 sn'den kısa: alınmaz
    t = TemsilciTanima.klasorden(str(tmp_path), str(model))
    assert sorted(t.ornekler) == ["ayse", "mehmet"]
    assert all(abs(np.linalg.norm(v) - 1) < 1e-4 for v in t.ornekler.values())
    ad, s = t.benzerlik(t.ornekler["ayse"])
    assert ad == "ayse" and s > 0.99
