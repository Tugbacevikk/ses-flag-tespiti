import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.uyari import gonder, mesaj_kur  # noqa: E402

FLAGLER = [
    {"tur": "SIKAYET", "metin": "internet yok", "konusmaci": "MUSTERI", "bas": 5.0, "bit": 6.0},
    {"tur": "IPTAL", "metin": "aboneliğimi iptal edin", "konusmaci": "MUSTERI", "bas": 75.2, "bit": 77.0},
    {"tur": "KUFUR", "metin": "salak", "konusmaci": "TEMSILCI", "bas": 90.0, "bit": 90.5},
]
CAGRI = {"id": "abc", "dosya": "c1.wav", "sure": 120.0, "ek_bilgi": {"santral_id": "A1"}}


def test_mesaj_yalniz_secili_turler():
    g = mesaj_kur(CAGRI, FLAGLER, {"IPTAL", "KUFUR"}, "http://arayuz:8080/")
    assert g["cagri"]["flag_sayilari"] == {"IPTAL": 1, "KUFUR": 1}
    assert "01:15 İptal (müşteri)" in g["text"] and "Küfür (temsilci)" in g["text"] and "internet" not in g["text"]
    assert g["text"].endswith("http://arayuz:8080/?cagri=abc")
    assert mesaj_kur(CAGRI, FLAGLER[:1], {"IPTAL", "KUFUR"}) is None


def test_gonder_ve_ulasilamaz():
    alinan = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            alinan.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    sunucu = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=sunucu.handle_request, daemon=True).start()
    assert gonder(f"http://127.0.0.1:{sunucu.server_port}/hook", {"text": "deneme ğüş"})
    assert alinan == [{"text": "deneme ğüş"}]
    assert gonder("http://127.0.0.1:9/yok", {"text": "x"}, zaman_asimi=1) is False  # hata fırlatmaz
