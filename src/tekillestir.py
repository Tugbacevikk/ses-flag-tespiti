"""Ham diyalog dosyasında aynı kimliği taşıyan kayıtlardan yalnız ilkini bırakır (ör. aynı dosyaya yanlışlıkla
iki üretim birden yazdıysa). Yedek: <dosya>.yedek

    python src/tekillestir.py data/raw/diyaloglar_halk_giden.jsonl
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path


def tekillestir(yol: Path) -> tuple[int, int]:
    satirlar = [l for l in yol.read_text(encoding="utf-8").splitlines() if l.strip()]
    gorulen, kalan = set(), []
    for l in satirlar:
        k = json.loads(l).get("id")
        if k in gorulen:
            continue
        gorulen.add(k)
        kalan.append(l)
    if len(kalan) != len(satirlar):
        shutil.copy(yol, yol.with_suffix(yol.suffix + ".yedek"))
        yol.write_text("\n".join(kalan) + "\n", encoding="utf-8")
    return len(satirlar), len(kalan)


if __name__ == "__main__":
    for y in sys.argv[1:]:
        once, sonra = tekillestir(Path(y))
        print(f"{y}: {once} kayıt → {sonra} (atılan {once - sonra})")
