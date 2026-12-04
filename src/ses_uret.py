"""Etiketli diyalogları (uret.py çıktısı) çağrı kaydı gibi seslendirir: test ve STT-hatalı eğitim verisi için.

    # Seslen TTS servisi açık olmalı (sesli-asistan-gateway: python -m sesli_asistan.tts → :5600)
    python src/ses_uret.py --girdi data/raw/diyaloglar.jsonl --adet 10 --cikti data/ses

Her diyalog için:
  data/ses/<id>.wav    stereo çağrı kaydı: SOL kanal = müşteri, SAĞ kanal = temsilci (santral kaydı gibi),
                       varsayılan G.711 A-law 8 kHz (telefon hattı); sıralar arasında doğal boşluklar
  data/ses/<id>.json   doğru cevap: her sıranın konuşmacısı, metni, flag'leri ve sesteki başlangıç/bitiş saniyesi
                       (sistemin çıktısıyla karşılaştırıp STT ve flag doğruluğunu ölçmek için)

Telefon hattı kodlaması kaynağı: Tugbacevikk/sesli-asistan-gateway tools/stt/sesli_set.py (line, mix).
Sentetik ses gerçek arayanın yerini tutmaz (temiz okuma, tek ses tonu): hattı denemek ve yönü görmek içindir.
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

KOK = Path(__file__).parent.parent
SR = 16000


# ---------------------------------------------------------------- TTS

def seslen_tts(url: str, timeout: float = 60.0) -> tuple[Callable[[str, str, float], np.ndarray], list[str]]:
    """Seslen/Piper HTTP sözleşmesi: POST /synthesize {"text","voice","length_scale"} → WAV. (fonksiyon, sesler)"""
    import httpx

    istemci = httpx.Client(base_url=url.rstrip("/"), timeout=timeout)
    try:
        bilgi = istemci.get("/").json()
        sesler = list(bilgi.get("voices") or [bilgi.get("voice")])
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"TTS servisine ulaşılamadı ({url}): {e}\n"
                         "sesli-asistan-gateway klasöründe: python -m sesli_asistan.tts") from e

    def seslendir(metin: str, ses: str, hiz: float) -> np.ndarray:
        r = istemci.post("/synthesize", json={"text": metin, "voice": ses, "length_scale": hiz})
        r.raise_for_status()
        return wav_oku(r.content)

    return seslendir, [s for s in sesler if s]


def wav_oku(veri: bytes) -> np.ndarray:
    """WAV baytları → 16 kHz mono float32."""
    with wave.open(io.BytesIO(veri)) as w:
        oran, kanal, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float32) / 32768
    if kanal > 1:
        x = x.reshape(-1, kanal).mean(axis=1)
    return yeniden_ornekle(x, oran, SR)


def yeniden_ornekle(x: np.ndarray, kaynak: int, hedef: int) -> np.ndarray:
    if kaynak == hedef or len(x) == 0:
        return x.astype(np.float32)
    try:
        import soxr

        return soxr.resample(x, kaynak, hedef).astype(np.float32)
    except ImportError:  # soxr yoksa doğrusal ara değer (deneme için yeterli)
        t = np.arange(int(len(x) * hedef / kaynak)) * kaynak / hedef
        return np.interp(t, np.arange(len(x)), x).astype(np.float32)


# ---------------------------------------------------------------- telefon hattı

def alaw_kodla_coz(x: np.ndarray) -> np.ndarray:
    """G.711 A-law sıkıştırıp açar (A=87.6): santral hattındaki nicemleme bozulmasını taklit eder."""
    a = 87.6
    x = np.clip(x, -1, 1)
    ax = np.abs(x)
    y = np.where(ax < 1 / a, a * ax / (1 + np.log(a)), (1 + np.log(np.maximum(a * ax, 1e-12))) / (1 + np.log(a)))
    y = np.round(y * 127) / 127                      # 8 bit (işaret + 7 bit) nicemleme
    geri = np.where(y < 1 / (1 + np.log(a)), y * (1 + np.log(a)) / a, np.exp(y * (1 + np.log(a)) - 1) / a)
    return (np.sign(x) * geri).astype(np.float32)


def hat(x: np.ndarray, tur: str) -> tuple[np.ndarray, int]:
    if tur == "genis":
        return x, SR
    if tur == "g711":
        x8 = yeniden_ornekle(x, SR, 8000)
        return alaw_kodla_coz(x8), 8000
    raise ValueError(f"bilinmeyen hat: {tur} (g711 | genis)")


def gurultu_ekle(x: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    """Konuşma seviyesinin snr_db altında beyaz + alçak geçirgen gürültü (hat cızırtısı / ortam)."""
    konusma = x[np.abs(x) > 0.01]
    if konusma.size == 0:
        return x
    g = rng.standard_normal(len(x)).astype(np.float32)
    g = np.convolve(g, np.ones(8) / 8, mode="same")
    g *= np.sqrt(np.mean(konusma ** 2)) / (np.sqrt(np.mean(g ** 2)) + 1e-9) / (10 ** (snr_db / 20))
    y = x + g
    tepe = float(np.max(np.abs(y)))
    return y / tepe * 0.98 if tepe > 0.98 else y


ZORLUKLAR = ("kolay", "orta", "zor")


def telefon_boz(x: np.ndarray, zorluk: str, r: random.Random, g: np.random.Generator,
                diger: np.ndarray | Callable[[], np.ndarray] | None = None, hat_orani: float = 0.85) -> np.ndarray:
    """Temiz 16 kHz konuşmayı gerçek çağrıya benzetir: G.711 hattı, gürültü; "zor"da ayrıca arkada başka
    konuşma (diger: ses ya da sesi üreten fonksiyon; yalnız gerekince çağrılır), kırpılma (bağırma) ve uğultu. Çıktı yine 16 kHz, aynı uzunlukta.
    stt_veri.py (flag modeli için gürültülü metin) ve whisper_egit.py (ses tanıma ince ayarı) ortak kullanır."""
    if zorluk not in ZORLUKLAR:
        raise ValueError(f"zorluk: {ZORLUKLAR}")
    n = len(x)
    x = x.astype(np.float32)
    if r.random() < hat_orani:  # çoğunlukla telefon hattı
        y, oran = hat(x, "g711")
        x = yeniden_ornekle(y, oran, SR)[:n]
        if len(x) < n:
            x = np.pad(x, (0, n - len(x)))
    snr = {"kolay": (12, 30), "orta": (6, 22), "zor": (0, 12)}[zorluk]
    if zorluk == "zor":
        if diger is not None and r.random() < 0.35:  # üst üste konuşma
            try:
                diger = diger() if callable(diger) else diger
            except Exception:  # noqa: BLE001 — arka ses üretilemezse atla
                diger = np.zeros(0, np.float32)
        else:
            diger = None
        if diger is not None and len(diger):
            bas = r.randrange(0, max(1, n - len(diger))) if n > len(diger) else 0
            d = diger[: n - bas].astype(np.float32)
            x = x.copy()
            x[bas: bas + len(d)] += d * r.uniform(0.2, 0.5)
        if r.random() < 0.5:  # bağırma / aşırı yüksek kayıt: kırpılma
            k = r.uniform(1.5, 4)
            x = np.clip(x * k, -0.6, 0.6) / 0.6
        if r.random() < 0.3:  # ortam uğultusu (alçak frekans)
            t = np.arange(n) / SR
            x = x + 0.05 * np.sin(2 * np.pi * r.uniform(50, 120) * t).astype(np.float32)
    return gurultu_ekle(x.astype(np.float32), r.uniform(*snr), g).astype(np.float32)


def wav_yaz(yol: Path, x: np.ndarray, oran: int) -> None:
    """x: (örnek,) mono ya da (kanal, örnek) stereo."""
    x = np.atleast_2d(x)
    pcm = np.clip(np.round(x.T * 32767), -32768, 32767).astype("<i2")
    with wave.open(str(yol), "wb") as w:
        w.setnchannels(x.shape[0])
        w.setsampwidth(2)
        w.setframerate(oran)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- çağrı

def cagri_uret(dlg: dict, seslendir: Callable[[str, str, float], np.ndarray], ses_musteri: str, ses_temsilci: str,
               rng: random.Random, mono: bool = False) -> tuple[np.ndarray, list[dict]]:
    """Diyalog → (2 kanallı 16 kHz ses, sıraların zaman bilgili doğru cevabı)."""
    hiz_m = rng.uniform(0.9, 1.15)   # müşteri biraz daha değişken hızda
    parcalar, dogru, t = [], [], rng.uniform(0.3, 0.8)
    for sira in dlg["siralar"]:
        musteri = sira["konusmaci"] == "MUSTERI"
        x = seslendir(sira["metin"], ses_musteri if musteri else ses_temsilci, hiz_m if musteri else 1.0)
        kanal = 0 if musteri else 1
        parcalar.append((kanal, int(t * SR), x))
        dogru.append({"konusmaci": sira["konusmaci"], "metin": sira["metin"], "flagler": sira.get("flagler", []),
                      "bas": round(t, 3), "bit": round(t + len(x) / SR, 3)})
        t += len(x) / SR + rng.uniform(0.35, 0.9)   # sıra arası boşluk
    ses = np.zeros((2, int((t + 0.5) * SR)), np.float32)
    for kanal, bas, x in parcalar:
        ses[kanal, bas: bas + len(x)] += x
    if mono:
        ses = ses.mean(axis=0, keepdims=True)
    return ses, dogru


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--girdi", default=str(KOK / "data/raw/diyaloglar.jsonl"))
    ap.add_argument("--cikti", default=str(KOK / "data/ses"))
    ap.add_argument("--adet", type=int, default=10)
    ap.add_argument("--tts", default="http://127.0.0.1:5600", help="Seslen (5600) ya da Piper (5500) servisi")
    ap.add_argument("--hat", default="g711", choices=["g711", "genis"])
    ap.add_argument("--gurultu", type=float, default=None, help="SNR dB (ör. 20 hafif, 10 belirgin); boş: yok")
    ap.add_argument("--mono", action="store_true", help="iki kanalı karıştır (konuşmacı ayrımı olmayan kayıt)")
    ap.add_argument("--musteri-sesi", help="TTS ses adı (boş: servisteki 2. ses)")
    ap.add_argument("--temsilci-sesi", help="TTS ses adı (boş: servisteki 1. ses)")
    ap.add_argument("--tohum", type=int, default=3)
    ap.add_argument("--bolum", help="egit.py'nin bolum.json'u: yalnız --kume'deki diyaloglar seslendirilir "
                    "(eğitimde görülen diyalogla ölçüm yapılmasın)")
    ap.add_argument("--kume", default="test", help="--bolum ile: test | dogrulama")
    a = ap.parse_args()

    seslendir, sesler = seslen_tts(a.tts)
    temsilci = a.temsilci_sesi or sesler[0]
    musteri = a.musteri_sesi or (sesler[1] if len(sesler) > 1 else sesler[0])
    print(f"TTS sesleri: {sesler} → müşteri: {musteri}, temsilci: {temsilci}")
    if musteri == temsilci:
        print("  ! tek ses var: iki konuşmacı aynı sesle konuşacak (kanallar yine ayrı)")

    cikti = Path(a.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    rng, nrng = random.Random(a.tohum), np.random.default_rng(a.tohum)
    diyaloglar = [json.loads(l) for l in Path(a.girdi).open(encoding="utf-8") if l.strip()]
    atilan = sum(1 for d in diyaloglar if "diyalog_modeli" not in d)
    diyaloglar = [d for d in diyaloglar if not d.get("kisisel_veri") and "diyalog_modeli" in d]
    if atilan:
        print(f"  {atilan} eski biçimli diyalog (ilk qwen denemesi) atlandı")
    if a.bolum:
        bolum = json.loads(Path(a.bolum).read_text(encoding="utf-8"))
        diyaloglar = [d for d in diyaloglar if bolum.get(d["id"]) == a.kume]
        print(f"  yalnız '{a.kume}' kümesi: {len(diyaloglar)} diyalog uygun")
        if not diyaloglar:
            sys.exit("Uygun diyalog yok (bolum.json bu diyalog dosyasıyla eğitilmiş modelin mi?)")
    diyaloglar = diyaloglar[: a.adet]
    for d in diyaloglar:
        ses, dogru = cagri_uret(d, seslendir, musteri, temsilci, rng, a.mono)
        kanallar = []
        for k in ses:
            y, oran = hat(k, a.hat)
            kanallar.append(gurultu_ekle(y, a.gurultu, nrng) if a.gurultu is not None else y)
        wav_yaz(cikti / f"{d['id']}.wav", np.stack(kanallar), oran)
        (cikti / f"{d['id']}.json").write_text(json.dumps(
            {"id": d["id"], "senaryo": d.get("senaryo"), "hat": a.hat, "gurultu_snr": a.gurultu,
             "kanallar": ["MUSTERI"] if a.mono else ["MUSTERI", "TEMSILCI"], "sure": round(ses.shape[1] / SR, 2),
             "siralar": dogru}, ensure_ascii=False, indent=1), encoding="utf-8")
        flag = sum(len(s["flagler"]) for s in dogru)
        print(f"{d['id']}.wav  {ses.shape[1] / SR:5.1f} sn  {len(dogru)} sıra  {flag} flag")
    print(f"\n{len(diyaloglar)} çağrı → {cikti}  (arayüzde Ses Analizi'ne sürükle)")


if __name__ == "__main__":
    sys.exit(main())
