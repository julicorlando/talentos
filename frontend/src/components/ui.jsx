import { Children, cloneElement, createContext, isValidElement, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'

export const Faixa = () => <div className="faixa" aria-hidden="true"><span /><span /><span /><span /><span /></div>

export function Campo({ label, ajuda, children, className = '' }) {
  const base = useId()
  const lista = Children.toArray(children)
  const unico = lista.length === 1 && isValidElement(lista[0]) && ['input', 'select', 'textarea'].includes(lista[0].type) ? lista[0] : null
  const id = unico ? (unico.props.id || base) : null
  const idAjuda = ajuda ? base + '-ajuda' : undefined
  return (
    <div className={'campo ' + className}>
      {label && <label htmlFor={id || undefined}>{label}</label>}
      {unico ? cloneElement(unico, { id, 'aria-describedby': unico.props['aria-describedby'] || idAjuda }) : children}
      {ajuda && <span className="ajuda" id={idAjuda}>{ajuda}</span>}
    </div>
  )
}

export function Carregando() {
  return (
    <div className="carregando" role="status" aria-label="Carregando">
      <svg className="spinner" viewBox="0 0 50 50"><circle cx="25" cy="25" r="20" fill="none" stroke="#007879" strokeWidth="5" strokeDasharray="90 150" strokeLinecap="round" /></svg>
    </div>
  )
}

export function Alerta({ tipo = '', children }) {
  if (!children) return null
  return <div className={'alerta ' + tipo} role={tipo ? 'status' : 'alert'}>{children}</div>
}

export function Vazio({ children }) { return <div className="vazio">{children}</div> }

export function Status({ valor, label }) { return <span className={'status ' + valor}>{label || valor}</span> }

export function Score({ valor, motivos }) {
  const c = valor >= 75 ? '#007879' : valor >= 50 ? '#B48A00' : '#E74011'
  return (
    <span className="score" title={(motivos || []).join(' · ')}>
      <span className="anel" style={{ '--v': valor, '--c': c }}><span>{valor}</span></span>
    </span>
  )
}

export function Progresso({ valor }) {
  return <div className="progresso" aria-label={`${valor}%`}><i style={{ width: `${valor}%` }} /></div>
}

function useEsc(onFechar) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onFechar()
    document.addEventListener('keydown', h)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', h); document.body.style.overflow = '' }
  }, [onFechar])
}

export function Modal({ titulo, onFechar, children, rodape, largura }) {
  useEsc(onFechar)
  return (
    <div className="sobreposicao" onMouseDown={(e) => e.target === e.currentTarget && onFechar()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={titulo} style={largura ? { maxWidth: largura } : null}>
        <Faixa />
        <div className="topo"><h2>{titulo}</h2><span className="spacer" /><button className="fechar" onClick={onFechar} aria-label="Fechar">×</button></div>
        <div className="corpo">{children}</div>
        {rodape && <div className="base">{rodape}</div>}
      </div>
    </div>
  )
}

export function Gaveta({ titulo, subtitulo, onFechar, children, acoes }) {
  useEsc(onFechar)
  return (
    <>
      <div className="gaveta-fundo" onClick={onFechar} />
      <aside className="gaveta" role="dialog" aria-modal="true" aria-label={titulo}>
        <div className="topo">
          <div style={{ flex: 1 }}>
            <h2>{titulo}</h2>
            {subtitulo && <div style={{ color: '#c9d1e0', marginTop: 4 }}>{subtitulo}</div>}
            {acoes && <div className="row" style={{ marginTop: 14 }}>{acoes}</div>}
          </div>
          <button className="fechar" onClick={onFechar} aria-label="Fechar">×</button>
        </div>
        <Faixa />
        <div className="corpo">{children}</div>
      </aside>
    </>
  )
}

const ToastCtx = createContext(() => {})
export function ToastProvider({ children }) {
  const [t, setT] = useState(null)
  const timer = useRef()
  const mostrar = useCallback((msg, tipo = '') => {
    clearTimeout(timer.current); setT({ msg, tipo })
    timer.current = setTimeout(() => setT(null), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={mostrar}>
      {children}
      {t && <div className={'toast ' + t.tipo} role="status">{t.msg}</div>}
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

// Carrega dados de uma função assíncrona, com recarga manual
export function useDados(fn, deps = []) {
  const [estado, setEstado] = useState({ dados: null, erro: null, carregando: true })
  const fnRef = useRef(fn); fnRef.current = fn
  const carregar = useCallback(async () => {
    setEstado((s) => ({ ...s, carregando: true, erro: null }))
    try { const dados = await fnRef.current(); setEstado({ dados, erro: null, carregando: false }) }
    catch (e) { setEstado({ dados: null, erro: e.message, carregando: false }) }
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { carregar() }, deps)
  return { ...estado, recarregar: carregar, setDados: (d) => setEstado((s) => ({ ...s, dados: typeof d === 'function' ? d(s.dados) : d })) }
}

export function Confirmar({ titulo, texto, botao = 'Confirmar', perigo, onConfirmar, onFechar }) {
  const [ocupado, setOcupado] = useState(false)
  return (
    <Modal titulo={titulo} onFechar={onFechar} largura={480} rodape={<>
      <button className="btn sec" onClick={onFechar}>Cancelar</button>
      <button className={'btn ' + (perigo ? 'perigo' : '')} disabled={ocupado}
        onClick={async () => { setOcupado(true); try { await onConfirmar() } finally { setOcupado(false) } }}>{botao}</button>
    </>}>
      <p style={{ margin: 0 }}>{texto}</p>
    </Modal>
  )
}

export function Chips({ opcoes, valor = [], onChange, max }) {
  const alterna = (v) => {
    if (valor.includes(v)) onChange(valor.filter((x) => x !== v))
    else if (!max || valor.length < max) onChange([...valor, v])
  }
  return (
    <div className="chips">
      {opcoes.map((o) => (
        <button type="button" key={o.valor} className={'chip ' + (valor.includes(o.valor) ? 'on' : '')}
          aria-pressed={valor.includes(o.valor)} onClick={() => alterna(o.valor)}>{o.label}</button>
      ))}
    </div>
  )
}

export function useAtraso(valor, ms = 350) {
  const [v, setV] = useState(valor)
  useEffect(() => { const t = setTimeout(() => setV(valor), ms); return () => clearTimeout(t) }, [valor, ms])
  return v
}
