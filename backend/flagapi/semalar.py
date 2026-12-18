"""API istek gövdeleri (pydantic) ve ortak sabitler."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

UZANTILAR = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".amr", ".webm", ".wma", ".3gp", ".mp4"}
TURLER = ("SIKAYET", "IPTAL", "KUFUR", "IADE")
ETIKET_SETI = {"O"} | {f"{on}-{t}" for t in TURLER for on in "BILU"}
_DOSYA_ADI = re.compile(r"^[\w.-]+\.jsonl$")
TUR_KALIBI = r"^[A-Z][A-Z0-9_]{1,15}$"
RENK_KALIBI = r"^#[0-9a-fA-F]{6}$"


class TurIstegi(BaseModel):
    """Şirkete özel flag türü (yalnız kelime listesiyle bulunur)."""
    ad: str = Field(min_length=2, max_length=40)
    renk: str | None = Field(None, pattern=RENK_KALIBI)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] = "MUSTERI"
    tanim: str | None = Field(None, max_length=300, description="anlamdan bul için Türkçe tanım (isteğe bağlı)")
    ipucu: str | None = Field(None, max_length=500, description="ipucu kelimeleri, virgülle (isteğe bağlı)")
    anlam_esik: float | None = Field(None, ge=0.3, le=0.99, description="türe özel anlam eşiği (boşsa genel)")
    celisen: list[str] | None = Field(None, max_length=10, description="çelişen tür kodları (aynı sözde varsa flag yok)")


class TurGuncelleme(BaseModel):
    ad: str | None = Field(None, min_length=2, max_length=40)
    renk: str | None = Field(None, pattern=RENK_KALIBI)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] | None = None
    aktif: bool | None = None
    tanim: str | None = Field(None, max_length=300, description="boş metin tanımı kaldırır")
    ipucu: str | None = Field(None, max_length=500, description="ipucu kelimeleri, virgülle; boş metin kaldırır")
    anlam_esik: float | None = Field(None, ge=0, le=0.99, description="türe özel anlam eşiği; 0 genel eşiğe döndürür")
    celisen: list[str] | None = Field(None, max_length=10, description="çelişen tür kodları; boş liste kaldırır")


class AnlamOnizleIstegi(BaseModel):
    """Kaydetmeden önce: bu tanım + ipucu + eşikle mevcut çağrılarda hangi cümleler bulunurdu."""
    tur: str | None = Field(None, pattern=TUR_KALIBI, description="var olan tür (hariç listesi ve kimde için)")
    tanim: str = Field(min_length=5, max_length=300)
    ipucu: str | None = Field(None, max_length=500)
    kimde: Literal["MUSTERI", "TEMSILCI", "HEPSI"] | None = None
    esik: float | None = Field(None, ge=0.3, le=0.99)
    en_cok_cagri: int = Field(300, ge=1, le=5000)
    en_cok_cumle: int = Field(300, ge=1, le=2000, description="modelin bakacağı en çok cümle (süre sınırı)")
    ornek: int = Field(40, ge=0, le=200)


class IfadeIstegi(BaseModel):
    tur: str = Field(pattern=TUR_KALIBI)
    tip: Literal["ara", "haric"] = "ara"
    ifade: str = Field(min_length=2, max_length=200)


class TopluIfadeIstegi(BaseModel):
    """Dosyadan ya da yapıştırılan metinden çok ifade: satır, virgül ya da noktalı virgülle ayrılmış."""
    tur: str = Field(pattern=TUR_KALIBI)
    tip: Literal["ara", "haric"] = "ara"
    metin: str = Field(min_length=1, max_length=200_000)


class VeriKaydi(BaseModel):
    satirlar: list[dict] = Field(..., max_length=200_000)


class IncelemeIstegi(BaseModel):
    cagri_id: str
    karar: Literal["dogru", "yanlis", "eksik", "tur_degisti"]
    flag_id: int | None = None
    dogru_tur: str | None = Field(None, pattern=TUR_KALIBI)  # yerleşik dört tür ya da arayüzde tanımlı özel tür
    sira_no: int | None = None
    kelime_bas: int | None = Field(None, ge=0)
    kelime_bit: int | None = Field(None, ge=0)
    not_: str | None = Field(None, alias="not", max_length=2000)
    inceleyen: str | None = Field(None, max_length=64)


class DuzeltmeIstegi(BaseModel):
    """Arayüzden insan düzeltmesi. Kelime aralığı sıranın kelime sırasıdır (0'dan, iki uç dahil)."""
    islem: Literal["flag_sil", "flag_tur", "flag_ekle", "flag_dogru", "konusmaci"]
    sira_no: int = Field(ge=0)
    kelime_bas: int | None = Field(None, ge=0)
    kelime_bit: int | None = Field(None, ge=0)
    tur: str | None = Field(None, pattern=TUR_KALIBI)
    konusmaci: Literal["MUSTERI", "TEMSILCI", "SISTEM", "BILINMIYOR"] | None = None  # BILINMIYOR: emin değilim
    inceleyen: str | None = Field(None, max_length=64)


class MetinIstegi(BaseModel):
    """Konuşma sırasının metnini düzelt (ses tanıma yanlış yazmış). Boş metin düzeltmeyi geri alır."""
    sira_no: int = Field(ge=0)
    metin: str = Field(max_length=2000)
    inceleyen: str | None = Field(None, max_length=64)


class SatirIstegi(BaseModel):
    """Satırı böl (kelime_bas: yeni satırın ilk kelimesi) ya da öncekiyle birleştir."""
    islem: Literal["bol", "birlestir"]
    sira_no: int = Field(ge=0)
    kelime_bas: int | None = Field(None, ge=1)
    inceleyen: str | None = Field(None, max_length=64)
