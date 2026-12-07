import { Fragment, useEffect, useRef, useState } from 'react'
import { useAuth, destinoInicial } from '../lib/auth'
import { Link, useRota } from '../lib/router'
import { Faixa } from './ui'

export function Header() {
  const { usuario, sair } = useAuth()
  const [aberto, setAberto] = useState(false)
  return (
    <header className="header">
      <Faixa />
      <div className="container">
        <Link to="/" className="logo" aria-label="Shopping Carpina — início"><img src="/logo.svg" alt="Shopping Carpina" /></Link>
        <span className="spacer" />
        <nav className={aberto ? 'aberto' : ''} onClick={() => setAberto(false)}>
          <Link to="/vagas">Vagas abertas</Link>
          {!usuario && <Link to="/cadastro">Banco de talentos</Link>}
          {usuario && <Link to={destinoInicial(usuario)}>{usuario.role === 'candidato' ? 'Minha área' : 'Painel'}</Link>}
        </nav>
        {usuario
          ? <button className="btn sec sm" onClick={sair}>Sair</button>
          : <Link to="/entrar" className="btn sm">Entrar</Link>}
        <button className="menu-btn" aria-label="Menu" onClick={() => setAberto(!aberto)}>
          <svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 6h18M3 12h18M3 18h18" stroke="#141F39" strokeWidth="2" /></svg>
        </button>
      </div>
    </header>
  )
}

export function Rodape() {
  return (
    <footer className="rodape">
      <div className="container">
        <div>
          <img src="/logo-branco.svg" alt="Shopping Carpina" />
          <p style={{ marginTop: 14, maxWidth: 360 }}>Banco de Talentos oficial do Shopping Carpina. As vagas são publicadas pelas lojas e pela administração do shopping.</p>
        </div>
        <div>
          <p><Link to="/vagas">Vagas abertas</Link><br /><Link to="/cadastro">Cadastrar currículo</Link><br /><Link to="/entrar">Entrar</Link></p>
        </div>
        <div>
          <p><Link to="/privacidade">Privacidade e LGPD</Link><br />
            <span>© {new Date().getFullYear()} Shopping Carpina</span></p>
        </div>
      </div>
    </footer>
  )
}

export function Painel({ itens, perfilNome, perfilTipo, children }) {
  const lat = useRef(null)
  const { path } = useRota()
  // no celular/tablet o menu vira uma faixa rolável: mantém o item atual visível
  useEffect(() => { lat.current?.querySelector('a.ativo')?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [path])
  return (
    <div className="painel">
      <aside className="lateral" ref={lat}>
        <div className="perfil"><small>{perfilTipo}</small><b>{perfilNome}</b></div>
        {itens.map((i, n) => <Fragment key={i.to}>
          {i.grupo && i.grupo !== itens[n - 1]?.grupo && <span className="grupo-lat">{i.grupo}</span>}
          <Link to={i.to} exato={itens.some((o) => o.to !== i.to && o.to.startsWith(i.to + '/'))}>{i.icone}{i.label}</Link>
        </Fragment>)}
        <div className="rodape-lat">Todo acesso a perfis e currículos fica registrado (LGPD).</div>
      </aside>
      <main className="conteudo">{children}</main>
    </div>
  )
}

export const Icone = ({ d }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
)
export const ICONES = {
  painel: 'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
  vagas: 'M4 7h16v13H4zM9 7V4h6v3',
  banco: 'M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 7a4 4 0 1 0 0 .01M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  perfil: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 7a4 4 0 1 0 0 .01',
  lista: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  loja: 'M3 9l1-5h16l1 5M4 9v11h16V9M9 20v-6h6v6',
  usuarios: 'M12 11a4 4 0 1 0 0-.01M5 21v-1a7 7 0 0 1 14 0v1',
  tag: 'M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8zM7.5 7.5h.01',
  escudo: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  conta: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.8 1.2V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-2.8-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0-1.2-2.8H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 2.8-1.2V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 2.8 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.8H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  estrela: 'M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z',
  email: 'M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM22 6l-10 7L2 6',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12',
  grafico: 'M3 3v18h18M7 15v3M12 10v8M17 6v12',
  duplicado: 'M9 9h11v11H9zM5 15H4V4h11v1',
  cadeado: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4',
  megafone: 'M3 11v2a1 1 0 0 0 1 1h3l5 4V6L7 10H4a1 1 0 0 0-1 1zM16 8a5 5 0 0 1 0 8M19 5a9 9 0 0 1 0 14',
  backup: 'M4 7c0-2 3.6-3 8-3s8 1 8 3-3.6 3-8 3-8-1-8-3zM4 7v10c0 2 3.6 3 8 3s8-1 8-3V7M4 12c0 2 3.6 3 8 3s8-1 8-3',
}
