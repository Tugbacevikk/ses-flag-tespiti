"""Whisper'ı Türkçe TELEFON sesine ince ayar (fine-tune): Common Voice Türkçe + telefon hattı bozması.

Neden: mihu STT gerçek çağrılarda (şive, gürültü, üst üste konuşma) çok bozuk metin veriyor; flag modeli de bu metinde
anlam arıyor. Whisper (MIT lisanslı, açık ağırlık) temiz Türkçede güçlü; telefon sesine alıştırırsak STT katmanı
iyileşir. Flag modeli yine bizim modelimiz.

Veri: Common Voice 17 Türkçe (düzeltilmiş sürüm, CC0) — https://huggingface.co/datasets/ysdede/commonvoice_17_tr_fixed
  Gerçek insan sesi; her örnek eğitim sırasında HER SEFERİNDE farklı bozulur (ses_uret.telefon_boz: G.711 8 kHz hat,
  gürültü, kırpılma, uğultu, arkada başka konuşma). mihu çıktıları KULLANILMAZ (mihu lisansı: çıktıları ses modeli
  eğitmek için kullanılamaz). Gerçek çağrı kayıtları da eğitime girmez (yalnız yerel ölçüm: whisper_olc.py).
  Ek gerçek ses: YODAS (--yodas-paket) ve ISSAI Turkish Speech Corpus (--issai-saat; dev/test bölümü ve CV
  doğrulama/test cümleleriyle aynı metinler alınmaz). MediaSpeech yalnız ölçümdür, eğitime KATILMAZ.

Yöntem: varsayılan LoRA (modelin küçük ek katmanlarını eğitir: az bellek, hızlı) → sonunda modele katılır (merge).
  4 GB ekran kartında (RTX 3050 Ti) large-v3-turbo + LoRA ancak --batch 1 ile sığar ve yavaştır;
  Kaggle/Colab'ın ücretsiz 16 GB ekran kartı önerilir (veri herkese açık, gizli bir şey yüklenmez).

    pip install peft av            # + requirements-egitim.txt
    pip uninstall -y torchao       # Kaggle: eski torchao (0.10) yeni peft'i ImportError ile durduruyor; LoRA'ya gerekmez
    python -u src/whisper_egit.py --adim 3000 --ct2
    # GERÇEK konuşma ekle (YODAS tr000, CC BY 3.0) ve whisper-tel'den devam et:
    python -u src/whisper_egit.py --model <birleşik whisper-tel> --yodas-paket 4 --adim 1500 --cikti modeller/whisper-tel2 --ct2
    # ISSAI Turkish Speech Corpus (218 sa gerçek ses, MIT) ekle, whisper-tel2'den devam et (arşiv akıştan okunur):
    python -u src/whisper_egit.py --issai-incele 40      # önce arşiv düzenine bak
    python -u src/whisper_egit.py --model <birleşik whisper-tel2> --issai-saat 60 --yodas-paket 4 --adim 2000 \
        --cikti modeller/whisper-tel3 --ct2
    # yerelde 4 GB:  --batch 1 --birikim 16
    # kesilirse aynı komut + --devam

DAMITMA (hız): kodlayıcının yarısını at, öğretmen whisper-tel'den öğret (işlemcide Whisper ~2 kat hızlı hedefi):
    python -u src/whisper_egit.py --model <whisper-tel> --ogretmen <whisper-tel> --ogrenci-katman 16 --yontem tam \
        --ogrenme-orani 3e-5 --optim adamw_bnb_8bit --batch 4 --birikim 4 --adim 1500 --cikti modeller/whisper-tel16 --ct2

Çıktı: modeller/whisper-tel (transformers) ve --ct2 ile modeller/whisper-tel-ct2 (faster-whisper ile kullanılır).
Ölçüm: python src/whisper_olc.py large-v3-turbo modeller/whisper-tel-ct2 mihu

FİRMA İÇİ (K-041): firmanın arayüzde kelimelerini düzelttiği çağrılarla, FİRMANIN SUNUCUSUNDA ince ayar. Ses ve metin
firmadan çıkmaz; ortak modele ya da repoya girmez:
    python src/whisper_firma_veri.py --cikti data/firma_stt          # düzeltilmiş kesitleri dışa aktar
    python -u src/whisper_egit.py --model <birleşik whisper-tel2> --yerel data/firma_stt --adim 800 \
        --cikti modeller/whisper-firma --ct2
    python src/whisper_olc.py modeller/whisper-tel2-ct2 modeller/whisper-firma-ct2 --adet 0 \
        --gercek data/firma_stt_olcum                                  # ayrılmış çağrılarla önce/sonra
"""
from __future__ import annotations

