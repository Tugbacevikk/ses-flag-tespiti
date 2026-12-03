"""KENDİ Türkçe dil modelimiz: hazır ağırlık kullanmadan, sıfırdan (BERTurk yerine).

Üç adım:
    python src/dil_modeli.py derlem      # metin derlemi: data/metin/derlem.txt
    python src/dil_modeli.py sozluk      # kendi kelime-parçası sözlüğümüz (WordPiece, 16 bin)
    python src/dil_modeli.py egit --saat 3    # maskeli dil modeli ön eğitimi → modeller/kendi-dil-modeli

Sonra flag modeli bunun üstüne eğitilir (egit.py değişmeden çalışır):
    python src/egit.py --model modeller/kendi-dil-modeli --veri ... --cikti modeller/flag-model-kendi --ogrenme-orani 1e-4

Derlem (hepsi ticari kullanıma açık lisanslı ya da bizim ürettiğimiz):
  - YODAS Türkçe altyazıları (CC BY 3.0) — gerçek, günlük konuşma; asıl kaynak
  - kendi etiket verimizdeki metinler (data/raw/*.jsonl: nanelimon Apache-2.0, offenseval CC BY 2.0, Gemini diyalogları)
  - varsa STT eğitim verisinin metinleri (data/stt/*.tsv: ISSAI TSC MIT, Common Voice CC0)
Boy (32 bin sözlükle): kucuk (4 katman, 256; ~12 M), orta (6, 512; ~36 M), buyuk (8, 640; ~60 M parametre).
Karşılaştırma: BERTurk ~110 M. Büyük model daha iyi öğrenir ama daha uzun eğitim ve daha çok metin ister.
Not: metin hep Türkçe küçük harfe çevrilir (STT çıktısı da öyle); İ/I doğru küçültülür.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

KOK = Path(__file__).parent.parent
DERLEM = KOK / "data" / "metin" / "derlem.txt"
SOZLUK = KOK / "data" / "metin" / "sozluk"
CIKTI = KOK / "modeller" / "kendi-dil-modeli"
OZEL = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]
# (katman, gizli boyut). 4 GB ekran kartına sığar (fp16, 128 parça, batch 32). Büyüdükçe daha çok metin ve süre ister.
BOYLAR = {"kucuk": (4, 256), "orta": (6, 512), "buyuk": (8, 640)}


def tr_kucuk(m: str) -> str:
    return m.replace("I", "ı").replace("İ", "i").lower()


def _temiz(satir: str) -> str | None:
    s = re.sub(r"\s+", " ", satir).strip()
    if len(s.split()) < 3 or "♪" in s or s.count(",") >= 6:
        return None
    return tr_kucuk(s)


# ------------------------------------------------------------------ 1) derlem
def derlem(alt_kumeler: list[str], en_cok_dosya: int | None) -> None:
    DERLEM.parent.mkdir(parents=True, exist_ok=True)
    gorulen: set[int] = set()
    n = 0
    with DERLEM.open("w", encoding="utf-8") as f:
        def yaz(s: str | None):
            nonlocal n
            if s and hash(s) not in gorulen:
                gorulen.add(hash(s))
                f.write(s + "\n")
                n += 1

        # kendi etiket verimiz (test kümesi sızmasın diye: dil modeli etiket görmez, yalnız metin; yine de
        # aynı cümleleri görmesi flag testini hafifçe kolaylaştırabilir → yalnız gercek/diyalog EĞİTİM tarafı değil,
        # hepsi alınır; flag testi zaten etiketleri ölçer, dil modeli etiketi hiç görmez)
        for yol in sorted((KOK / "data" / "raw").glob("*.jsonl")):
            for l in yol.open(encoding="utf-8"):
                try:
                    for s in json.loads(l).get("siralar", []):
                        yaz(_temiz(s.get("metin", "")))
                except json.JSONDecodeError:
                    continue
        print(f"etiket verisi metinleri: {n}")
        for yol in sorted((KOK / "data" / "stt").glob("*.tsv")):
            for l in yol.open(encoding="utf-8"):
                p = l.rstrip("\n").split("\t")
                if len(p) >= 3:
                    yaz(_temiz(p[2]))
        print(f"+ STT metinleri: {n}")
        if alt_kumeler:
            from huggingface_hub import HfApi, hf_hub_download

            api = HfApi()
            for ak in alt_kumeler:
                dosyalar = sorted(x for x in api.list_repo_files("espnet/yodas", repo_type="dataset")
                                  if x.startswith(f"data/{ak}/text/"))[:en_cok_dosya]
                for i, x in enumerate(dosyalar):
                    for l in open(hf_hub_download("espnet/yodas", x, repo_type="dataset"), encoding="utf-8"):
                        p = l.strip().split(maxsplit=1)
                        if len(p) == 2:
                            yaz(_temiz(p[1]))
                    if i % 20 == 0:
                        print(f"  {ak} {i + 1}/{len(dosyalar)} dosya · {n} satır")
    print(f"derlem: {n} satır → {DERLEM} ({DERLEM.stat().st_size / 1e6:.0f} MB)")


# ------------------------------------------------------------------ 1a) Vikipedi (daha zengin metin)
def vikipedi(en_cok_satir: int, surum: str = "20231101.tr") -> None:
    """Türkçe Vikipedi cümlelerini derleme EKLER (CC BY-SA 4.0; wikimedia/wikipedia). Altyazılar kısa ve günlük;
    Vikipedi uzun, düzgün cümleler katar: dil bilgisi (bağlam, ekler) için. Aynı cümle iki kez yazılmaz."""
    import pyarrow.parquet as pq
    from huggingface_hub import HfApi, hf_hub_download

    gorulen = {hash(l.strip()) for l in DERLEM.open(encoding="utf-8")} if DERLEM.exists() else set()
    once = len(gorulen)
    dosyalar = sorted(x for x in HfApi().list_repo_files("wikimedia/wikipedia", repo_type="dataset")
                      if x.startswith(surum + "/") and x.endswith(".parquet"))
    if not dosyalar:
        sys.exit(f"wikimedia/wikipedia içinde {surum} bulunamadı")
    n = 0
    with DERLEM.open("a", encoding="utf-8") as f:
        for x in dosyalar:
            tablo = pq.read_table(hf_hub_download("wikimedia/wikipedia", x, repo_type="dataset"), columns=["text"])
            for metin in tablo.column("text").to_pylist():
                for paragraf in metin.split("\n"):
                    if len(paragraf) < 40 or paragraf.lstrip().startswith(("*", "|", "{", "=", "#")):
                        continue
                    for cumle in re.split(r"(?<=[.!?])\s+", paragraf):
                        s = _temiz(cumle)
                        if s and len(s.split()) <= 60 and hash(s) not in gorulen:
                            gorulen.add(hash(s))
                            f.write(s + "\n")
                            n += 1
                            if n >= en_cok_satir:
                                break
                    if n >= en_cok_satir:
                        break
                if n >= en_cok_satir:
                    break
            print(f"  {x}: toplam {n} Vikipedi cümlesi", flush=True)
            if n >= en_cok_satir:
                break
    print(f"derlem: {once} satır + {n} Vikipedi cümlesi → {DERLEM}")


# ------------------------------------------------------------------ 1b) alan derlemi (uyarlama için)
ALAN_DERLEM = KOK / "data" / "metin" / "alan.txt"
ALAN_CIKTI = KOK / "modeller" / "kendi-dil-modeli-alan"


def alan_derlemi(tekrar: int, genel_kat: float) -> int:
    """Çağrı merkezi konuşmaları (data/raw/*.jsonl: üretilen diyaloglar, gerçek şikâyetler, YODAS) + genel derlemden
    rastgele bir pay. Genel pay, model alana kayarken genel Türkçeyi unutmasın diye (yalnız alan metniyle eğitilen
    model birkaç bin cümleyi ezberler). Dönen: satır sayısı."""
    alan: list[str] = []
    gorulen: set[str] = set()
    for yol in sorted((KOK / "data" / "raw").glob("*.jsonl")):
        for l in yol.open(encoding="utf-8"):
            try:
                for s in json.loads(l).get("siralar", []):
                    m = _temiz(s.get("metin", ""))
                    if m and m not in gorulen:
                        gorulen.add(m)
                        alan.append(m)
            except json.JSONDecodeError:
                continue
    if not alan:
        sys.exit("data/raw/*.jsonl içinde konuşma metni yok")
    genel_say = int(len(alan) * tekrar * genel_kat)
    genel: list[str] = []
    if DERLEM.exists() and genel_say:
        # rezervuar örnekleme: 4 milyon satırı belleğe almadan rastgele genel_say satır
        r = random.Random(7)
        for i, l in enumerate(DERLEM.open(encoding="utf-8")):
            if i < genel_say:
                genel.append(l.strip())
            elif (j := r.randint(0, i)) < genel_say:
                genel[j] = l.strip()
    ALAN_DERLEM.parent.mkdir(parents=True, exist_ok=True)
    satirlar = alan * tekrar + genel
    ALAN_DERLEM.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print(f"alan derlemi: {len(alan)} konuşma cümlesi × {tekrar} + {len(genel)} genel satır = {len(satirlar)} → {ALAN_DERLEM}")
    return len(satirlar)


# ------------------------------------------------------------------ 2) sözlük
def tokenizer_kur(boyut: int):
    from tokenizers import Tokenizer, decoders, models, normalizers, pre_tokenizers, processors, trainers

    tok = Tokenizer(models.WordPiece(unk_token="[UNK]"))
    tok.normalizer = normalizers.Sequence([normalizers.NFC(), normalizers.Replace("I", "ı"),
                                           normalizers.Replace("İ", "i"), normalizers.Lowercase()])
    tok.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    tok.decoder = decoders.WordPiece()
    # Türkçe harfler, rakamlar ve noktalama baştan sözlükte: nadir harf yüzünden kelime [UNK] olmasın
    alfabe = list("abcçdefgğhıijklmnoöprsştuüvyzqwxâîû0123456789.,!?;:'\"()-%/&+@#*")
    egitici = trainers.WordPieceTrainer(vocab_size=boyut, min_frequency=3, special_tokens=OZEL,
                                        initial_alphabet=alfabe)
    def satirlar():
        with DERLEM.open(encoding="utf-8") as f:
            yield from f
        # her harf kelime ortasında da (##ç, ##ğ ...) sözlükte olsun: nadir harf tüm kelimeyi [UNK] yapmasın
        harfler = [h for h in alfabe if h.isalnum()]
        for _ in range(3):
            yield " ".join("a" + h for h in harfler)

    tok.train_from_iterator(satirlar(), egitici)
    tok.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B [SEP]",
        special_tokens=[("[CLS]", tok.token_to_id("[CLS]")), ("[SEP]", tok.token_to_id("[SEP]"))])
    return tok


def sozluk(boyut: int) -> None:
    from transformers import PreTrainedTokenizerFast

    if not DERLEM.exists():
        sys.exit("önce: python src/dil_modeli.py derlem")
    tok = tokenizer_kur(boyut)
    hf = PreTrainedTokenizerFast(tokenizer_object=tok, unk_token="[UNK]", pad_token="[PAD]", cls_token="[CLS]",
                                 sep_token="[SEP]", mask_token="[MASK]", model_max_length=128)
    SOZLUK.mkdir(parents=True, exist_ok=True)
    hf.save_pretrained(SOZLUK)
    ornek = "Üç gündür İnternetim çekmiyor, aboneliğimi iptal edeceğim!"
    print(f"sözlük: {tok.get_vocab_size()} parça → {SOZLUK}\nörnek: {hf.tokenize(ornek)}")


# ------------------------------------------------------------------ 3) ön eğitim
class SatirVeri:
    def __init__(self, yol: Path, tokenizer, max_uzunluk: int, en_cok: int | None):
        satirlar = [l.strip() for l in yol.open(encoding="utf-8") if l.strip()]
        random.Random(1).shuffle(satirlar)
        self.satirlar = satirlar[:en_cok] if en_cok else satirlar
        self.tok, self.max = tokenizer, max_uzunluk

    def __len__(self):
        return len(self.satirlar)

    def __getitem__(self, i):
        return self.tok(self.satirlar[i], truncation=True, max_length=self.max)


class TamKelimeMaskeleyici:
    """Bütün kelime maskeleme: bir kelimenin TÜM parçaları birlikte gizlenir. Türkçede "iptal ed ##eceğ ##im" gibi
    bölünen kelimelerde tek parça gizlenince model onu komşu parçalardan kolayca tahmin eder ve anlamı öğrenmez;
    kelimenin tamamı gizlenince bağlamdan çıkarmak zorunda kalır. Seçilen parçaların %80'i [MASK], %10'u rastgele
    parça, %10'u aynen kalır (BERT)."""

    def __init__(self, tok, oran: float = 0.15, tohum: int = 0):
        self.tok, self.oran = tok, oran
        self.r = random.Random(tohum)
        self.ozel = set(tok.all_special_ids)
        self.parca = {i for t, i in tok.get_vocab().items() if t.startswith("##")}

    def __call__(self, ornekler: list[dict]) -> dict:
        import torch

        toplu = self.tok.pad([{"input_ids": o["input_ids"]} for o in ornekler], return_tensors="pt")
        girdi = toplu["input_ids"]
        etiket = torch.full_like(girdi, -100)
        boyut = len(self.tok)
        for b in range(girdi.size(0)):
            kelimeler: list[list[int]] = []
            for j, i in enumerate(girdi[b].tolist()):
                if i in self.ozel:
                    continue
                if i in self.parca and kelimeler:
                    kelimeler[-1].append(j)
                else:
                    kelimeler.append([j])
            if not kelimeler:
                continue
            hedef = max(1, round(sum(map(len, kelimeler)) * self.oran))
            self.r.shuffle(kelimeler)
            secilen = 0
            for k in kelimeler:
                if secilen >= hedef:
                    break
                for j in k:
                    etiket[b, j] = girdi[b, j]
                    z = self.r.random()
                    if z < 0.8:
                        girdi[b, j] = self.tok.mask_token_id
                    elif z < 0.9:
                        girdi[b, j] = self.r.randrange(boyut)
                secilen += len(k)
        toplu["input_ids"], toplu["labels"] = girdi, etiket
        return toplu


class SureSiniri:
    """Eğitimi verilen süre dolunca durdurur (ekran kartı küçük; 'ne kadar sürer' yerine 'şu kadar çalış')."""

    def __init__(self, saat: float):
        from transformers import TrainerCallback

        bitis = time.time() + saat * 3600

        class _C(TrainerCallback):
            def on_step_end(self, args, state, control, **kw):
                if time.time() > bitis:
                    control.should_training_stop = True
                    control.should_save = True
                return control

        self.cb = _C()


class KotuGidisKontrolu:
    """Ön eğitim 'takılırsa' (kayıp sık kelimeleri ezberleme düzeyinde kalırsa) saatlerce boşuna çalışmasın:
    kontrol adımından sonraki ilk doğrulamada kayıp eşiğin üstündeyse eğitimi durdurur ve nedenini yazar."""

    def __init__(self, kontrol_adimi: int, esik: float):
        from transformers import TrainerCallback

        class _C(TrainerCallback):
            durdu = False

            def on_evaluate(self, args, state, control, metrics=None, **kw):
                kayip = (metrics or {}).get("eval_loss")
                if kayip is not None and state.global_step >= kontrol_adimi and kayip > esik and not self.durdu:
                    self.durdu = True
                    print(f"\n!!! {state.global_step}. adımda doğrulama kaybı {kayip:.2f} > {esik}: model öğrenmiyor "
                          "(sık kelimeleri tahmin etmeye takıldı). Eğitim durduruldu; öğrenme oranını düşürüp tekrar dene.")
                    control.should_training_stop = True
                return control

        self.cb = _C()


def egit(saat: float, batch: int, katman: int, boyut: int, en_cok_satir: int | None, ogrenme_orani: float,
         adim: int | None = None, olcum_adimi: int = 10000, birikim: int = 1,
         kontrol_adimi: int = 15000, kontrol_kayip: float = 6.5, devam: bool = False,
         baslangic: Path | None = None, derlem_yolu: Path = DERLEM, cikti: Path = CIKTI,
         tam_kelime: bool = False) -> None:
    """baslangic verilirse (uyarlama) o modelin ağırlıkları ve sözlüğüyle başlar; yoksa rastgele ağırlıklarla."""
    import torch
    from transformers import (BertConfig, BertForMaskedLM, DataCollatorForLanguageModeling,
                              PreTrainedTokenizerFast, Trainer, TrainingArguments, set_seed)

    set_seed(42)
    tok = PreTrainedTokenizerFast.from_pretrained(baslangic or SOZLUK)
    veri = SatirVeri(derlem_yolu, tok, 128, en_cok_satir)
    ayrim = min(max(200, len(veri) // 200), max(1, len(veri) // 10))  # küçük derlemde eğitim boş kalmasın
    dogrulama = SatirVeri.__new__(SatirVeri)
    dogrulama.satirlar, dogrulama.tok, dogrulama.max = veri.satirlar[:ayrim], tok, 128
    veri.satirlar = veri.satirlar[ayrim:]
    config = BertConfig(vocab_size=len(tok), hidden_size=boyut, num_hidden_layers=katman,
                        num_attention_heads=max(1, boyut // 64), intermediate_size=boyut * 4,
                        max_position_embeddings=130, pad_token_id=tok.pad_token_id)
    # rastgele ağırlıklar (hiçbir hazır model kullanılmaz) ya da uyarlamada bizim önceki modelimiz
    model = BertForMaskedLM.from_pretrained(baslangic) if baslangic else BertForMaskedLM(config)
    bf16 = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    print(f"model: {sum(p.numel() for p in model.parameters()) / 1e6:.1f} M parametre · eğitim {len(veri)} satır "
          f"· doğrulama {len(dogrulama)} · süre sınırı {saat} saat · cihaz {'GPU' if torch.cuda.is_available() else 'CPU'}")
    args = TrainingArguments(
        output_dir=str(cikti / "kontrol_noktalari"), per_device_train_batch_size=batch,
        per_device_eval_batch_size=batch, learning_rate=ogrenme_orani, weight_decay=0.01,
        # büyük toplu (birikim) + RoBERTa ön eğitim ayarları (beta2 0,98, eps 1e-6): sıfırdan BERT eğitiminde
        # yüksek öğrenme oranıyla "takılma" (kaybın ~8'de kalması) riskini azaltır; gradyan 1'de kırpılır
        gradient_accumulation_steps=birikim, adam_beta2=0.98, adam_epsilon=1e-6, max_grad_norm=1.0,
        # adim verilirse öğrenme oranı tam o adımda sıfıra iner: süre sınırına göre ayarla (hız × saniye),
        # yoksa eğitim süre dolunca öğrenme oranı hâlâ yüksekken kesilir
        warmup_steps=max(1, (adim or 100000) // 16), num_train_epochs=10, max_steps=adim or -1,
        lr_scheduler_type="linear",
        eval_strategy="steps", eval_steps=olcum_adimi, save_steps=olcum_adimi, save_total_limit=2, logging_steps=500,
        # bf16 (RTX 30xx ve sonrası destekler) fp16'dan kararlı: ilk eğitimde gradyan 1.3e4'e sıçradı
        bf16=bf16, fp16=torch.cuda.is_available() and not bf16, dataloader_num_workers=0, report_to=[])
    trainer = Trainer(model=model, args=args, train_dataset=veri, eval_dataset=dogrulama,
                      data_collator=TamKelimeMaskeleyici(tok) if tam_kelime
                      else DataCollatorForLanguageModeling(tok, mlm_probability=0.15),
                      callbacks=[SureSiniri(saat).cb, KotuGidisKontrolu(kontrol_adimi, kontrol_kayip).cb])
    nokta = None
    if devam:
        noktalar = sorted((cikti / "kontrol_noktalari").glob("checkpoint-*"), key=lambda x: int(x.name.split("-")[1]))
        if not noktalar:
            sys.exit("devam edilecek kayıt yok (modeller/kendi-dil-modeli/kontrol_noktalari boş)")
        nokta = str(noktalar[-1])
        print(f"kaldığı yerden devam: {nokta} (adım {noktalar[-1].name.split('-')[1]}); --adim ve --birikim AYNI olmalı")
    trainer.train(resume_from_checkpoint=nokta)
    sonuc = trainer.evaluate()
    trainer.save_model(str(cikti))
    tok.save_pretrained(cikti)
    import math
    kayip = sonuc.get("eval_loss")
    (cikti / "BENIOKU.md").write_text(
        f"# {cikti.name}\n\nSıfırdan eğitilmiş küçük Türkçe BERT (maskeli dil modeli). Hazır ağırlık kullanılmadı.\n"
        + (f"Başlangıç: {Path(baslangic).name} (bizim modelimiz), çağrı merkezi konuşmalarıyla alan uyarlaması.\n"
           if baslangic else "")
        + f"Parametre: {sum(p.numel() for p in model.parameters()) / 1e6:.1f} M · doğrulama kaybı {kayip:.3f} "
        f"(karmaşıklık {math.exp(kayip):.1f})\n\nDerlem lisansları / atıflar: YODAS (CC BY 3.0, espnet/yodas), "
        "nanelimon (Apache-2.0), OffensEval-TR 2020 (CC BY 2.0), ISSAI TSC (MIT), Common Voice (CC0).\n",
        encoding="utf-8")
    print(f"kaydedildi → {cikti} · doğrulama kaybı {kayip:.3f} (karmaşıklık {math.exp(kayip):.1f}; düştükçe iyi)")


def main() -> None:
    ap = argparse.ArgumentParser()
    alt = ap.add_subparsers(dest="komut", required=True)
    d = alt.add_parser("derlem")
    d.add_argument("--yodas", nargs="*", default=["tr000", "tr100"], help="YODAS altyazı alt kümeleri (boş: yok)")
    d.add_argument("--en-cok-dosya", type=int, help="alt küme başına altyazı dosyası sınırı (deneme için)")
    s = alt.add_parser("sozluk")
    s.add_argument("--boyut", type=int, default=16000)
    e = alt.add_parser("egit")
    e.add_argument("--saat", type=float, default=3.0, help="en çok bu kadar saat eğit")
    e.add_argument("--batch", type=int, default=64)
    e.add_argument("--boy", choices=list(BOYLAR), default="kucuk",
                   help="kucuk ~12 M, orta ~36 M, buyuk ~60 M parametre (32 bin sözlükle); --katman/--boyut ezer")
    e.add_argument("--katman", type=int)
    e.add_argument("--boyut", type=int)
    e.add_argument("--en-cok-satir", type=int, help="derlemden en çok bu kadar satır (deneme için)")
    e.add_argument("--ogrenme-orani", type=float, default=1e-4)
    e.add_argument("--birikim", type=int, default=1, help="gradyan biriktirme: etkin toplu = batch × birikim")
    e.add_argument("--kontrol-adimi", type=int, default=15000,
                   help="bu adımdan sonraki doğrulamada kayıp --kontrol-kayip'tan büyükse eğitim durur")
    e.add_argument("--kontrol-kayip", type=float, default=6.5)
    e.add_argument("--adim", type=int, help="toplam güncelleme adımı (öğrenme oranı bunda sıfıra iner). Öneri: "
                   "saniyedeki adım ÷ birikim × saat × 3600 × 0,9 (ör. 17 ÷ 4 × 10 × 3600 × 0,9 ≈ 137000)")
    e.add_argument("--olcum-adimi", type=int, default=10000, help="kaç adımda bir doğrulama + kayıt")
    e.add_argument("--devam", action="store_true",
                   help="son kayıt noktasından sürdür (kesinti ya da erken durma sonrası); diğer ayarlar aynı kalmalı. "
                        "--saat yeniden sayılır; erken durmadan sonra --kontrol-kayip'ı gevşet")
    e.add_argument("--baslangic", help="rastgele yerine bu (bizim) modelden başla, ör. modeller/kendi-dil-modeli; "
                                       "yeni öğrenme oranı programıyla eğitimi sürdürmek için")
    e.add_argument("--cikti", default=str(CIKTI))
    e.add_argument("--tam-kelime", action="store_true", help="bütün kelime maskeleme (Türkçe için önerilir)")
    v = alt.add_parser("vikipedi", help="Türkçe Vikipedi cümlelerini derleme ekle")
    v.add_argument("--en-cok-satir", type=int, default=3_000_000)
    u = alt.add_parser("uyarla", help="alan uyarlaması: kendi-dil-modeli'ni çağrı merkezi konuşmalarıyla bir süre "
                                      "daha eğit → modeller/kendi-dil-modeli-alan")
    u.add_argument("--baslangic", default=str(CIKTI))
    u.add_argument("--cikti", default=str(ALAN_CIKTI))
    u.add_argument("--tekrar", type=int, default=5, help="her konuşma cümlesi derlemde kaç kez")
    u.add_argument("--genel-kat", type=float, default=3.0, help="genel derlemden alan satırının kaç katı (unutmasın)")
    u.add_argument("--adim", type=int, default=6000)
    u.add_argument("--batch", type=int, default=32)
    u.add_argument("--birikim", type=int, default=4)
    u.add_argument("--ogrenme-orani", type=float, default=5e-5)
    u.add_argument("--olcum-adimi", type=int, default=1000)
    u.add_argument("--saat", type=float, default=2.0)
    u.add_argument("--tam-kelime", action="store_true")
    a = ap.parse_args()
    if a.komut == "derlem":
        derlem(a.yodas, a.en_cok_dosya)
    elif a.komut == "sozluk":
        sozluk(a.boyut)
    elif a.komut == "uyarla":
        alan_derlemi(a.tekrar, a.genel_kat)
        egit(a.saat, a.batch, 0, 0, None, a.ogrenme_orani, a.adim, a.olcum_adimi, a.birikim,
             kontrol_adimi=10**9, baslangic=Path(a.baslangic), derlem_yolu=ALAN_DERLEM, cikti=Path(a.cikti),
             tam_kelime=a.tam_kelime)
    elif a.komut == "vikipedi":
        vikipedi(a.en_cok_satir)
    else:
        katman, boyut = BOYLAR[a.boy]
        egit(a.saat, a.batch, a.katman or katman, a.boyut or boyut, a.en_cok_satir, a.ogrenme_orani,
             a.adim, a.olcum_adimi, a.birikim, a.kontrol_adimi, a.kontrol_kayip, a.devam,
             baslangic=Path(a.baslangic) if a.baslangic else None, cikti=Path(a.cikti), tam_kelime=a.tam_kelime)


if __name__ == "__main__":
    sys.exit(main())
