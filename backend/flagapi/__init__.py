"""Ses Flag Tespiti backend'i."""
import os

# Modeller ONNX/CTranslate2 ile çalışır, PyTorch gerekmez; transformers yalnız tokenizer için yüklenir. Açılıştaki
# "PyTorch was not found" uyarısı yanıltıcı (PowerShell'de kırmızı hata gibi görünür), bu yüzden susturulur.
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