import argparse
import io
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from ses_uret import SR, ZORLUKLAR, telefon_boz, yeniden_ornekle  # noqa: E402

KOK = Path(__file__).parent.parent
CV_DEPO = "ysdede/commonvoice_17_tr_fixed"
CV_KLASOR = KOK / "data" / "whisper" / "cv"
LORA_HEDEF = ["q_proj", "k_proj", "v_proj", "out_proj", "fc1", "fc2"]


# ---------------------------------------------------------------- veri

def cv_indir(bolum: str, klasor: Path = CV_KLASOR) -> Path:
    """train | validation | test parquet dosyasını indirir (bir kez; sonra diskten)."""
    yol = klasor / "data" / f"{bolum}-00000-of-00001.parquet"
    if yol.exists():
        return yol
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download(CV_DEPO, f"data/{bolum}-00000-of-00001.parquet", repo_type="dataset",
                                local_dir=str(klasor)))


def ses_coz(veri: bytes) -> np.ndarray:
    """wav/flac/mp3 baytlarını 16 kHz mono float32'ye çevirir."""
    try:
        import soundfile as sf

        x, oran = sf.read(io.BytesIO(veri), dtype="float32", always_2d=True)
        x = x.mean(axis=1)
    except Exception:  # noqa: BLE001 — soundfile mp3 açamazsa PyAV (ffmpeg) ile
        import av

        parcalar = []
        donustur = av.AudioResampler(format="flt", layout="mono", rate=SR)
        with av.open(io.BytesIO(veri)) as kap:
            for kare in kap.decode(audio=0):
                parcalar += [k.to_ndarray().reshape(-1) for k in donustur.resample(kare)]
            parcalar += [k.to_ndarray().reshape(-1) for k in donustur.resample(None)]
        x, oran = (np.concatenate(parcalar) if parcalar else np.zeros(0, np.float32)), SR
    return yeniden_ornekle(x.astype(np.float32), int(oran), SR)


def cv_oku(yol: Path, en_cok_sn: float = 29.0, en_cok: int = 0) -> list[dict]:
    """[{ses: bayt, metin: str}] — oyu olumsuz, boş ya da Whisper'ın 30 sn penceresine sığmayanlar atılır."""
    import pyarrow.parquet as pq

    t = pq.read_table(yol)
    sutun = set(t.column_names)
    sesler = t.column("audio").to_pylist()
    metinler = t.column("transcription").to_pylist()
    sureler = t.column("duration").to_pylist() if "duration" in sutun else [None] * len(metinler)
    yukari = t.column("up_votes").to_pylist() if "up_votes" in sutun else [1] * len(metinler)
    asagi = t.column("down_votes").to_pylist() if "down_votes" in sutun else [0] * len(metinler)
    out = []
    for s, m, d, u, a in zip(sesler, metinler, sureler, yukari, asagi):
        m = (m or "").strip()
        if not m or not s or not s.get("bytes") or (a or 0) > (u or 0) or (d is not None and d > en_cok_sn):
            continue
        out.append({"ses": s["bytes"], "metin": m})
        if en_cok and len(out) >= en_cok:
            break
    return out


YODAS_DEPO = "espnet/yodas"


def yodas_metinleri(satirlar, dislanan_videolar: set[str], en_az_kelime: int = 3) -> dict[str, str]:
    """YODAS altyazı dosyası satırları ("<utt_id> <metin>") → {utt_id: metin}. Test videoları (utt_id'nin ilk 11
    karakteri = YouTube video kimliği) ve konuşma olmayan altyazılar (şarkı, etiket listesi) atılır."""
    out = {}
    for l in satirlar:
        p = l.strip().split(maxsplit=1)
        if len(p) != 2:
            continue
        utt, metin = p
        k = metin.lower()
        if utt[:11] in dislanan_videolar or "♪" in k or "[müzik]" in k or k.count(",") >= 6:
            continue
        if len(metin.split()) >= en_az_kelime:
            out[utt] = " ".join(metin.split())
    return out


DISLANAN_DOSYA = KOK / "degerlendirme" / "stt_gercek_videolar.txt"  # repoda: Kaggle'da bulunan.jsonl yok


