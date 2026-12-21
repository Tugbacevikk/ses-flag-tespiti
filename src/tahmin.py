"""Yönlendirici: asıl kod backend/cekirdek/tahmin.py (çalışan sistemle ortak çekirdek). Eski içe aktarmalar
(`from tahmin import ...`) ve komutlar aynen çalışır; bu dosya kendini gerçek modülle değiştirir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cekirdek import tahmin as _gercek  # noqa: E402

if __name__ == "__main__":
    sys.exit(_gercek.main())
else:
    sys.modules[__name__] = _gercek
