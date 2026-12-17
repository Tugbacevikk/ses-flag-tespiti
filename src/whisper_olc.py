"""Ses tanıma modellerini aynı seslerde karşılaştırır: kelime hata oranı (WER, düşük = iyi) ve hız.

    python src/whisper_olc.py mihu large-v3-turbo modeller/whisper-tel-ct2 --adet 150
    # gerçek çağrılar (yalnız yerel; elle yazılmış doğru metinle): --gercek data/youtube/dogru
    #   klasörde <ad>.wav (ya da .flac) + <ad>.txt (doğru metin) çiftleri
    # bağımsız test (MediaSpeech TR, OpenSLR 108): --adet 0 --gercek data/mediaspeech/TR --gercek-ad mediaspeech
    #   --gercek-adet 500 --jiwer   (jiwer: aynı WER'i standart kütüphaneyle de hesaplar, iki sonuç aynı çıkmalı)

Modeller: "mihu" (şu anki STT), faster-whisper adı (large-v3-turbo) ya da CTranslate2 klasörü (whisper_egit.py --ct2).
Test sesi: Common Voice Türkçe TEST bölümü (eğitimde görülmez); her örnek iki hâlde ölçülür:
  temiz  — olduğu gibi
  telefon — ses_uret.telefon_boz "zor" (G.711 hat, gürültü, kırpılma, uğultu, arka konuşma); tohum sabit, hep aynı bozulma
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from ses_uret import SR, telefon_boz  # noqa: E402
from uctan_uca import normal, wer  # noqa: E402
from whisper_egit import cv_indir, cv_oku, ses_coz  # noqa: E402


def tanimlayici(ad: str, cihaz: str, isin: int = 5, ipucu: str | None = None):
    """ses (16 kHz float32) → metin döndüren fonksiyon."""
    if ad == "mihu":
        from flagapi.ayarlar import Ayarlar
        from flagapi.stt import MihuStt

        ayar = Ayarlar()
        stt = MihuStt(ayar.mihu_dir, ayar.stt_is_parcacigi)
        return lambda x: " ".join(k.metin for k in stt.yaz(x))
    from faster_whisper import WhisperModel

    if cihaz == "auto":
        try:
            import ctranslate2

            cihaz = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:  # noqa: BLE001
            cihaz = "cpu"
    if Path(ad).is_dir():
        from flagapi.stt import ct2_klasor_tamamla

        ct2_klasor_tamamla(Path(ad))
    if cihaz == "cuda":
        from flagapi.stt import cuda_dll_yukle

        cuda_dll_yukle()
    m = WhisperModel(ad, device=cihaz, compute_type="int8_float16" if cihaz == "cuda" else "int8")

    def yaz(x: np.ndarray) -> str:
        ek = {"hotwords": ipucu} if ipucu else {}
        parcalar, _ = m.transcribe(x, language="tr", beam_size=isin, condition_on_previous_text=False, **ek)
        return " ".join(p.text.strip() for p in parcalar)

    return yaz


def test_sesleri(adet: int, tohum: int) -> dict[str, list[tuple[np.ndarray, str]]]:
    ornekler = cv_oku(cv_indir("test"))
    r = random.Random(tohum)
    secilen = r.sample(range(len(ornekler)), min(adet, len(ornekler)))
    temiz, tel = [], []
    for k, i in enumerate(secilen):
        x = ses_coz(ornekler[i]["ses"])
        rr, g = random.Random(tohum * 7919 + k), np.random.default_rng(tohum * 7919 + k)
        diger = ses_coz(ornekler[secilen[(k + 1) % len(secilen)]]["ses"])
        temiz.append((x, ornekler[i]["metin"]))
        tel.append((telefon_boz(x, "zor", rr, g, diger=diger), ornekler[i]["metin"]))
    return {"temiz": temiz, "telefon": tel}


def telefonla(sesler: list[tuple[np.ndarray, str]], zorluk: str, tohum: int) -> list[tuple[np.ndarray, str]]:
    """Her sesi telefon hattından geçirir (hat her zaman: hat_orani=1); arka konuşma için bir sonraki ses."""
    out = []
    for k, (x, metin) in enumerate(sesler):
        rr, g = random.Random(tohum * 7919 + k), np.random.default_rng(tohum * 7919 + k)
        diger = sesler[(k + 1) % len(sesler)][0]
        out.append((telefon_boz(x, zorluk, rr, g, diger=diger, hat_orani=1.0), metin))
    return out


_DFN: tuple | None = None


def gurultu_azalt(x: np.ndarray, yontem: str) -> np.ndarray:
    """Whisper'dan önce gürültü azaltma (deneme). nr: noisereduce (spektral geçit, durağan olmayan gürültü; pip install
    noisereduce). dfn: DeepFilterNet3 (sinir ağı, 48 kHz; pip install deepfilternet, model ilk kullanımda iner).
    Çıktı yine 16 kHz, aynı uzunlukta."""
    global _DFN
    x = x.astype(np.float32)
    if yontem == "nr":
        import noisereduce

        y = noisereduce.reduce_noise(y=x, sr=SR, stationary=False, prop_decrease=0.85)
    elif yontem == "dfn":
        import torch
        from df.enhance import enhance, init_df

        from ses_uret import yeniden_ornekle

        if _DFN is None:
            _DFN = init_df()[:2]
        model, durum = _DFN
        x48 = yeniden_ornekle(x, SR, durum.sr())
        y48 = enhance(model, durum, torch.from_numpy(np.ascontiguousarray(x48))[None]).squeeze(0).numpy()
        y = yeniden_ornekle(y48, durum.sr(), SR)
    else:
        raise ValueError(f"bilinmeyen yöntem: {yontem}")
    y = np.asarray(y, dtype=np.float32)[: len(x)]
    return np.pad(y, (0, len(x) - len(y))) if len(y) < len(x) else y


def gercek_sesler(klasor: Path, adet: int = 0, tohum: int = 11) -> list[tuple[np.ndarray, str]]:
    """<ad>.txt + <ad>.wav/.flac çiftleri. adet > 0: sabit tohumla rastgele o kadar çift (hep aynı seçim)."""
    import soundfile as sf

    from ses_uret import yeniden_ornekle

    ciftler = []
    for txt in sorted(klasor.glob("*.txt")):
        wav = next((txt.with_suffix(u) for u in (".wav", ".flac") if txt.with_suffix(u).exists()), None)
        if wav is not None:
            ciftler.append((txt, wav))
    if adet and adet < len(ciftler):
        ciftler = sorted(random.Random(tohum).sample(ciftler, adet))
    out = []
    for txt, wav in ciftler:
        x, oran = sf.read(str(wav), dtype="float32", always_2d=True)
        out.append((yeniden_ornekle(x.mean(axis=1), oran, SR), txt.read_text(encoding="utf-8")))
    return out


def uydurma_say(dogru: str, tahmin: str, kelimeler: list[str]) -> int:
    """Modelin söylenmemiş hâlde yazdığı ipucu kelimesi sayısı (kelime başıyla eşleşir: iptal → iptali).

    Doğru metinde n kez geçen kelime tahminde m kez geçtiyse max(0, m - n) sayılır. İpucu yanlışlıkla
    "iptal", "şikayet" gibi flag kelimeleri yazdırırsa yanlış flag'e yol açar; bu sayı onu gösterir."""
    d, t = normal(dogru), normal(tahmin)
    return sum(max(0, sum(w.startswith(k) for w in t) - sum(w.startswith(k) for w in d)) for k in kelimeler)


