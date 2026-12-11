import { describe, expect, it } from 'vitest'
import { FLAG_TURLERI } from '../types'
import { bilgi, turAranir, turleriKaydet } from './flagler'

describe('özel flag türleri', () => {
  it('sunucudaki türleri kaydeder, durdurulanı almaz, yeniden kayıtta eskisini siler', () => {
    turleriKaydet([
      { kod: 'SIKAYET', ad: 'Şikâyet', kisa: 'ŞİK', renk: null, kimde: 'MUSTERI', yerlesik: true, aktif: true },
      { kod: 'RAKIP', ad: 'Rakip firma', kisa: 'RAK', renk: '#123456', kimde: 'MUSTERI', yerlesik: false, aktif: true },
      { kod: 'KAMPANYA', ad: 'Kampanya', kisa: 'KAM', renk: null, kimde: 'TEMSILCI', yerlesik: false, aktif: true },
      { kod: 'ESKI', ad: 'Eski', kisa: 'ESK', renk: null, kimde: 'HEPSI', yerlesik: false, aktif: false },
    ])
    expect(FLAG_TURLERI).toEqual(['SIKAYET', 'IPTAL', 'KUFUR', 'IADE', 'RAKIP', 'KAMPANYA'])
    expect(bilgi('RAKIP').renk).toBe('#123456')
    expect(bilgi('KAMPANYA').renk).toMatch(/^#/)
    expect(bilgi('ESKI').ad).toBe('ESKI') // bilinmeyen tür çökmeden gösterilir
    turleriKaydet([])
    expect(FLAG_TURLERI).toEqual(['SIKAYET', 'IPTAL', 'KUFUR', 'IADE'])
  })

  it('türün hangi konuşmacıda arandığı', () => {
    turleriKaydet([
      { kod: 'KAMPANYA', ad: 'Kampanya', kisa: 'KAM', renk: null, kimde: 'TEMSILCI', yerlesik: false, aktif: true },
    ])
    expect(turAranir('KUFUR', 'TEMSILCI')).toBe(true)
    expect(turAranir('IPTAL', 'TEMSILCI')).toBe(false)
    expect(turAranir('KAMPANYA', 'TEMSILCI')).toBe(true)
    expect(turAranir('KAMPANYA', 'MUSTERI')).toBe(false)
    expect(turAranir('IPTAL', 'SISTEM')).toBe(false)
    turleriKaydet([])
  })
})
