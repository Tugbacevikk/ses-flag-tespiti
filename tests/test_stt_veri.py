import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stt_veri import etiket_tasi  # noqa: E402


def test_etiketler_stt_ciktisina_tasinir():
    tok = "faturam fazla geldi amına kodumun hattı".split()
    et = ["B-SIKAYET", "I-SIKAYET", "L-SIKAYET", "B-KUFUR", "L-KUFUR", "O"]
    # STT küfrü bozmuş (değiştirme), araya kelime eklemiş, bir kelimeyi yutmuş
    hyp = "faturam çok fazla geldi amarok odunun".split()
    ref, h = etiket_tasi(tok, et, hyp)
    assert ref == tok
    assert h == ["B-SIKAYET", "I-SIKAYET", "I-SIKAYET", "L-SIKAYET", "B-KUFUR", "L-KUFUR"]


def test_bitisik_iki_ayni_tur_obek_karismaz_ve_bos():
    tok = "iptal edin hemen iptal edin".split()
    et = ["B-IPTAL", "L-IPTAL", "O", "B-IPTAL", "L-IPTAL"]
    _, h = etiket_tasi(tok, et, "iptal edin hemen iptal edin".split())
    assert h == et
    _, h2 = etiket_tasi(tok, et, ["merhaba"])
    assert len(h2) == 1


def test_uctan_uca_sahte_tts_ve_stt(tmp_path, monkeypatch):
    """Hat: bölme (yalnız eğitim), seslendirme, STT, etiket taşıma, kaldığı yerden sürme."""
    import json

    import numpy as np

    import stt_veri
    from egit import diyalog_id, kume

    cumleler = {}

    def sahte_tts(url):
        def seslendir(metin, ses, hiz):
            n = len(cumleler) + 1
            cumleler[n] = metin
            return np.full(n * 1000, 0.1, np.float32)  # uzunluk = cümle numarası
        return seslendir, ["a", "b"]

    class Kelime:
        def __init__(self, m):
            self.metin = m

    class SahteStt:
        def __init__(self, *a, **k):
            pass

        def yaz(self, x):
            n = round((len(x) - 2 * 4800) / 1000)  # baştaki/sondaki 0,3 sn sessizlik
            n = min(cumleler, key=lambda k: abs(k * 1000 - (len(x) - 9600)))
            return [Kelime(w.replace("kodumun", "odunun")) for w in cumleler[n].split()]

    monkeypatch.setattr(stt_veri, "seslen_tts", sahte_tts)
    import ses_uret
    monkeypatch.setattr(ses_uret, "hat", lambda x, tur: (x, stt_veri.SR))
    import flagapi.stt
    monkeypatch.setattr(flagapi.stt, "MihuStt", SahteStt)
    veri = tmp_path / "v.jsonl"
    with veri.open("w", encoding="utf-8") as f:
        for i in range(40):
            f.write(json.dumps({"id": f"dlg_{i:05d}_01", "konusmaci": "MUSTERI",
                                "tokenler": ["faturam", "geldi", "amına", "kodumun"],
                                "etiketler": ["B-SIKAYET", "L-SIKAYET", "B-KUFUR", "L-KUFUR"]}) + "\n")
    cikti = tmp_path / "stt.jsonl"
    monkeypatch.setattr(sys, "argv", ["x", "--veri", str(veri), "--cikti", str(cikti), "--adet", "10"])
    stt_veri.main()
    s = [json.loads(l) for l in cikti.read_text(encoding="utf-8").splitlines()]
    assert len(s) == 10 and all(kume(diyalog_id(x["id"][:-4]), 0.1, 0.1) == "egitim" for x in s)
    assert s[0]["tokenler"][-1] == "odunun" and s[0]["etiketler"] == ["B-SIKAYET", "L-SIKAYET", "B-KUFUR", "L-KUFUR"]
    monkeypatch.setattr(sys, "argv", ["x", "--veri", str(veri), "--cikti", str(cikti), "--adet", "15"])
    stt_veri.main()  # kaldığı yerden: 5 tane daha
    assert len(cikti.read_text(encoding="utf-8").splitlines()) == 15


def test_test_bolumu_yalniz_test_diyaloglari(tmp_path, monkeypatch):
    import json

    import numpy as np

    import flagapi.stt
    import ses_uret
    import stt_veri
    from egit import diyalog_id, kume

    def sahte_tts(url):
        return (lambda metin, ses, hiz: np.full(1600, 0.1, np.float32)), ["a"]

    class SahteStt:
        def __init__(self, *a, **k):
            pass

        def yaz(self, x):
            return [flagapi.stt.Kelime("iptal", 0, 0.1), flagapi.stt.Kelime("edin", 0.1, 0.2)]

    monkeypatch.setattr(stt_veri, "seslen_tts", sahte_tts)
    monkeypatch.setattr(ses_uret, "hat", lambda x, tur: (x, stt_veri.SR))
    monkeypatch.setattr(flagapi.stt, "MihuStt", SahteStt)
    veri = tmp_path / "v.jsonl"
    with veri.open("w", encoding="utf-8") as f:
        for d in range(60):
            f.write(json.dumps({"id": f"dlg_{d:05d}_01", "konusmaci": "MUSTERI", "tokenler": ["iptal", "edin"],
                                "etiketler": ["B-IPTAL", "L-IPTAL"]}) + "\n")
    cikti = tmp_path / "t.jsonl"
    monkeypatch.setattr(sys, "argv", ["x", "--bolum", "test", "--veri", str(veri), "--cikti", str(cikti)])
    stt_veri.main()
    satirlar = [json.loads(l) for l in cikti.open(encoding="utf-8")]
    assert satirlar and all(kume(diyalog_id(s["id"]), 0.1, 0.1) == "test" for s in satirlar)
    assert all(s["id"].endswith("-stt") for s in satirlar)
