from pathlib import Path

from flagapi.ayarlar import modelleri_coz


def test_goreli_adlar_modeller_kokune_baglanir(monkeypatch, tmp_path):
    monkeypatch.setenv("MODELLER_KOK", "/modeller")
    assert modelleri_coz("flag-model-kendi-v4d+flag-model-kendi-v4f") == \
        str(Path("/modeller/flag-model-kendi-v4d")) + "+" + str(Path("/modeller/flag-model-kendi-v4f"))
    mutlak = str(tmp_path / "a")
    assert modelleri_coz(mutlak) == mutlak
    var = tmp_path / "var"
    var.mkdir()
    monkeypatch.chdir(tmp_path)
    assert modelleri_coz("var+yok") == "var+" + str(Path("/modeller/yok"))
