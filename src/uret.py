"""LLM ile etiketli sentetik çağrı diyalogları üretir.

OpenAI uyumlu her API ile çalışır: Ollama (yerel, ücretsiz), vLLM, OpenAI, OpenRouter...

Örnek (yerel Ollama):
    set LLM_BASE_URL=http://localhost:11434/v1
    set LLM_MODEL=qwen2.5:14b
    python src/uret.py --adet 50 --cikti data/raw/diyaloglar.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).parent))
from prompts import SISTEM_PROMPTU, json_ayikla, kullanici_promptu  # noqa: E402
from senaryo import senaryo_uret  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adet", type=int, default=20)
    ap.add_argument("--cikti", default="data/raw/diyaloglar.jsonl")
    ap.add_argument("--tohum", type=int, default=42, help="aynı tohum = aynı senaryolar")
    ap.add_argument("--sicaklik", type=float, default=0.9)
    args = ap.parse_args()

    client = OpenAI(
        base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.getenv("LLM_API_KEY", "ollama"),
    )
    model = os.getenv("LLM_MODEL", "qwen2.5:14b")
    rng = random.Random(args.tohum)

    cikti = Path(args.cikti)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    mevcut = sum(1 for _ in cikti.open(encoding="utf-8")) if cikti.exists() else 0
    for _ in range(mevcut):  # kaldığı yerden devam: aynı senaryoları atla
        senaryo_uret(rng)

    basarili = hatali = 0
    with cikti.open("a", encoding="utf-8") as f:
        for i in range(mevcut, mevcut + args.adet):
            s = senaryo_uret(rng)
            for deneme in range(3):
                try:
                    cevap = client.chat.completions.create(
                        model=model,
                        temperature=args.sicaklik,
                        messages=[
                            {"role": "system", "content": SISTEM_PROMPTU},
                            {"role": "user", "content": kullanici_promptu(s)},
                        ],
                    ).choices[0].message.content
                    veri = json_ayikla(cevap)
                    if not veri.get("siralar"):
                        raise ValueError("boş diyalog")
                    kayit = {"id": f"dlg_{i:05d}", "senaryo": s, "model": model, **veri}
                    f.write(json.dumps(kayit, ensure_ascii=False) + "\n")
                    f.flush()
                    basarili += 1
                    print(f"[{i}] ok  {s['sektor']} / {s['flagler']}")
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"[{i}] deneme {deneme + 1} hata: {e}")
                    time.sleep(1)
            else:
                hatali += 1

    print(f"\nBitti: {basarili} başarılı, {hatali} hatalı → {cikti}")


if __name__ == "__main__":
    main()
