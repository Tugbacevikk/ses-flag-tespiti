import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.alici import Alici  # noqa: E402


def test_alici_yazilmasi_biten_dosyayi_yukler_ve_tasir(tmp_path):
    gonderilen = []

    def gonder(p, ek):
        gonderilen.append((p.name, ek["kaynak_yol"]))
        return ("red", "415") if p.name == "bozuk.wav" else ("tamam", "çağrı x")

    (tmp_path / "santral").mkdir()
    (tmp_path / "santral" / "a.wav").write_bytes(b"123")
    (tmp_path / "bozuk.wav").write_bytes(b"1")
    (tmp_path / "not.txt").write_text("x")
    al = Alici(tmp_path, gonder, sakla=True)
    assert al.bir_tur()["bekliyor"] == 2 and not gonderilen  # ilk görüşte bekler (yazılıyor olabilir)
    s = al.bir_tur()
    assert s["tamam"] == 1 and s["red"] == 1
    assert ("a.wav", "santral/a.wav") in gonderilen
    assert not (tmp_path / "santral" / "a.wav").exists()
    assert list((tmp_path / "islendi").rglob("a.wav")) and (tmp_path / "hatali" / "bozuk.wav").exists()
    assert al.bir_tur() == {"tamam": 0, "red": 0, "ulasilamadi": 0, "bekliyor": 0}  # islendi/ yeniden gönderilmez


def test_api_yoksa_dosya_yerinde_kalir(tmp_path):
    (tmp_path / "a.wav").write_bytes(b"123")
    al = Alici(tmp_path, lambda p, ek: ("ulasilamadi", "bağlantı yok"))
    al.bir_tur()
    assert al.bir_tur()["ulasilamadi"] == 1 and (tmp_path / "a.wav").exists()


def test_saklanmazsa_yuklenen_silinir(tmp_path):
    (tmp_path / "a.wav").write_bytes(b"123")
    (tmp_path / "bozuk.wav").write_bytes(b"1")
    al = Alici(tmp_path, lambda p, ek: ("tamam", "ok") if p.name == "a.wav" else ("red", "415"))  # varsayılan: sakla=False
    al.bir_tur()
    assert al.bir_tur()["tamam"] == 1
    assert not (tmp_path / "a.wav").exists() and not (tmp_path / "islendi").exists()
    assert (tmp_path / "hatali" / "bozuk.wav").exists()  # bozuk olan incelensin diye kalır
