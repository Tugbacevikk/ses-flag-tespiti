"""Veri İnceleme dosya uçları."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from flagapi.api import uygulama_kur  # noqa: E402
from flagapi.ayarlar import Ayarlar  # noqa: E402
from flagapi.kuyruk import ThreadKuyruk  # noqa: E402
from test_api import SahteFlag, SahteStt  # noqa: E402


@pytest.fixture
def c(tmp_path):
    a = Ayarlar()
    a.db_url, a.depo, a.redis_url, a.veri_dir = f"sqlite:///{tmp_path / 'v.db'}", tmp_path / "s", None, tmp_path / "bilou"
    a.veri_dir.mkdir()
    satirlar = [{"id": f"gercek_x_{i:05d}_00", "konusmaci": "MUSTERI", "tokenler": ["kargom", "gelmedi"],
                 "etiketler": ["B-SIKAYET", "L-SIKAYET"]} for i in range(3)]
    (a.veri_dir / "gercek.jsonl").write_text("\n".join(json.dumps(x) for x in satirlar), encoding="utf-8")
    (a.veri_dir / "sorunlu_gercek.jsonl").write_text('{"id":"x"}', encoding="utf-8")
    with TestClient(uygulama_kur(a, stt=SahteStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1))) as istemci:
        istemci.dizin = a.veri_dir
        yield istemci


def test_liste_ac_kaydet_devam(c):
    liste = c.get("/api/veri").json()["dosyalar"]
    assert [d["ad"] for d in liste] == ["gercek.jsonl"] and liste[0]["satir"] == 3 and liste[0]["kontrollu"] is None

    d = c.get("/api/veri/gercek.jsonl").json()
    assert d["kaynak"] == "gercek.jsonl" and len(d["satirlar"]) == 3
    s = d["satirlar"]
    s[0] |= {"etiketler": ["O", "O"], "kontrol": True, "duzeltildi": True}
    s[1] |= {"kontrol": True, "duzeltildi": False}
    r = c.put("/api/veri/gercek.jsonl", json={"satirlar": s})
    assert r.status_code == 200 and r.json()["ad"] == "gercek_kontrollu.jsonl" and r.json()["kontrol_edilen"] == 2
    assert (c.dizin / "gercek_kontrollu.jsonl").exists()
    assert json.loads((c.dizin / "gercek.jsonl").read_text().splitlines()[0])["etiketler"] == ["B-SIKAYET", "L-SIKAYET"]  # asıl dosya bozulmaz

    # kaldığı yerden: kontrollü kopya + ilk etiketler döner
    d2 = c.get("/api/veri/gercek.jsonl").json()
    assert d2["kaynak"] == "gercek_kontrollu.jsonl"
    assert d2["satirlar"][0]["etiketler"] == ["O", "O"] and d2["satirlar"][0]["ilk_etiketler"] == ["B-SIKAYET", "L-SIKAYET"]
    liste = c.get("/api/veri").json()["dosyalar"]
    assert liste[0]["kontrollu"]["kontrol_edilen"] == 2 and liste[0]["kontrollu"]["duzeltilen"] == 1
    # ilk_etiketler dosyaya yazılmaz
    c.put("/api/veri/gercek.jsonl", json={"satirlar": d2["satirlar"]})
    assert "ilk_etiketler" not in (c.dizin / "gercek_kontrollu.jsonl").read_text()


def test_guvenlik_ve_dogrulama(c):
    assert c.get("/api/veri/..%2F..%2Fetc%2Fpasswd").status_code in (400, 404)
    assert c.get("/api/veri/a b.jsonl").status_code == 400
    assert c.get("/api/veri/yok.jsonl").status_code == 404
    bozuk = [{"id": "x", "tokenler": ["a"], "etiketler": ["B-FOO"]}]
    assert c.put("/api/veri/gercek.jsonl", json={"satirlar": bozuk}).status_code == 422
    uzunluk = [{"id": "x", "tokenler": ["a", "b"], "etiketler": ["O"]}]
    assert c.put("/api/veri/gercek.jsonl", json={"satirlar": uzunluk}).status_code == 422
    assert not (c.dizin / "gercek_kontrollu.jsonl").exists()