def dislanan_videolar(yol: Path = KOK / "data" / "yodas" / "bulunan.jsonl",
                      liste: Path = DISLANAN_DOSYA) -> set[str]:
    """STT/flag testinde kullanılan YODAS videoları: eğitime girmez (aynı konuşmacı/kanal sızmasın).
    Yerelde bulunan.jsonl'dan, Kaggle'da repodaki video kimliği listesinden okunur (ikisi birleşir)."""
    import json

    out: set[str] = set()
    if yol.exists():
        out |= {json.loads(l).get("video", "") for l in yol.read_text(encoding="utf-8").splitlines() if l.strip()}
    if liste.exists():
        out |= {l.strip() for l in liste.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
    out.discard("")
    return out


def dislanan_yaz(liste: Path = DISLANAN_DOSYA) -> int:
    """bulunan.jsonl'daki video kimliklerini repodaki listeye yazar (yalnız 11 karakterlik YouTube kimliği)."""
    v = sorted(dislanan_videolar(liste=Path("/yok")))
    if not v:
        raise SystemExit("data/yodas/bulunan.jsonl bulunamadı ya da boş")
    liste.write_text("# STT/flag testinde kullanılan YODAS videoları (whisper_egit.py bunları eğitime almaz)\n"
                     + "\n".join(v) + "\n", encoding="utf-8")
    return len(v)


def yodas_oku(paket_sayisi: int, alt_kume: str = "tr000", en_cok_sn: float = 29.0, en_az_sn: float = 1.0,
              tohum: int = 7, dislanan: set[str] | None = None) -> list[dict]:
    """YODAS (CC BY 3.0; elle altyazılı tr000) gerçek konuşma kesitleri: [{ses: bayt, metin}] (cv_oku ile aynı biçim).
    Ses paketleri (~1 GB) akıştan okunur, diske yazılmaz. Paketler tohumla rastgele seçilir."""
    import io as _io
    import tarfile

    import requests
    import soundfile as sf
    from huggingface_hub import HfApi, hf_hub_download, hf_hub_url

    dislanan = dislanan if dislanan is not None else dislanan_videolar()
    paketler = sorted(Path(f).stem.removesuffix(".tar") for f in HfApi().list_repo_files(YODAS_DEPO, repo_type="dataset")
                      if f.startswith(f"data/{alt_kume}/audio/") and f.endswith(".tar.gz"))
    random.Random(tohum).shuffle(paketler)
    basliklar = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"} if os.getenv("HF_TOKEN") else {}
    out = []
    for paket in paketler[:paket_sayisi]:
        metinler = yodas_metinleri(open(hf_hub_download(YODAS_DEPO, f"data/{alt_kume}/text/{paket}.txt",
                                                        repo_type="dataset"), encoding="utf-8"), dislanan)
        url = hf_hub_url(YODAS_DEPO, f"data/{alt_kume}/audio/{paket}.tar.gz", repo_type="dataset")
        once = len(out)
        with requests.get(url, headers=basliklar, stream=True, timeout=60) as r:
            r.raise_for_status()
            with tarfile.open(fileobj=r.raw, mode="r|gz") as tar:
                for uye in tar:
                    utt = Path(uye.name).stem
                    if not uye.isfile() or utt not in metinler:
                        continue
                    veri = tar.extractfile(uye).read()
                    try:
                        bilgi = sf.info(_io.BytesIO(veri))
                        sure = bilgi.frames / bilgi.samplerate
                    except Exception:  # noqa: BLE001 — süresi okunamayan kesit atlanır
                        continue
                    if en_az_sn <= sure <= en_cok_sn:
                        out.append({"ses": veri, "metin": metinler[utt]})
        print(f"  YODAS {paket}: {len(out) - once} kesit", flush=True)
    return out


ISSAI_DEPO = "issai/Turkish_Speech_Corpus"
ISSAI_DOSYA = "ISSAI_TSC_218.tar.gz"
SES_UZANTI = (".wav", ".flac", ".mp3", ".ogg")


def metin_anahtari(metin: str) -> str:
    """Cümle karşılaştırması için: küçük harf, yalnız harf/rakam, tek boşluk (CV test sızıntısı denetimi)."""
    import re

    m = metin.replace("I", "ı").replace("İ", "i").lower()
    return " ".join(re.findall(r"\w+", m))


def issai_secilir(kok: str, oran: float, tohum: int) -> bool:
    """Kayıt kökünün özetine göre sabit seçim (her çalıştırmada aynı alt küme; arşiv sırasından bağımsız)."""
    import hashlib

    h = int(hashlib.md5(f"{tohum}:{kok}".encode()).hexdigest(), 16) % 10_000 / 10_000
    return h < oran


def issai_test_mi(yol: str) -> bool:
    """Arşivdeki dev/test bölümleri eğitime alınmaz (klasör adında test/dev/valid geçen yollar)."""
    parcalar = [p.lower() for p in Path(yol).parts[:-1]]
    return any(p.startswith(("test", "dev", "valid", "val_")) or p in ("val", "eval") for p in parcalar)


def issai_oku(saat: float, oran: float = 0.4, en_cok_sn: float = 29.0, en_az_sn: float = 1.0, tohum: int = 7,
              dislanan_metinler: set[str] | None = None, incele: int = 0) -> list[dict]:
    """ISSAI Turkish Speech Corpus (218 sa, MIT / CC BY 4.0) gerçek insan sesi: [{ses: bayt (FLAC), metin}].
    21 GB arşiv AKIŞTAN okunur, diske yazılmaz. Kayıtların sabit bir oranı (oran) aday olur; toplam süre saat'e
    ulaşınca durur. Arşivin dev/test klasörleri ve Common Voice doğrulama/test cümleleriyle aynı metinler atılır.
    incele > 0: yalnız ilk o kadar arşiv üyesinin adını yazdırır (arşiv düzenini görmek için) ve [] döndürür."""
    import io as _io
    import tarfile

    import requests
    import soundfile as sf
    from huggingface_hub import hf_hub_url

    dislanan_metinler = dislanan_metinler or set()
    basliklar = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"} if os.getenv("HF_TOKEN") else {}
    url = hf_hub_url(ISSAI_DEPO, ISSAI_DOSYA, repo_type="dataset")
    sesler: dict[str, bytes] = {}
    metinler: dict[str, str] = {}
    out: list[dict] = []
    toplam_sn = 0.0
    sayac = {"uye": 0, "test": 0, "sizinti": 0, "sure": 0, "bozuk": 0}

    def ekle(kok: str) -> bool:
        nonlocal toplam_sn
        metin = " ".join(metinler.pop(kok).split())
        veri = sesler.pop(kok)
        if not metin or metin_anahtari(metin) in dislanan_metinler:
            sayac["sizinti"] += bool(metin)
            return False
        try:
            x, sr = sf.read(_io.BytesIO(veri), dtype="int16", always_2d=True)
        except Exception:  # noqa: BLE001 — açılamayan ses atlanır
            sayac["bozuk"] += 1
            return False
        sure = len(x) / sr
        if not en_az_sn <= sure <= en_cok_sn:
            sayac["sure"] += 1
            return False
        b = _io.BytesIO()
        sf.write(b, x.mean(axis=1).astype("int16") if x.shape[1] > 1 else x[:, 0], sr, format="FLAC")
        out.append({"ses": b.getvalue(), "metin": metin})
        toplam_sn += sure
        return True

    with requests.get(url, headers=basliklar, stream=True, timeout=60) as r:
        r.raise_for_status()
        with tarfile.open(fileobj=r.raw, mode="r|gz") as tar:
            for uye in tar:
                sayac["uye"] += 1
                if incele:
                    print(f"  {'D' if uye.isdir() else 'F'} {uye.name} ({uye.size} B)", flush=True)
                    if sayac["uye"] >= incele:
                        return []
                    continue
                if not uye.isfile():
                    continue
                yol = Path(uye.name)
                uzanti, kok = yol.suffix.lower(), str(yol.with_suffix(""))  # klasör + ad: bölümler arası aynı ad karışmasın
                if uzanti not in SES_UZANTI + (".txt",):
                    continue
                if issai_test_mi(uye.name):
                    sayac["test"] += 1
                    continue
                if not issai_secilir(kok, oran, tohum):
                    continue
                veri = tar.extractfile(uye).read()
                if uzanti == ".txt":
                    metinler[kok] = veri.decode("utf-8", errors="replace").strip()
                else:
                    sesler[kok] = veri
                if kok in metinler and kok in sesler:
                    if ekle(kok) and len(out) % 2000 == 0:
                        print(f"  ISSAI: {len(out)} kesit, {toplam_sn / 3600:.1f} sa", flush=True)
                    if toplam_sn >= saat * 3600:
                        break
                elif not out and len(sesler) > 5000:  # sesin metni hiç gelmiyor: bellek dolmadan dur
                    raise SystemExit("ISSAI: 5000 ses okundu ama eşleşen <kök>.txt yok; arşiv düzeni farklı. "
                                     "Bakmak için: python src/whisper_egit.py --issai-incele 40")
    print(f"  ISSAI: {len(out)} kesit, {toplam_sn / 3600:.1f} sa · arşiv üyesi {sayac['uye']} · dev/test atlanan "
          f"{sayac['test']} · CV test/doğrulama ile aynı metin {sayac['sizinti']} · süre dışı {sayac['sure']} · "
          f"açılamayan {sayac['bozuk']} · eşsiz kalan ses {len(sesler)} / metin {len(metinler)}", flush=True)
    if not out:
        raise SystemExit("ISSAI'den kesit alınamadı: arşiv düzeni beklenenden farklı olabilir "
                         "(<kök>.wav/.flac + <kök>.txt). Düzeni görmek için: --issai-incele 40")
    return out


def yerel_oku(klasor: Path, tekrar: int = 1, en_cok_sn: float = 29.0) -> list[dict]:
    """Firmanın düzelttiği konuşma kesitleri (src/whisper_firma_veri.py çıktısı: <ad>.wav + <ad>.txt). Gerçek telefon
    sesi olduğu için yeniden bozulmaz. tekrar: az sayıda kesitin eğitimde ağırlığı (her kesit N kez)."""
    import soundfile as sf

    out = []
    for txt in sorted(Path(klasor).glob("*.txt")):
        wav = txt.with_suffix(".wav")
        metin = txt.read_text(encoding="utf-8").strip()
        if not wav.exists() or not metin:
            continue
        if sf.info(str(wav)).duration > en_cok_sn:
            continue
        out.append({"ses": wav.read_bytes(), "metin": metin, "bozma": False, "cagri": txt.stem.split("__")[0]})
    return out * max(1, tekrar)


def bozulmus_ses(ornekler: list[dict], i: int, r: random.Random, g: np.random.Generator,
                 temiz_orani: float, zorluk: str = "karisik") -> np.ndarray:
    """i. örneğin sesi; temiz_orani kadarı bozulmadan, kalanı telefon hattından geçmiş gibi."""
    x = ses_coz(ornekler[i]["ses"])
    if ornekler[i].get("bozma") is False or r.random() < temiz_orani:  # firmanın gerçek telefon sesi zaten bozuk
        return x
    z = zorluk if zorluk in ZORLUKLAR else r.choices(ZORLUKLAR, weights=(0.2, 0.4, 0.4))[0]

    def arka() -> np.ndarray:
        return ses_coz(ornekler[r.randrange(len(ornekler))]["ses"])

    return telefon_boz(x, z, r, g, diger=arka if len(ornekler) > 1 else None)


class TelefonVeri:
    """torch Dataset gibi: eğitimde her çağrıda yeni bozulma; sabit=True (doğrulama) her seferinde aynı bozulma."""

    def __init__(self, ornekler: list[dict], islemci, temiz_orani: float = 0.15, sabit: bool = False, tohum: int = 7):
        self.o, self.p, self.temiz, self.sabit, self.tohum = ornekler, islemci, temiz_orani, sabit, tohum
        self._r = random.Random(tohum)
        self._g = np.random.default_rng(tohum)

    def __len__(self) -> int:
        return len(self.o)

    def __getitem__(self, i: int) -> dict:
        if self.sabit:
            r, g = random.Random(self.tohum * 1_000_003 + i), np.random.default_rng(self.tohum * 1_000_003 + i)
        else:
            r, g = self._r, self._g
        x = bozulmus_ses(self.o, i, r, g, self.temiz)
        oz = self.p.feature_extractor(x, sampling_rate=SR).input_features[0]
        return {"input_features": oz, "labels": self.p.tokenizer(self.o[i]["metin"]).input_ids}


def topla(ornekler: list[dict], baslangic_id: int) -> dict:
    """Toplu (batch) yapar: etiketleri -100 ile doldurur; hepsi başlangıç belirteciyle başlıyorsa onu atar
    (model kendisi ekler)."""
    import torch

    oz = torch.tensor(np.stack([np.asarray(o["input_features"], dtype=np.float32) for o in ornekler]))
    uzun = max(len(o["labels"]) for o in ornekler)
    et = torch.full((len(ornekler), uzun), -100, dtype=torch.long)
    for k, o in enumerate(ornekler):
        et[k, : len(o["labels"])] = torch.tensor(o["labels"], dtype=torch.long)
    if len(ornekler) and bool((et[:, 0] == baslangic_id).all()):
        et = et[:, 1:]
    return {"input_features": oz, "labels": et}


# ---------------------------------------------------------------- model

def encoder_buda(model, katman: int) -> list[int]:
    """Kodlayıcıdan (encoder: işlemcideki sürenin çoğu) eşit aralıklı `katman` tanesini bırakır; ilk ve son
    katman korunur. Whisper'ın kod çözücüsü (decoder) turbo'da zaten 4 katman. Bırakılan katman numaraları döner."""
    import numpy as np
    import torch.nn as nn

    hepsi = model.model.encoder.layers
    if not katman or katman >= len(hepsi):
        return list(range(len(hepsi)))
    secilen = sorted({int(round(x)) for x in np.linspace(0, len(hepsi) - 1, katman)})
    model.model.encoder.layers = nn.ModuleList([hepsi[i] for i in secilen])
    model.config.encoder_layers = len(secilen)
    return secilen


def kd_kaybi(ogrenci_logits, ogretmen_logits, etiketler, sicaklik: float = 2.0):
    """Damıtma kaybı: öğretmenin yumuşak dağılımına (sıcaklık) KL; yalnız etiketli konumlar. ×sıcaklık²."""
    import torch.nn.functional as F

    maske = etiketler != -100
    if not maske.any():
        return ogrenci_logits.sum() * 0.0
    v = min(ogrenci_logits.shape[-1], ogretmen_logits.shape[-1])
    s = ogrenci_logits[..., :v][maske].float() / sicaklik
    t = ogretmen_logits[..., :v][maske].float() / sicaklik
    return F.kl_div(F.log_softmax(s, -1), F.log_softmax(t, -1), log_target=True, reduction="batchmean") * sicaklik ** 2


def model_hazirla(model_adi: str, yontem: str, lora_r: int, cuda: bool, katman: int = 0):
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    islemci = WhisperProcessor.from_pretrained(model_adi)
    islemci.tokenizer.set_prefix_tokens(language="turkish", task="transcribe")
    tur = torch.float16 if (cuda and yontem == "lora") else torch.float32  # LoRA'da donuk ağırlıklar yarım duyarlık
    try:
        model = WhisperForConditionalGeneration.from_pretrained(model_adi, dtype=tur)
    except TypeError:  # eski transformers (Kaggle/Colab'da önceden kurulu olabilir)
        model = WhisperForConditionalGeneration.from_pretrained(model_adi, torch_dtype=tur)
    if katman:
        print(f"kodlayıcı budandı: {len(encoder_buda(model, katman))} katman kaldı", flush=True)
    model.config.forced_decoder_ids = None
    model.config.use_cache = False
    model.generation_config.language = "turkish"
    model.generation_config.task = "transcribe"
    model.generation_config.forced_decoder_ids = None
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    if yontem == "lora":
        from peft import LoraConfig, get_peft_model

        model = get_peft_model(model, LoraConfig(r=lora_r, lora_alpha=2 * lora_r, lora_dropout=0.05,
                                                 target_modules=LORA_HEDEF, bias="none"))
        for p in model.parameters():  # eğitilen LoRA ağırlıkları tam duyarlıkta kalsın (fp16 AMP ile uyum)
            if p.requires_grad:
                p.data = p.data.float()
        model.print_trainable_parameters()
    return model, islemci


def kaydet(model, islemci, cikti: Path, yontem: str, ct2: bool) -> None:
    import torch

    if yontem == "lora":
        model = model.merge_and_unload()
    model = model.to(torch.float16)
    model.config.use_cache = True
    cikti.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(cikti))
    islemci.save_pretrained(str(cikti))
    print(f"kaydedildi → {cikti}")
    if ct2:
        ct2_cevir(cikti)


