// Backend hazır olana kadar kullanılan örnek veriler.
import type { AnalizSonucu, Sira, VeriSatiri } from './types'

// "kelime/ETIKET" biçiminde yazılmış sıraları zaman damgalı kelimelere çevirir.
function sira(konusmaci: string, bas: number, metin: string): Sira {
  let t = bas
  const kelimeler = metin.split(' ').map((parca) => {
    const [m, etiket = 'O'] = parca.split('/')
    const sure = 0.18 + m.length * 0.055
    const k = { metin: m, bas: +t.toFixed(2), bit: +(t + sure).toFixed(2), etiket }
    t += sure + 0.06
    return k
  })
  return { konusmaci, bas, bit: kelimeler[kelimeler.length - 1].bit, kelimeler }
}

function diyalog(siralar: [string, string][]): Sira[] {
  let t = 0.6
  return siralar.map(([k, m]) => {
    const s = sira(k, t, m)
    t = s.bit + 0.9
    return s
  })
}

const T = 'TEMSILCI'
const M = 'MUSTERI'

export function demoAnaliz(dosya = 'ornek_cagri.wav'): AnalizSonucu {
  const siralar = diyalog([
    [T, 'İyi günler, Mavi Net müşteri hizmetleri, ben Selin. Size nasıl yardımcı olabilirim?'],
    [M, 'İyi günler. Ya üç/B-SIKAYET gündür/I-SIKAYET internetim/I-SIKAYET çekmiyor/L-SIKAYET , dün de aradım kimse/B-SIKAYET dönüş/I-SIKAYET yapmadı/L-SIKAYET .'],
    [T, 'Çok üzgünüm efendim, hemen kontrol ediyorum. Abone numaranızı alabilir miyim?'],
    [M, 'Dört yüz on iki, yetmiş beş. Modem/B-SIKAYET her/I-SIKAYET akşam/I-SIKAYET kapanıyor/L-SIKAYET zaten, salak/U-KUFUR şey.'],
    [T, 'Bölgenizde bir altyapı çalışması görünüyor, yarın akşama kadar düzelmesi bekleniyor.'],
    [M, 'Geçen ay da aynısını söylediniz. Faturaya/B-SIKAYET da/I-SIKAYET fazladan/I-SIKAYET para/I-SIKAYET yansımış/L-SIKAYET , gerçekten rezalet/U-KUFUR .'],
    [T, 'Fatura için bir itiraz kaydı açabilirim, iade sonraki faturanıza yansır.'],
    [M, 'Açın. Ama böyle/B-IPTAL giderse/I-IPTAL başka/I-IPTAL firmaya/I-IPTAL geçerim/L-IPTAL . Taahhüdümü/B-IPTAL bozarsam/I-IPTAL ceza/I-IPTAL öder/I-IPTAL miyim/L-IPTAL ?'],
    [T, 'Taahhüt bitimine dört ay var, cayma bedeli oluşur. İsterseniz size üç ay indirim tanımlayabilirim.'],
    [M, 'Bilmiyorum. Düşüneyim, yarın da düzelmezse aboneliğimi/B-IPTAL iptal/I-IPTAL ettireceğim/L-IPTAL .'],
    [T, 'Anlıyorum efendim, kaydınızı öncelikli olarak işaretledim. Başka bir konuda yardımcı olabilir miyim?'],
    [M, 'Yok, teşekkürler.'],
  ])
  return { dosya, sure: Math.ceil(siralar[siralar.length - 1].bit + 1), siralar }
}

// Veri İnceleme ekranı için data/bilou/veri.jsonl benzeri örnek
function satir(id: string, konusmaci: string, metin: string): VeriSatiri {
  const p = metin.split(' ').map((x) => x.split('/'))
  return { id, konusmaci, tokenler: p.map((x) => x[0]), etiketler: p.map((x) => x[1] ?? 'O') }
}

export const DEMO_VERI: VeriSatiri[] = [
  satir('dlg_00000_00', T, 'İyi günler , Hızlı Kargo , nasıl yardımcı olabilirim ?'),
  satir('dlg_00000_01', M, 'Kargom/B-SIKAYET bir/I-SIKAYET haftadır/I-SIKAYET şubede/I-SIKAYET bekliyor/L-SIKAYET , kimse aramadı .'),
  satir('dlg_00000_02', T, 'Takip numaranızı alabilir miyim ?'),
  satir('dlg_00000_03', M, 'Sekiz yüz kırk iki . Siparişi/B-IPTAL iptal/I-IPTAL edin/L-IPTAL , beceriksizsiniz/U-KUFUR ya .'),
  satir('dlg_00001_00', T, 'Merhaba , Bulut Bank , ben Emre .'),
  satir('dlg_00001_01', M, 'Merhaba , kartımın aidatı ne zaman yansır acaba ?'),
  satir('dlg_00001_02', T, 'Ayın on beşinde yansıyor efendim .'),
  satir('dlg_00001_03', M, 'Geçen ay yaşadığım sorun çözüldü , teşekkür ederim .'),
  satir('dlg_00002_00', T, 'İyi akşamlar , Dizi Plus destek hattı .'),
  satir('dlg_00002_01', M, 'Uygulama/B-SIKAYET sürekli/I-SIKAYET donuyor/L-SIKAYET , hiçbir dizi açılmıyor .'),
  satir('dlg_00002_02', T, 'Uygulamayı güncellemeyi denediniz mi ?'),
  satir('dlg_00002_03', M, 'Denedim . Üyeliğimi/B-IPTAL kapatın/L-IPTAL artık , bu ayki/B-IADE paramı/I-IADE da/I-IADE iade/I-IADE edin/L-IADE .'),
]