def olc(yaz, sesler: list[tuple[np.ndarray, str]], ornek_goster: int = 0,
        izle: list[str] | None = None, ciftler: list[tuple[str, str]] | None = None) -> tuple[float, float, int]:
    """ciftler verilirse (normalleştirilmiş doğru, tahmin) metinleri eklenir (jiwer ile çapraz kontrol için)."""
    hata = toplam = uydurma = 0
    sure = 0.0
    for k, (x, dogru) in enumerate(sesler):
        t = time.time()
        tahmin = yaz(x)
        sure += time.time() - t
        h, n = wer(normal(dogru), normal(tahmin))
        if ciftler is not None and normal(dogru):
            ciftler.append((" ".join(normal(dogru)), " ".join(normal(tahmin))))
        hata, toplam = hata + h, toplam + n
        if izle:
            u = uydurma_say(dogru, tahmin, izle)
            uydurma += u
            if u:
                print(f"    [uydurma ipucu kelimesi: {u}]", flush=True)
        if k < ornek_goster:
            print(f"    doğru : {dogru}\n    model : {tahmin}")
    return 100 * hata / max(1, toplam), sure / max(1, len(sesler)), uydurma


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modeller", nargs="+")
    ap.add_argument("--adet", type=int, default=150, help="Common Voice test örneği sayısı")
    ap.add_argument("--gercek", help="<ad>.wav/.flac + <ad>.txt klasörü (yalnız yerel)")
    ap.add_argument("--gercek-ad", default="gerçek", help="tabloda bu koşulun adı (ör. mediaspeech)")
    ap.add_argument("--gercek-adet", type=int, default=0, help="klasörden en çok kaç çift (0 = hepsi; sabit tohum)")
    ap.add_argument("--jiwer", action="store_true", help="WER'i jiwer ile de hesapla ve karşılaştır")
    ap.add_argument("--cihaz", default="auto", help="auto | cpu | cuda")
    ap.add_argument("--isin", type=int, default=5, help="Whisper beam (5 doğru, 1–2 hızlı)")
    ap.add_argument("--ornek", type=int, default=2, help="her koşulda kaç örnek metin yazdırılsın")
    ap.add_argument("--tohum", type=int, default=11)
    ap.add_argument("--gercek-telefon", nargs="+", choices=["kolay", "orta", "zor"], default=[],
                    help="--gercek seslerini telefon hattından geçirip (ses_uret.telefon_boz: G.711 8 kHz + gürültü; "
                         "zor: ayrıca arka konuşma, kırpılma, uğultu) ayrı koşul olarak da ölç. Hep aynı bozulma "
                         "(sabit tohum). Temizle farkı: kanalın payı")
    ap.add_argument("--gurultu-azalt", nargs="+", choices=["nr", "dfn"], default=[],
                    help="her koşulu bir de Whisper'dan önce gürültü azaltılmış olarak ölç (nr: noisereduce, "
                         "dfn: DeepFilterNet). Temiz seste zarar verip vermediği de görülür")
    ap.add_argument("--ipucu", help="alan kelimeleri ipucu (WHISPER_IPUCU ile aynı); her model bir de ipuçlu ölçülür")
    a = ap.parse_args()

    kosullar = test_sesleri(a.adet, a.tohum) if a.adet else {}
    if a.gercek:
        kosullar[a.gercek_ad] = gercek_sesler(Path(a.gercek), a.gercek_adet, a.tohum)
        for zorluk in a.gercek_telefon:
            kosullar[f"{a.gercek_ad}+tel-{zorluk}"] = telefonla(kosullar[a.gercek_ad], zorluk, a.tohum)
    for yontem in a.gurultu_azalt:
        for kosul in list(kosullar):
            if "+" in kosul and kosul.rsplit("+", 1)[1] in ("nr", "dfn"):
                continue
            print(f"gürültü azaltma ({yontem}): {kosul}", flush=True)
            try:
                kosullar[f"{kosul}+{yontem}"] = [(gurultu_azalt(x, yontem), m) for x, m in kosullar[kosul]]
            except ImportError as e:
                print(f"  {yontem} kurulu değil ({e}); atlandı. pip install "
                      f"{'noisereduce' if yontem == 'nr' else 'deepfilternet'}", flush=True)
                break
    sonuc: dict[str, dict[str, tuple[float, float]]] = {}
    izle = normal(a.ipucu.replace(",", " ")) if a.ipucu else None
    denemeler = [(ad, None) for ad in a.modeller] + ([(ad, a.ipucu) for ad in a.modeller if ad != "mihu"]
                                                     if a.ipucu else [])
    for ad_, ipucu in denemeler:
        ad = ad_ + (" +ipucu" if ipucu else "")
        print(f"\n=== {ad} ===", flush=True)
        try:
            yaz = tanimlayici(ad_, a.cihaz, a.isin, ipucu)
            s = {}
            for kosul, sesler in kosullar.items():
                print(f"  {kosul} ({len(sesler)} ses)", flush=True)
                ciftler: list[tuple[str, str]] | None = [] if a.jiwer else None
                s[kosul] = olc(yaz, sesler, 0 if a.gercek and kosul.startswith(a.gercek_ad) else a.ornek, izle, ciftler)
                ek = f" · uydurma ipucu kelimesi {s[kosul][2]}" if izle else ""
                print(f"    → WER %{s[kosul][0]:.1f} · {s[kosul][1]:.1f} sn/ses{ek}", flush=True)
                if ciftler:
                    import jiwer

                    j = 100 * jiwer.wer([d for d, _ in ciftler], [t for _, t in ciftler])
                    print(f"    → jiwer WER %{j:.1f} ({'aynı' if abs(j - s[kosul][0]) < 0.05 else 'FARKLI'})",
                          flush=True)
            sonuc[ad] = s
        except Exception as e:  # noqa: BLE001 — bir model bozuksa diğerlerinin sonucu kaybolmasın
            print(f"  HATA, bu model atlandı: {e}", flush=True)
    print("\nWER % (düşük = iyi) · sn/ses" + (" · [uydurma ipucu kelimesi]" if izle else ""))
    ust = "".join(f"{k:>18}" for k in kosullar)
    print(f"{'model':<34}{ust}")
    for ad, s in sonuc.items():
        print(f"{ad[-34:]:<34}" + "".join(f"{s[k][0]:>10.1f} ({s[k][1]:4.1f}s)" + (f" [{s[k][2]}]" if izle else "")
                                         for k in kosullar))


if __name__ == "__main__":
    main()
