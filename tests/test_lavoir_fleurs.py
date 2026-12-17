"""lavoir_olc.py ve fleurs_hazirla.py saf yardımcıları (ağ gerekmez)."""
import io
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import fleurs_hazirla as fh  # noqa: E402
import lavoir_olc as lv  # noqa: E402


def satir(i, gold, metin, rol="user", kind="a", p="p0", alan="banka_destek", **ek):
    return {"id": f"train/{alan}/{i:05d}/{p}/{kind}", "workflow": alan, "gold": gold,
            "state": [{"role": rol, "text": metin}, {"role": "assistant", "text": "Hangi kart?"}], **ek}


def test_sade_ve_beklenen():
    assert lv.sade("şikâyet_birimi") == "sikayet_birimi" and lv.sade("İADE") == "iade"
    assert lv.beklenen("şikâyet_birimi") == {"SIKAYET"} and lv.beklenen("kart_hizmetleri") == set()
    assert lv.beklenen("iade_talebi") == {"IADE"}


def test_diyaloglar_tekil_ve_musteri_sozleri():
    s = [satir(0, "şikâyet_birimi", "Kartım çalışmıyor rezalet"), satir(0, "şikâyet_birimi", "x", kind="b"),
         satir(1, "krediler", "Kredi faizini sormak istiyorum", p="p1", profile={"tazminat": "evet"}),
         satir(2, "krediler", "Merhaba", rol="musteri"), satir(3, "x", "y", alan="kargo_teslimat")]
    d = lv.diyaloglar(s)
    assert [x["anahtar"] for x in d] == ["banka_destek/00000/p0", "banka_destek/00001/p1", "banka_destek/00002/p0",
                                         "kargo_teslimat/00003/p0"]
    assert d[0]["sozler"] == ["Kartım çalışmıyor rezalet"]  # asistanın sorusu alınmaz
    assert d[1]["profil"] == {"tazminat": "evet"}
    assert len(lv.diyaloglar(s, en_cok=1)) == 2  # alan başına 1
    # rol adı tanınmazsa ilk konuşan müşteri sayılır
    assert lv.musteri_sozleri([{"role": "A", "text": "iade istiyorum"}, {"role": "B", "text": "tabii"}]) == \
        ["iade istiyorum"]


def test_stt_bicimi_ve_rapor():
    assert lv.stt_bicimi("Kartım, ÇALIŞMIYOR!") == ["kartım", "çalışmıyor"]
    d = [{"alan": "banka_destek", "gold": "şikâyet_birimi", "profil": {"tazminat": "evet"}, "sozler": ["a"],
          "beklenen": {"SIKAYET"}, "bizim": {"SIKAYET"}, "gliner": set()},
         {"alan": "banka_destek", "gold": "krediler", "profil": {}, "sozler": ["b"], "beklenen": set(),
          "bizim": {"SIKAYET"}, "gliner": set()}]
    z = lv.zayif_olcum(d, "bizim")
    assert z["SIKAYET"] == {"beklenen": 1, "bulunan": 1, "diger": 1, "konan": 1}
    r = lv.rapor(d, ["bizim", "gliner"], "deneme")
    assert "| SIKAYET | 1 | %100 | %0 | 1 | %100 | %0 |" in r and "tazminat = evet" in r


def test_fleurs_tsv_ve_cikar(tmp_path):
    tsv = "1\ta.wav\tMerhaba Dünya.\tmerhaba dünya\tm e r\t16000\tFEMALE\n2\tb.wav\tİki\tiki\ti k i\t8000\tMALE\n"
    m = fh.tsv_oku(tsv)
    assert m == {"a.wav": "merhaba dünya", "b.wav": "iki"}
    tar = tmp_path / "t.tar.gz"
    with tarfile.open(tar, "w:gz") as t:
        for ad in ("a.wav", "c.wav"):
            v = b"RIFF0000"
            bilgi = tarfile.TarInfo(f"test/{ad}")
            bilgi.size = len(v)
            t.addfile(bilgi, io.BytesIO(v))
    n = fh.cikar(tar, m, tmp_path / "cikti")
    assert n == 1 and (tmp_path / "cikti" / "a.txt").read_text(encoding="utf-8") == "merhaba dünya\n"
    assert not (tmp_path / "cikti" / "c.wav").exists()
