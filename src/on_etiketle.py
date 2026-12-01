"""Veri İnceleme yükünü azaltır: bir BILOU dosyasını (ör. gercek_ses.jsonl) Gemini'ye de etiketletir.
Model ile Gemini AYNI etiketi verdiyse satır kontrol edilmiş sayılır; yalnız ANLAŞMAZLIKLAR elle bakılmak üzere
kalır (Gemini'nin önerisiyle). Sonuç <ad>_kontrollu.jsonl olarak yazılır, Veri İnceleme kaldığı yerden açar.

    python src/on_etiketle.py data/bilou/gercek_ses.jsonl

Varsa önceki elle kontrol edilmiş satırlara dokunulmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bilou import bilou_cevir  # noqa: E402
from toparla import bitisikleri_birlestir  # noqa: E402
from uret import GunlukKotaDoldu, openai_llm, tekrarla, toplu_etiketle  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dosya")
    ap.add_argument("--toplu", type=int, default=12)
    a = ap.parse_args()
    yol = Path(a.dosya)
    kontrollu = yol.with_name(yol.stem + "_kontrollu.jsonl")
    satirlar = [json.loads(l) for l in yol.open(encoding="utf-8") if l.strip()]
    elle = {}
    if kontrollu.exists():
        elle = {x["id"]: x for x in map(json.loads, kontrollu.open(encoding="utf-8")) if x.get("kontrol")}
    bekleyen = [s for s in satirlar if s["id"] not in elle]
    model = os.getenv("LLM_ETIKET_MODEL") or os.getenv("LLM_MODEL", "qwen2.5:7b")
    llm = openai_llm(0.2)
    gemini: dict[str, list[str]] = {}
    for i in range(0, len(bekleyen), a.toplu):
        grup = bekleyen[i: i + a.toplu]
        try:
            sonuc = tekrarla(lambda: toplu_etiketle(llm, model, [(None, " ".join(s["tokenler"])) for s in grup]))
        except GunlukKotaDoldu as e:
            sys.exit(f"Günlük kota doldu ({e}); yarın tekrar çalıştır.")
        if sonuc is None:
            print(f"  ! {grup[0]['id']}… grubu etiketlenemedi, bu satırlar elle bakılacak")
            continue
        for s, (flagler, _) in zip(grup, sonuc):
            tok, et, uyari = bilou_cevir(" ".join(s["tokenler"]), flagler)
            if [t for t in tok] != s["tokenler"] or uyari:
                continue  # kelime eşleşmedi: elle bakılsın
            gemini[s["id"]] = bitisikleri_birlestir(tok, et)
    cikti, ayni, farkli = [], 0, 0
    for s in satirlar:
        if s["id"] in elle:
            cikti.append(elle[s["id"]])
            continue
        g = gemini.get(s["id"])
        if g is not None and g == s["etiketler"]:
            cikti.append({**s, "kontrol": True, "otomatik": "model=gemini"})
            ayni += 1
        else:
            cikti.append({**s, "etiketler": g or s["etiketler"], "kontrol": False,
                          "model_onerisi": s["etiketler"]})
            farkli += 1
    kontrollu.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in cikti), encoding="utf-8")
    print(f"{len(satirlar)} satır: {len(elle)} zaten elle kontrollü, {ayni} model ile Gemini aynı (otomatik onay), "
          f"{farkli} ANLAŞMAZLIK → elle bakılacak (Gemini önerisiyle açılır)\n→ {kontrollu}")


if __name__ == "__main__":
    sys.exit(main())
