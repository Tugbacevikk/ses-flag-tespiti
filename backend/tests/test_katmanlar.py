"""Katman kuralları: çalışan sistem (flagapi + cekirdek) eğitim/ölçüm betiklerine (src/) bağımlı değildir; cekirdek
flagapi'ye bağımlı değildir. Docker imajı src/'yi içermez, bu test bunun bozulmamasını sağlar."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).parents[1]
SRC = BACKEND.parent / "src"


def _ice_aktarilanlar(klasor: Path) -> set[tuple[str, str]]:
    out = set()
    for p in klasor.rglob("*.py"):
        for d in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(d, ast.ImportFrom) and d.module and d.level == 0:
                out.add((p.name, d.module.split(".")[0]))
            elif isinstance(d, ast.Import):
                out |= {(p.name, a.name.split(".")[0]) for a in d.names}
    return out


def test_flagapi_src_modulu_ice_aktarmaz():
    yonlendirici = {"bilou", "tahmin", "toparla", "baglam", "stt_bicimi", "olumsuzluk", "konusmaci_metin", "rol_modeli"}
    src_modulleri = {p.stem for p in SRC.glob("*.py")} - yonlendirici
    for klasor in ("flagapi", "cekirdek"):
        ihlal = {x for x in _ice_aktarilanlar(BACKEND / klasor) if x[1] in src_modulleri | yonlendirici}
        assert not ihlal, f"{klasor} src/ modülü içe aktarıyor: {sorted(ihlal)}"


def test_cekirdek_flagapiye_bagimli_degil():
    assert not {x for x in _ice_aktarilanlar(BACKEND / "cekirdek") if x[1] == "flagapi"}


def test_src_olmadan_acilir(tmp_path):
    """Yalnız backend/ yoluyla (Docker'daki gibi) tüm flagapi modülleri ve cekirdek içe aktarılır."""
    kod = ("import sys, importlib, pkgutil, flagapi, cekirdek\n"
           "assert not any(p.rstrip('/').endswith('src') for p in sys.path), sys.path\n"
           "for pk in (flagapi, cekirdek):\n"
           "    for m in pkgutil.walk_packages(pk.__path__, pk.__name__ + '.'):\n"
           "        if '.goc.' not in m.name: importlib.import_module(m.name)\n"
           "print('tamam')\n")
    ortam = {**os.environ, "PYTHONPATH": ""}
    r = subprocess.run([sys.executable, "-c", kod], cwd=BACKEND, capture_output=True, text=True, env=ortam, timeout=300)
    assert r.returncode == 0 and "tamam" in r.stdout, r.stderr[-2000:]


def test_src_yonlendiricileri_ayni_modulu_verir():
    kod = (f"import sys; sys.path.insert(0, {str(SRC)!r})\n"
           "import bilou, tahmin, rol_modeli, cekirdek.bilou, cekirdek.tahmin, cekirdek.rol_modeli\n"
           "assert bilou is cekirdek.bilou and tahmin is cekirdek.tahmin and rol_modeli is cekirdek.rol_modeli\n"
           "from toparla import _bilou, _sade\nprint('tamam')\n")
    r = subprocess.run([sys.executable, "-c", kod], cwd=BACKEND.parent, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "tamam" in r.stdout, r.stderr[-2000:]


def test_alt_katmanlar_ust_katmana_bagimli_degil():
    """Bağımlılık yönü tek: rotalar/api → isleme/gorevler → (listeler, duzeltme, tur_kurallari, anlam, db, …).
    Alt katman bir üst katmanı içe aktarırsa döngü ve gizli bağımlılık olur (23.12 bölünmesinden sonra korunur)."""
    ust = {"api", "rotalar", "isleme", "gorevler", "kuyruk", "isci", "alici"}
    alt = [BACKEND / "flagapi" / "listeler", BACKEND / "flagapi" / "duzeltme.py", BACKEND / "flagapi" / "tur_kurallari.py",
           BACKEND / "flagapi" / "anlam.py", BACKEND / "flagapi" / "db.py"]
    for yol in alt:
        dosyalar = yol.rglob("*.py") if yol.is_dir() else [yol]
        for p in dosyalar:
            for d in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if isinstance(d, ast.ImportFrom) and d.level > 0 and d.module:
                    assert d.module.split(".")[0] not in ust, f"{p.relative_to(BACKEND)} üst katmanı içe aktarıyor: {d.module}"
