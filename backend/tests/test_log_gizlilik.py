"""KVKK: çağrı işlenirken ve sonuçlar okunurken loglara konuşma metni, ses dosyası adı ya da anahtar yazılmaz.

Tüm kaydediciler DEBUG düzeyinde dinlenir; işleme, transkript, Flag Arama ve düzeltme uçları çağrılır. Sonra log
metninde müşterinin söylediği kelimeler, dosya adı ve API anahtarı aranır.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from test_api import CUMLELER, bekle, istemci, ses_uret  # noqa: E402,F401

GIZLI_ANAHTAR = "gizli-anahtar-7f3a"
DOSYA = "musteri_ahmet_0532.wav"


def test_loglarda_konusma_metni_yok(istemci, caplog):
    caplog.set_level(logging.DEBUG)
    wav = ses_uret([(1, 0.5, 2.0), (0, 3.5, 1.0), (1, 5.5, 2.0), (0, 8.5, 3.0)])
    bas = {"X-API-Key": GIZLI_ANAHTAR}
    with istemci(anahtar=GIZLI_ANAHTAR) as c:
        r = c.post("/api/calls", files={"dosya": (DOSYA, wav)}, headers=bas).json()
        assert bekle_basli(c, r["is_id"], bas)["durum"] == "bitti"
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript", headers=bas).json()
        assert any(s["kelimeler"] for s in tr["siralar"])  # metin gerçekten üretildi
        c.get("/api/ara", headers=bas)
        sira = next(s for s in tr["siralar"] if s["kelimeler"])
        assert c.post(f"/api/calls/{r['cagri_id']}/metin", headers=bas,
               json={"sira_no": sira["no"], "metin": "zebrakuyruk mavigeçit karpuzlimon"}).status_code == 200
    log = caplog.text.lower()
    kelimeler = {k for c in CUMLELER.values() for k in c.split() if len(k) > 4} | {"zebrakuyruk", "mavigeçit", "karpuzlimon"}
    sizan = sorted(k for k in kelimeler if k in log)
    assert not sizan, f"logda konuşma metni: {sizan}"
    assert GIZLI_ANAHTAR not in caplog.text
    assert "ahmet" not in log and "0532" not in log


def bekle_basli(c, is_id, bas, sn=20):
    import time
    son = time.time() + sn
    while time.time() < son:
        d = c.get(f"/api/jobs/{is_id}", headers=bas).json()
        if d["durum"] in ("bitti", "hata"):
            return d
        time.sleep(0.05)
    raise TimeoutError(d)


def test_erisim_logunda_sorgu_yok():
    from flagapi.api import SorguGizle
    k = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                          ("127.0.0.1:5000", "GET", "/api/ara?q=ahmet+iptal", "1.1", 200), None)
    assert SorguGizle().filter(k) and k.getMessage() == '127.0.0.1:5000 - "GET /api/ara HTTP/1.1" 200'
    k2 = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s", ("düz",), None)
    assert SorguGizle().filter(k2) and k2.getMessage() == "düz"
