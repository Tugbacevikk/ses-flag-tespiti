"""Firma içi Whisper verisi: metni düzeltilmiş sıraların sesi + metni dışa aktarılır; maskeli sıra alınmaz."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import bekle, istemci, ses_uret  # noqa: E402,F401

KOK = Path(__file__).parents[2]


def test_disa_aktarim(istemci, tmp_path):
    with istemci(ses_sakla=True) as c:
        wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        cid = r["cagri_id"]
        siralar = c.get(f"/api/calls/{cid}/transcript").json()["siralar"]
        c.post(f"/api/calls/{cid}/metin", json={"sira_no": siralar[-1]["no"], "metin": "üç gündür internetim çekmiyo"})
        c.post(f"/api/calls/{cid}/metin", json={"sira_no": siralar[0]["no"], "metin": "numara beş üç iki bir dört dokuz"})
        db_url = c.app.state.ayarlar.db_url
    cikti = tmp_path / "firma"
    p = subprocess.run([sys.executable, str(KOK / "src" / "whisper_firma_veri.py"), "--cikti", str(cikti),
                        "--db-url", db_url], capture_output=True, text=True, cwd=KOK / "backend")
    assert p.returncode == 0, p.stderr
    txt = sorted(cikti.glob("*.txt"))
    assert len(txt) == 1 and txt[0].read_text(encoding="utf-8") == "üç gündür internetim çekmiyo"
    assert txt[0].with_suffix(".wav").exists() and "maskeli 1" in p.stdout