def ct2_cevir(klasor: Path, nicem: str = "int8_float16") -> Path:
    """faster-whisper'ın okuduğu CTranslate2 biçimine çevirir (backend ve whisper_olc bunu kullanır)."""
    from ctranslate2.converters import TransformersConverter

    hedef = klasor.parent / (klasor.name + "-ct2")
    kopya = [f for f in ("tokenizer.json", "preprocessor_config.json") if (klasor / f).exists()]
    TransformersConverter(str(klasor), copy_files=kopya).convert(str(hedef), quantization=nicem, force=True)
    if not (hedef / "preprocessor_config.json").exists():  # yoksa faster-whisper 80 mel sanar (turbo 128 ister)
        from transformers import WhisperFeatureExtractor

        WhisperFeatureExtractor.from_pretrained(str(klasor)).save_pretrained(str(hedef))
    print(f"CTranslate2 → {hedef}")
    return hedef


# ---------------------------------------------------------------- ana

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="openai/whisper-large-v3-turbo")
    ap.add_argument("--cikti", default="modeller/whisper-tel")
    ap.add_argument("--yontem", choices=["lora", "tam"], default="lora",
                    help="tam: bütün ağırlıklar (yalnız küçük modeller, ör. openai/whisper-small)")
    ap.add_argument("--lora-r", type=int, default=32)
    ap.add_argument("--adim", type=int, default=3000)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--birikim", type=int, default=2, help="gradyan biriktirme: etkin batch = batch × birikim")
    ap.add_argument("--ogrenme-orani", type=float, default=None, help="varsayılan: LoRA 1e-4, tam 1e-5")
    ap.add_argument("--temiz-orani", type=float, default=0.15, help="bozulmadan verilen örnek payı")
    ap.add_argument("--en-cok-ornek", type=int, default=0, help="deneme için eğitim örneği sınırı (0 = hepsi)")
    ap.add_argument("--dogrulama-adet", type=int, default=400)
    ap.add_argument("--kontrol", type=int, default=500, help="kaç adımda bir doğrulama kaybı + ara kayıt")
    ap.add_argument("--isci", type=int, default=2, help="veri hazırlayan işlem sayısı (Windows'ta 0 daha güvenli)")
    ap.add_argument("--devam", action="store_true", help="son ara kayıttan sürdür")
    ap.add_argument("--ct2", action="store_true", help="sonunda faster-whisper biçimine de çevir")
    ap.add_argument("--ogrenci-katman", type=int, default=0,
                    help="DAMITMA/HIZ: kodlayıcıda bırakılacak katman (turbo 32 → 16 ≈ 2 kat hızlı kodlayıcı); 0 = hepsi")
    ap.add_argument("--ogretmen", help="DAMITMA: öğretmen modelin (ör. birleşik whisper-tel) klasörü; verilirse kayıp = "
                                       "(1-a)·doğru metin + a·öğretmenin yumuşak dağılımı")
    ap.add_argument("--kd-agirlik", type=float, default=0.5)
    ap.add_argument("--kd-sicaklik", type=float, default=2.0)
    ap.add_argument("--optim", default="adamw_torch", help="bellek azsa: adamw_bnb_8bit (bitsandbytes)")
    ap.add_argument("--yodas-paket", type=int, default=0,
                    help="GERÇEK konuşma: YODAS tr000'dan bu kadar ses paketi (~1 GB, birkaç bin kesit) ekle; 0 = yok")
    ap.add_argument("--issai-saat", type=float, default=0,
                    help="ISSAI Turkish Speech Corpus'tan eklenecek gerçek konuşma (saat; 0 = yok). Akıştan okunur")
    ap.add_argument("--issai-oran", type=float, default=0.4,
                    help="ISSAI kayıtlarının aday olan payı (sabit, kök adına göre); saat dolunca durur")
    ap.add_argument("--issai-incele", type=int, default=0, help="ISSAI arşivinin ilk N üyesinin adını yazdır ve çık")
    ap.add_argument("--yerel", help="FİRMA İÇİ: düzeltilmiş çağrı kesitleri klasörü (src/whisper_firma_veri.py; "
                                    "<ad>.wav + <ad>.txt). Bu veri firmadan çıkmaz; eğitim firmanın sunucusunda yapılır")
    ap.add_argument("--yerel-tekrar", type=int, default=3, help="firma kesitlerinin eğitimde kaç kez tekrarlanacağı")
    ap.add_argument("--yerel-dogrulama", type=float, default=0.1,
                    help="firma kesitlerinin bu oranı eğitime girmez, doğrulamada kullanılır (çağrıya göre bölünür)")
    ap.add_argument("--tohum", type=int, default=7)
    ap.add_argument("--dislanan-yaz", action="store_true",
                    help="test videolarının kimliklerini degerlendirme/stt_gercek_videolar.txt'ye yaz ve çık")
    a = ap.parse_args()
    if a.dislanan_yaz:
        print(f"{dislanan_yaz()} video → {DISLANAN_DOSYA}")
        return
    if a.issai_incele:
        issai_oku(0, incele=a.issai_incele)
        return
    if a.yodas_paket and not dislanan_videolar():
        raise SystemExit("YODAS eğitimi için test videoları listesi yok (degerlendirme/stt_gercek_videolar.txt): "
                         "test videoları eğitime sızar. Yerelde: python src/whisper_egit.py --dislanan-yaz")

    # Kaggle "T4 x2": iki kart görünce Trainer DataParallel kurar; autocast kopya iş parçacıklarına geçmez ve fp16
    # LoRA ağırlıkları float girişle çakışır ("Input type (float) and bias type (c10::Half)"). Tek kart kullan.
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
    import torch
    from transformers import Trainer, TrainingArguments

    cuda = torch.cuda.is_available()
    print(f"cihaz: {'cuda — ' + torch.cuda.get_device_name(0) if cuda else 'cpu (çok yavaş olur)'}", flush=True)
    egitim = cv_oku(cv_indir("train"), en_cok=a.en_cok_ornek)
    if a.yodas_paket:
        yodas = yodas_oku(a.yodas_paket, tohum=a.tohum)
        print(f"YODAS gerçek konuşma: {len(yodas)} kesit (test videoları dışlandı)", flush=True)
        egitim += yodas
    dogrulama = cv_oku(cv_indir("validation"), en_cok=a.dogrulama_adet)
    if a.issai_saat:
        # CV doğrulama/test cümleleri ISSAI'de de geçebilir: aynı metinli kayıtlar eğitime alınmaz (ölçüm sızmasın)
        dislanan = {metin_anahtari(o["metin"]) for b in ("validation", "test") for o in cv_oku(cv_indir(b))}
        issai = issai_oku(a.issai_saat, a.issai_oran, tohum=a.tohum, dislanan_metinler=dislanan)
        print(f"ISSAI gerçek konuşma: {len(issai)} kesit (dev/test ve CV test cümleleri dışlandı)", flush=True)
        egitim += issai
    if a.yerel:
        # çağrıya göre bölünür (aynı çağrının kesitleri hem eğitimde hem doğrulamada olmasın): ad "<çağrı>__<sıra>"
        kesitler = yerel_oku(Path(a.yerel), tekrar=1)
        cagrilar = sorted({k["cagri"] for k in kesitler})
        rnd = random.Random(a.tohum)
        ayrilan = set(rnd.sample(cagrilar, max(1, int(len(cagrilar) * a.yerel_dogrulama)))) if len(cagrilar) > 1 else set()
        yerel_eg = [k for k in kesitler if k["cagri"] not in ayrilan]
        yerel_dg = [k for k in kesitler if k["cagri"] in ayrilan]
        egitim += yerel_eg * max(1, a.yerel_tekrar)
        dogrulama += yerel_dg
        print(f"firma kesitleri: {len(yerel_eg)} eğitim (×{a.yerel_tekrar}) · {len(yerel_dg)} doğrulama "
              f"({len(cagrilar)} çağrı)", flush=True)
    print(f"eğitim {len(egitim)} · doğrulama {len(dogrulama)} örnek", flush=True)

    model, islemci = model_hazirla(a.model, a.yontem, a.lora_r, cuda, katman=a.ogrenci_katman)
    ogretmen = None
    if a.ogretmen:
        from transformers import WhisperForConditionalGeneration

        ogretmen = WhisperForConditionalGeneration.from_pretrained(
            a.ogretmen, **({"dtype": torch.float16} if cuda else {})).eval()
        ogretmen.requires_grad_(False)
        if cuda:
            ogretmen.to("cuda")
        print(f"öğretmen: {a.ogretmen} · kd ağırlığı {a.kd_agirlik} · sıcaklık {a.kd_sicaklik}", flush=True)
    baslangic = model.config.decoder_start_token_id
    cikti = KOK / a.cikti if not Path(a.cikti).is_absolute() else Path(a.cikti)
    lr = a.ogrenme_orani or (1e-4 if a.yontem == "lora" else 1e-5)
    args = TrainingArguments(
        output_dir=str(cikti) + "-ara", per_device_train_batch_size=a.batch, per_device_eval_batch_size=a.batch,
        gradient_accumulation_steps=a.birikim, learning_rate=lr, warmup_steps=min(300, a.adim // 10),
        max_steps=a.adim, fp16=cuda, logging_steps=25, eval_strategy="steps", eval_steps=a.kontrol,
        save_steps=a.kontrol, save_total_limit=2, remove_unused_columns=False, label_names=["labels"],
        dataloader_num_workers=a.isci, report_to=[], seed=a.tohum, lr_scheduler_type="linear", optim=a.optim,
    )

    # LoRA'da donuk ağırlıklar fp16: girişi de fp16 ver (yeni transformers/accelerate sürümlerinde autocast her yerde
    # devreye girmeyebiliyor → "Input type (float) and bias type (c10::Half)"). peft LoRA katmanında türü kendisi çevirir.
    giris_turu = torch.float16 if (cuda and a.yontem == "lora") else None

    class DamitmaTrainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, **kw):
            if giris_turu is not None:
                inputs["input_features"] = inputs["input_features"].to(giris_turu)
            cikti = model(**inputs)
            kayip = cikti.loss
            if ogretmen is not None and model.training:
                import torch as _t

                with _t.no_grad():
                    t_logits = ogretmen(input_features=inputs["input_features"].to(ogretmen.dtype),
                                        labels=inputs["labels"]).logits
                kayip = (1 - a.kd_agirlik) * kayip + a.kd_agirlik * kd_kaybi(
                    cikti.logits, t_logits, inputs["labels"], a.kd_sicaklik)
            return (kayip, cikti) if return_outputs else kayip

    trainer = DamitmaTrainer(
        model=model, args=args,
        train_dataset=TelefonVeri(egitim, islemci, a.temiz_orani, tohum=a.tohum),
        eval_dataset=TelefonVeri(dogrulama, islemci, 0.0, sabit=True, tohum=a.tohum),
        data_collator=lambda b: topla(b, baslangic),
    )
    trainer.train(resume_from_checkpoint=True if a.devam else None)
    print(trainer.evaluate())
    kaydet(trainer.model, islemci, cikti, a.yontem, a.ct2)


if __name__ == "__main__":
    main()
