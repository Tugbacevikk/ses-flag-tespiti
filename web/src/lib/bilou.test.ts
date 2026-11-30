import { describe, expect, it } from 'vitest'
import { araligiEtiketle, etiketlerdenSpanlar } from './bilou'

describe('etiketlerdenSpanlar', () => {
  it('normal dizi', () => {
    expect(etiketlerdenSpanlar(['O', 'B-IPTAL', 'I-IPTAL', 'L-IPTAL', 'U-KUFUR'])).toEqual([
      { tur: 'IPTAL', bas: 1, bit: 3 },
      { tur: 'KUFUR', bas: 4, bit: 4 },
    ])
  })
  it('L ile bitmeyen öbeği de kabul eder', () => {
    expect(etiketlerdenSpanlar(['B-SIKAYET', 'I-SIKAYET', 'O'])).toEqual([{ tur: 'SIKAYET', bas: 0, bit: 1 }])
  })
  it("B'siz I yeni öbek başlatır", () => {
    expect(etiketlerdenSpanlar(['O', 'I-KUFUR', 'L-KUFUR'])).toEqual([{ tur: 'KUFUR', bas: 1, bit: 2 }])
  })
})

describe('araligiEtiketle', () => {
  const bos = ['O', 'O', 'O', 'O', 'O']
  it('yeni öbek ekler', () => {
    expect(araligiEtiketle(bos, 1, 3, 'SIKAYET')).toEqual(['O', 'B-SIKAYET', 'I-SIKAYET', 'L-SIKAYET', 'O'])
  })
  it('ters seçimi düzeltir', () => {
    expect(araligiEtiketle(bos, 3, 1, 'IPTAL')).toEqual(['O', 'B-IPTAL', 'I-IPTAL', 'L-IPTAL', 'O'])
  })
  it('ortadan küfür ekleyince şikâyeti böler', () => {
    const et = ['B-SIKAYET', 'I-SIKAYET', 'I-SIKAYET', 'I-SIKAYET', 'L-SIKAYET']
    expect(araligiEtiketle(et, 1, 1, 'KUFUR')).toEqual(['U-SIKAYET', 'U-KUFUR', 'B-SIKAYET', 'I-SIKAYET', 'L-SIKAYET'])
  })
  it('temizle öbeği kırpar', () => {
    const et = ['B-SIKAYET', 'I-SIKAYET', 'I-SIKAYET', 'L-SIKAYET', 'O']
    expect(araligiEtiketle(et, 0, 1, null)).toEqual(['O', 'O', 'B-SIKAYET', 'L-SIKAYET', 'O'])
  })
  it('yan yana iki aynı tür öbek birleşmez', () => {
    const et = araligiEtiketle(araligiEtiketle(bos, 0, 1, 'SIKAYET'), 2, 3, 'SIKAYET')
    expect(et).toEqual(['B-SIKAYET', 'L-SIKAYET', 'B-SIKAYET', 'L-SIKAYET', 'O'])
  })
})
