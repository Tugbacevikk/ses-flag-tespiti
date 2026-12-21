import { bilgi, sureYaz } from '../../lib/flagler'
import { type AnalizSonucu, type Flag } from '../../types'
import { rolSinifi } from './ortak'

export function ZamanCizelgesi({ sonuc, flagler, zaman, onGit, onFlag }: {
  sonuc: AnalizSonucu
  flagler: Flag[]
  zaman: number
  onGit: (sn: number) => void
  onFlag: (f: Flag) => void
}) {
  const yuzde = (sn: number) => `${(sn / sonuc.sure) * 100}%`
  return (
    <div className="cizelge-kap">
      <div
        className="cizelge"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          onGit(((e.clientX - r.left) / r.width) * sonuc.sure)
        }}
        role="slider"
        aria-label="Zaman çizelgesi"
        aria-valuemin={0}
        aria-valuemax={sonuc.sure}
        aria-valuenow={Math.round(zaman)}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') onGit(Math.min(sonuc.sure, zaman + 5))
          if (e.key === 'ArrowLeft') onGit(Math.max(0, zaman - 5))
        }}
      >
        {sonuc.siralar.map((s, i) => (
          <div
            key={i}
            className={`cizelge-sira ${rolSinifi(s.konusmaci)}`}
            style={{ left: yuzde(s.bas), width: yuzde(s.bit - s.bas) }}
          />
        ))}
        {flagler.map((f, i) => (
          <button
            key={i}
            className="cizelge-flag"
            style={{ left: yuzde(f.bas), width: `max(6px, ${yuzde(f.bit - f.bas)})`, '--renk': bilgi(f.tur).renk } as React.CSSProperties}
            title={`${bilgi(f.tur).ad} · ${sureYaz(f.bas)} · ${f.metin}`}
            onClick={(e) => { e.stopPropagation(); onFlag(f) }}
          />
        ))}
        <div className="cizelge-imlec" style={{ left: yuzde(zaman) }} />
      </div>
      <div className="cizelge-alt soluk kucuk">
        <span>00:00</span>
        <span className="lejant"><i className="musteri" />Müşteri <i className="temsilci" />Temsilci</span>
        <span>{sureYaz(sonuc.sure)}</span>
      </div>
    </div>
  )
}

/** Kelimeleri flag öbekleri ve aradaki düz parçalar olarak gruplar. */
