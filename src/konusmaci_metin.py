"""Yönlendirici: asıl kod backend/cekirdek/konusmaci_metin.py (çalışan sistemle ortak çekirdek). Eski içe aktarmalar
(`from konusmaci_metin import ...`) aynen çalışır; bu dosya kendini gerçek modülle değiştirir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cekirdek import konusmaci_metin as _gercek  # noqa: E402

sys.modules[__name__] = _gercek
