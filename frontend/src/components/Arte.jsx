// Composição gráfica derivada da marca (manual, pág. 13): faixas a 30º que se "tocam"
// nas extremidades, intercaladas com elementos só de contorno e o símbolo completo integrado.
const K = Math.tan(Math.PI / 6) // inclinação de 30º

// s = 1 desce para a direita, s = -1 sobe para a direita
function pts(x, y, L, t, s) {
  const dy = s * L * K
  return `${x},${y} ${x + L},${y + dy} ${x + L},${y + dy + t} ${x},${y + t}`
}

const GRADS = {
  teal: ['#349F90', '#007879'],
  verde: ['#A2BF1A', '#708C21'],
  amarelo: ['#EABC00', '#B48A00'],
  laranja: ['#E74011', '#AE0F0A'],
  navy: ['#003F5D', '#141F39'],
}
const SOLIDO = { teal: '#007879', verde: '#A2BF1A', amarelo: '#EABC00', laranja: '#E74011', navy: '#141F39' }

function Defs({ id }) {
  return (
    <defs>
      {Object.entries(GRADS).map(([k, [a, b]]) => (
        <linearGradient key={k} id={`${id}-${k}`} x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor={a} /><stop offset="1" stopColor={b} />
        </linearGradient>
      ))}
    </defs>
  )
}

function F({ id, c, x, y, L, t, s, o }) {
  return <polygon points={pts(x, y, L, t, s)} fill={`url(#${id}-${c})`} opacity={o} />
}
function C({ c, x, y, L, t, s }) {
  return <polygon points={pts(x, y, L, t, s)} fill="none" stroke={SOLIDO[c]} strokeWidth="1.6" />
}

export function ArteHero({ className = 'hero-arte', escuro = false }) {
  const id = 'ah'
  return (
    <svg className={className} viewBox="0 0 560 520" role="img" aria-label="Elementos gráficos da marca Shopping Carpina">
      <Defs id={id} />
      {/* faixas grandes ao fundo */}
      <F id={id} c="verde" x={20} y={40} L={250} t={70} s={1} />
      <F id={id} c="teal" x={290} y={185} L={250} t={70} s={-1} />
      <F id={id} c="laranja" x={60} y={430} L={210} t={66} s={-1} />
      <F id={id} c="teal" x={290} y={312} L={210} t={66} s={1} />
      {/* símbolo completo integrado */}
      <image href="/simbolo.svg" x="180" y="120" width="222" height="260" />
      {/* fragmentos */}
      <F id={id} c="amarelo" x={468} y={88} L={48} t={18} s={-1} />
      <F id={id} c="navy" x={476} y={150} L={40} t={16} s={1} />
      <F id={id} c="laranja" x={112} y={208} L={38} t={15} s={-1} />
      <F id={id} c="teal" x={70} y={250} L={42} t={16} s={1} />
      <F id={id} c="amarelo" x={430} y={420} L={44} t={16} s={1} />
      <F id={id} c="verde" x={480} y={392} L={44} t={16} s={-1} />
      <F id={id} c="navy" x={36} y={160} L={30} t={12} s={-1} />
      <F id={id} c="laranja" x={420} y={252} L={32} t={13} s={1} />
      {/* contornos */}
      <C c="amarelo" x={90} y={300} L={70} t={40} s={1} />
      <C c="teal" x={410} y={28} L={64} t={36} s={1} />
      <C c={escuro ? 'verde' : 'laranja'} x={470} y={455} L={60} t={34} s={-1} />
      <C c="verde" x={300} y={30} L={50} t={30} s={-1} />
    </svg>
  )
}

export function ArteFaixas({ className = '' }) {
  const id = 'af'
  return (
    <svg className={className} viewBox="0 0 420 300" aria-hidden="true">
      <Defs id={id} />
      <F id={id} c="teal" x={40} y={40} L={240} t={56} s={1} />
      <F id={id} c="amarelo" x={160} y={240} L={200} t={56} s={-1} />
      <F id={id} c="laranja" x={300} y={90} L={44} t={16} s={-1} />
      <F id={id} c="verde" x={350} y={150} L={44} t={16} s={1} />
      <C c="verde" x={60} y={190} L={70} t={36} s={1} />
      <C c="amarelo" x={320} y={20} L={60} t={30} s={1} />
    </svg>
  )
}

export function MarcaCanto({ cor = 'teal' }) {
  return <span className="cartao-titulo-marca" aria-hidden="true" style={{ background: `var(--g-${cor})` }} />
}
