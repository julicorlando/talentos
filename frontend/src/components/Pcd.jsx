// Símbolo Internacional de Acesso (ISO 7001, domínio público) usado para sinalizar vagas PcD.
export function SimboloPcD({ tamanho = 22, titulo = 'Vaga para pessoa com deficiência (PcD)' }) {
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 64 64" role="img" aria-label={titulo} className="simbolo-pcd">
      <title>{titulo}</title>
      <rect width="64" height="64" rx="10" fill="#0055A4" />
      <g fill="none" stroke="#fff" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="31" cy="11.5" r="4.6" fill="#fff" stroke="none" />
        <path d="M30 19v17h14l6 13" />
        <path d="M30 27h12" />
        <path d="M24.5 30.5a13 13 0 1 0 17 16.5" />
      </g>
    </svg>
  )
}

export function SeloPcD({ grande }) {
  return (
    <span className={'selo-pcd' + (grande ? ' grande' : '')}>
      <SimboloPcD tamanho={grande ? 26 : 18} />
      <span>Vaga PcD</span>
    </span>
  )
}
