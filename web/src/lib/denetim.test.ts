import { describe, expect, it } from 'vitest'
import { uyarilar } from './denetim'

const satir = (metin: string, etiketler?: string[], konusmaci = 'MUSTERI') => {
  const tokenler = metin.split(' ')
  return { id: 'x', konusmaci, tokenler, etiketler: etiketler ?? tokenler.map(() => 'O') }
}

describe('denetim', () => {
  it('dolgu kelimesi', () => {
    expect(uyarilar(satir('şey , yani , işte !', ['O', 'O', 'O', 'O', 'U-SIKAYET', 'O']))[0]).toMatch(/dolgu/)
  })
  it('iptal durum sorusu ve olumlu ifade', () => {
    expect(uyarilar(satir('iade ettikten sonra iptal mi oldu ?', ['O', 'O', 'O', 'B-IPTAL', 'I-IPTAL', 'L-IPTAL', 'O']))[0]).toMatch(/soru/)
    expect(uyarilar(satir('sorun çözüldü , teşekkürler', ['B-IPTAL', 'L-IPTAL', 'O', 'U-IPTAL'])).join()).toMatch(/olumlu/)
    // niyetli soru uyarı vermez
    expect(uyarilar(satir('iptal edersem ceza öder miyim ?', ['B-IPTAL', 'I-IPTAL', 'I-IPTAL', 'I-IPTAL', 'L-IPTAL', 'O']))).toEqual([])
  })
  it('küfür öbeği uzun / berbat', () => {
    expect(uyarilar(satir('sana bu kadar zaman verdin mi', ['B-KUFUR', 'I-KUFUR', 'I-KUFUR', 'I-KUFUR', 'I-KUFUR', 'L-KUFUR']))[0]).toMatch(/uzun/)
    expect(uyarilar(satir('berbat bir hizmet', ['B-KUFUR', 'I-KUFUR', 'L-KUFUR']))[0]).toMatch(/ŞİKAYET/)
  })
  it('kaçmış iptal ve şikâyet sanılan iptal', () => {
    expect(uyarilar(satir('Hatta başka operatöre geçerim .'))[0]).toMatch(/başka operatöre geçerim.*İPTAL etiketli değil/)
    // satırda başka İPTAL olsa da tehdit etiketsizse uyarır
    const iki = satir('Aboneliğimi iptal etmek istiyorum . Hatta başka operatöre geçerim', ['B-IPTAL', 'I-IPTAL', 'I-IPTAL', 'L-IPTAL', 'O', 'O', 'O', 'O', 'O'])
    expect(uyarilar(iki)).toHaveLength(1)
    expect(uyarilar(satir('Hizmetimi iptal etmek istiyorum', ['B-SIKAYET', 'I-SIKAYET', 'I-SIKAYET', 'L-SIKAYET'])).join()).toMatch(/İPTAL olmalı/)
  })
  it('tek tek etiketlenmiş bitişik öbekler', () => {
    expect(uyarilar(satir('aboneliğimi iptal etmek istiyorum', ['O', 'U-IPTAL', 'U-IPTAL', 'U-IPTAL'])).join()).toMatch(/bitişik/)
  })
  it('bozuk konuşmacı, temiz satır, temsilci', () => {
    expect(uyarilar(satir('yeter', ['O'], 'MUSTENI'))[0]).toMatch(/bozuk/)
    expect(uyarilar(satir('aboneliğimi iptal etmek istiyorum', ['B-IPTAL', 'I-IPTAL', 'I-IPTAL', 'L-IPTAL']))).toEqual([])
    expect(uyarilar(satir('iptal etmek istiyorum', ['O', 'O', 'O'], 'TEMSILCI'))).toEqual([])
  })
})
