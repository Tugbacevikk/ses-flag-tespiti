"""Yönlendirici: asıl kod backend/cekirdek/rol_modeli.py (çalışan sistemle ortak çekirdek). Eski içe aktarmalar
(`from rol_modeli import ...`) aynen çalışır; bu dosya kendini gerçek modülle değiştirir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cekirdek import rol_modeli as _gercek  # noqa: E402

sys.modules[__name__] = _gercek
