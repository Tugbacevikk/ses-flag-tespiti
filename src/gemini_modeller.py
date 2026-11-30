"""LLM_BASE_URL / LLM_API_KEY ile erişilebilen modelleri listeler (ör. hangi Gemini Flash sürümleri açık).

    python src/gemini_modeller.py
"""
import os

from openai import OpenAI

client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"])
for m in sorted(x.id for x in client.models.list()):
    if "flash" in m or "pro" in m:
        print(m)
