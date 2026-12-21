"""Yönlendirici: asıl kod backend/cekirdek/stt_bicimi.py (çalışan sistemle ortak çekirdek). Eski içe aktarmalar
(`from stt_bicimi import ...`) ve komutlar aynen çalışır; bu dosya kendini gerçek modülle değiştirir."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cekirdek import stt_bicimi as _gercek  # noqa: E402

if __name__ == "__main__":
    pass
else:
    sys.modules[__name__] = _gercek
