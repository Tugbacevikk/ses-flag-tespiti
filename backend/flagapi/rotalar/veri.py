"""Veri İnceleme: data/bilou'daki etiketli veri dosyaları (listele, aç, kontrollü kopyayı kaydet)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..semalar import _DOSYA_ADI, ETIKET_SETI, VeriKaydi
from . import Baglam


def kur(b: Baglam) -> APIRouter:
    r = APIRouter()
    a, Oturum, kuyruk = b.a, b.Oturum, b.kuyruk
    _cagri, _turler, _flag_sayilari = b.cagri, b.turler, b.flag_sayilari

    # -------------------------------------------------------------- Veri İnceleme dosyaları
    def _veri_yolu(ad: str) -> Path:
        if not _DOSYA_ADI.match(ad) or ad.startswith("."):
            raise HTTPException(400, "geçersiz dosya adı")
        return a.veri_dir / ad

    def _kontrollu_adi(ad: str) -> str:
        kok = ad.removesuffix(".jsonl")
        return ad if kok.endswith("_kontrollu") else f"{kok}_kontrollu.jsonl"

    def _oku(yol: Path) -> list[dict]:
        with yol.open(encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    @r.get("/api/veri")
    def veri_listesi():
        if not a.veri_dir.exists():
            return {"klasor": str(a.veri_dir), "dosyalar": []}
        dosyalar = []
        for yol in sorted(a.veri_dir.glob("*.jsonl")):
            if yol.stem.endswith("_kontrollu") or yol.stem.startswith("sorunlu"):
                continue  # kontrollü kopyalar ana dosyanın içinde gösterilir; sorunlu.jsonl BILOU değil
            kontrollu = a.veri_dir / _kontrollu_adi(yol.name)
            k = {}
            if kontrollu.exists():
                satirlar = _oku(kontrollu)
                k = {"kontrol_edilen": sum(1 for x in satirlar if x.get("kontrol")),
                     "duzeltilen": sum(1 for x in satirlar if x.get("kontrol") and x.get("duzeltildi")),
                     "son_kayit": kontrollu.stat().st_mtime}
            with yol.open(encoding="utf-8") as f:
                satir = sum(1 for l in f if l.strip())
            dosyalar.append({"ad": yol.name, "satir": satir, "kontrollu": k or None})
        return {"klasor": str(a.veri_dir), "dosyalar": dosyalar}

    @r.get("/api/veri/{ad}")
    def veri_ac(ad: str):
        yol = _veri_yolu(ad)
        if not yol.exists():
            raise HTTPException(404, f"{ad} yok ({a.veri_dir})")
        kontrollu = a.veri_dir / _kontrollu_adi(ad)
        if kontrollu.exists() and kontrollu != yol:
            # kaldığı yerden: kontrollü kopya + ilk hâlinin etiketleri (neyin düzeltildiğini saymak için)
            ilk = {x["id"]: x["etiketler"] for x in _oku(yol)}
            satirlar = _oku(kontrollu)
            for x in satirlar:
                x.setdefault("ilk_etiketler", ilk.get(x["id"], x["etiketler"]))
            return {"ad": ad, "kaynak": kontrollu.name, "satirlar": satirlar}
        return {"ad": ad, "kaynak": ad, "satirlar": _oku(yol)}

    @r.put("/api/veri/{ad}")
    def veri_kaydet(ad: str, kayit: VeriKaydi):
        yol = _veri_yolu(ad)
        if not yol.exists():
            raise HTTPException(404, f"{ad} yok")
        for i, x in enumerate(kayit.satirlar, 1):
            tok, et = x.get("tokenler"), x.get("etiketler")
            if not isinstance(x.get("id"), str) or not isinstance(tok, list) or not isinstance(et, list) or len(tok) != len(et):
                raise HTTPException(422, f"{i}. satır geçersiz (id, tokenler, etiketler aynı uzunlukta olmalı)")
            if bad := set(et) - ETIKET_SETI:
                raise HTTPException(422, f"{i}. satırda bilinmeyen etiket: {sorted(bad)}")
        hedef = a.veri_dir / _kontrollu_adi(ad)
        gecici = hedef.with_suffix(".jsonl.tmp")
        with gecici.open("w", encoding="utf-8") as f:   # önce geçici dosya, sonra tek adımda değiştir:
            for x in kayit.satirlar:                     # yazma yarıda kesilirse eski kayıt bozulmaz
                x = {k: v for k, v in x.items() if k != "ilk_etiketler"}
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        os.replace(gecici, hedef)
        return {"kaydedildi": str(hedef), "ad": hedef.name, "satir": len(kayit.satirlar),
                "kontrol_edilen": sum(1 for x in kayit.satirlar if x.get("kontrol"))}

    return r
