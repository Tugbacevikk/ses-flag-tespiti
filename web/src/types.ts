// Backend ile frontend arasındaki veri sözleşmesi.
// FastAPI tarafı da birebir bu şekli döndürmeli (README > API sözleşmesi).

/** Modelin bulduğu dört tür (eğitim verisi yalnız bunlarla etiketlenir). */
export const YERLESIK_TURLER = ['SIKAYET', 'IPTAL', 'KUFUR', 'IADE'] as const
/** Bütün türler: yerleşik dört + arayüzde tanımlanan özel türler ("Kelime listeleri"; lib/flagler turleriKaydet). */
export const FLAG_TURLERI: string[] = [...YERLESIK_TURLER]
export type FlagTuru = string

/** BILOU etiketi: "O", "B-SIKAYET", "I-IPTAL", "L-KUFUR", "U-SIKAYET" ... */
export type Etiket = string

export interface Kelime {
  metin: string
  bas: number // saniye
  bit: number // saniye
  etiket: Etiket
  kaynak?: 'sozluk' | 'liste' | 'anlam' // model değil: küfür sözlüğü, arayüzdeki kelime listesi ya da tanımdan anlam
  liste_haric?: string // hariç listesi yüzünden kalkan etiket
  guven?: number // flag modelinin bu kelimenin etiketine güveni (0–1; yalnız flag'li kelimede)
  stt_guven?: number // ses tanımanın kelimeye güveni (Whisper olasılığı, 0–1)
}

export interface Sira {
  no?: number // backend'deki sıra numarası (düzeltme isteklerinde kullanılır)
  konusmaci: string // "MUSTERI" | "TEMSILCI" | "SISTEM" (IVR anonsu) | "BILINMIYOR" ...
  bas: number
  bit: number
  kelimeler: Kelime[]
  // insan düzeltmesi: ses tanımanın yanlış yazdığı metin (firma içi Whisper eğitiminin verisi)
  duzeltme?: { metin: string; stt: string; kelimeler_guncel: boolean; inceleyen?: string | null; zaman?: string }
}

/** POST /api/analiz cevabı */
export interface AnalizSonucu {
  dosya: string
  sure: number
  siralar: Sira[]
  stt_motoru?: string
  model_surumu?: string // "yok" → flag modeli yüklü değil, flag üretilmedi
  cagriId?: string
  ornek?: boolean // demo verisi (gerçek analiz değil)
  duzeltmeler?: Duzeltme[] // insan düzeltmeleri / onayları (backend incelemeler tablosu)
}

/** Arayüzden yapılan düzeltmenin kaydı */
export interface Duzeltme {
  karar: 'dogru' | 'yanlis' | 'tur_degisti' | 'eksik' | 'konusmaci'
  sira_no: number | null
  kelime_bas: number | null
  kelime_bit: number | null
  dogru_tur: string | null
}

export type DuzeltmeIslemi = 'flag_sil' | 'flag_tur' | 'flag_ekle' | 'flag_dogru' | 'konusmaci'

/** Bu rollerin sözleri flag sayılmaz */
export const FLAGSIZ_ROLLER = ['SISTEM'] // temsilci sözlerinde de flag aranır (konuşmacı ayırma yanılabiliyor)

/** Arayüzün BILOU etiketlerinden türettiği flag */
export interface Flag {
  tur: FlagTuru
  metin: string
  bas: number
  bit: number
  siraIndex: number
  kelimeBas: number
  kelimeBit: number
}

/** data/bilou/veri.jsonl satırı (src/donustur.py çıktısı) */
export interface VeriSatiri {
  id: string
  konusmaci: string
  tokenler: string[]
  etiketler: Etiket[]
  kontrol?: boolean
  [ek: string]: unknown
}
