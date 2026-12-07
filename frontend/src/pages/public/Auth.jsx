import { useEffect, useRef, useState } from 'react'
import { ArteHero } from '../../components/Arte'
import { Alerta, Campo } from '../../components/ui'
import { api } from '../../lib/api'
import { destinoInicial, useAuth } from '../../lib/auth'
import { Link, navegar, useRota } from '../../lib/router'

function Moldura({ titulo, texto, children }) {
  return (
    <div className="auth">
      <div className="lado-arte">
        <ArteHero className="arte" escuro />
        <h2>{titulo}</h2>
        <p>{texto}</p>
      </div>
      <div className="lado-form"><div className="caixa">{children}</div></div>
    </div>
  )
}

const Cadeado = () => (
  <span className="cadeado">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#007879" strokeWidth="2"><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
    Candidatos confirmam o acesso com um código enviado por e-mail
  </span>
)

export function CodigoOTP({ valor, onChange, onCompleto }) {
  const refs = useRef([])
  const digitos = (valor + '      ').slice(0, 6).split('')
  useEffect(() => { refs.current[0]?.focus() }, [])
  const set = (i, ch) => {
    const arr = digitos.map((d) => (d === ' ' ? '' : d))
    arr[i] = ch
    const novo = arr.join('').slice(0, 6)
    onChange(novo)
    if (ch && i < 5) refs.current[i + 1]?.focus()
    if (novo.length === 6 && !novo.includes(' ')) onCompleto?.(novo)
  }
  return (
    <div className="otp" onPaste={(e) => {
      const t = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6)
      if (t) { e.preventDefault(); onChange(t); refs.current[Math.min(t.length, 5)]?.focus(); if (t.length === 6) onCompleto?.(t) }
    }}>
      {digitos.map((d, i) => (
        <input key={i} ref={(el) => (refs.current[i] = el)} inputMode="numeric" autoComplete={i === 0 ? 'one-time-code' : 'off'}
          aria-label={`Dígito ${i + 1}`} maxLength={1} value={d.trim()}
          onChange={(e) => set(i, e.target.value.replace(/\D/g, '').slice(-1))}
          onKeyDown={(e) => { if (e.key === 'Backspace' && !d.trim() && i > 0) refs.current[i - 1]?.focus() }} />
      ))}
    </div>
  )
}

function EtapaCodigo({ desafio, setDesafio, onSucesso, onVoltar, extra, textoBotao = 'Confirmar código', urlReenviar = '/auth/reenviar' }) {
  const [codigo, setCodigo] = useState('')
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [espera, setEspera] = useState(60)
  useEffect(() => { if (espera <= 0) return; const t = setTimeout(() => setEspera(espera - 1), 1000); return () => clearTimeout(t) }, [espera])

  const enviar = async (c = codigo) => {
    if (c.length !== 6) return setErro('Digite os 6 números do código.')
    setOcupado(true); setErro('')
    try { await onSucesso(c) } catch (e) { setErro(e.message); setCodigo('') } finally { setOcupado(false) }
  }
  const reenviar = async () => {
    setErro('')
    try { const r = await api.post(urlReenviar, { desafio: desafio.desafio }); if (r.desafio) setDesafio(r); setEspera(60) }
    catch (e) { setErro(e.message) }
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); enviar() }} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <span className="eyebrow">Verificação</span>
        <h1 style={{ fontSize: '1.9rem', marginTop: 6 }}>Digite o código</h1>
        <p className="muted" style={{ margin: 0 }}>Enviamos um código de 6 dígitos para <b>{desafio.email_mascarado}</b>. Ele expira em 10 minutos.</p>
      </div>
      <CodigoOTP valor={codigo} onChange={setCodigo} onCompleto={extra ? undefined : enviar} />
      {extra}
      <Alerta>{erro}</Alerta>
      <button className="btn bloco lg" disabled={ocupado}>{ocupado ? 'Verificando…' : textoBotao}</button>
      <div className="row small">
        <button type="button" className="btn ghost sm" onClick={onVoltar}>← Voltar</button>
        <span className="spacer" />
        <button type="button" className="btn ghost sm" disabled={espera > 0} onClick={reenviar}>
          {espera > 0 ? `Reenviar em ${espera}s` : 'Reenviar código'}</button>
      </div>
      <p className="small muted" style={{ margin: 0 }}>Não chegou? Confira a caixa de spam ou lixo eletrônico.</p>
    </form>
  )
}

function useConcluir() {
  const { setUsuario } = useAuth()
  const { query } = useRota()
  return (usuario) => {
    setUsuario(usuario)
    const prox = query.get('proximo')
    navegar(prox && prox.startsWith('/') && !prox.startsWith('//') ? prox : destinoInicial(usuario), { replace: true })
  }
}

export function Entrar() {
  const concluir = useConcluir()
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [desafio, setDesafio] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)

  const login = async (e) => {
    e.preventDefault(); setErro(''); setOcupado(true)
    try {
      const r = await api.post('/auth/login', { email, senha })
      if (r.usuario) return concluir(r.usuario) // equipe: acesso direto
      setDesafio(r)
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  return (
    <Moldura titulo="Bem-vindo de volta." texto="Candidatos, lojistas, setores internos e administração acessam pelo mesmo endereço. Cada perfil vê apenas o que lhe é permitido.">
      {!desafio ? (
        <form onSubmit={login} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div><span className="eyebrow">Acesso</span><h1 style={{ fontSize: '1.9rem', marginTop: 6 }}>Entrar</h1></div>
          <Campo label="E-mail"><input className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Campo>
          <Campo label="Senha"><input className="input" type="password" autoComplete="current-password" required value={senha} onChange={(e) => setSenha(e.target.value)} /></Campo>
          <Alerta>{erro}</Alerta>
          <button className="btn bloco lg" disabled={ocupado}>{ocupado ? 'Entrando…' : 'Continuar'}</button>
          <div className="row small"><Link to="/recuperar">Esqueci minha senha</Link><span className="spacer" /><Link to="/cadastro">Criar conta de candidato</Link></div>
          <Cadeado />
        </form>
      ) : (
        <EtapaCodigo desafio={desafio} setDesafio={setDesafio} onVoltar={() => setDesafio(null)}
          onSucesso={async (codigo) => { const r = await api.post('/auth/verificar', { desafio: desafio.desafio, codigo }); concluir(r.usuario) }} />
      )}
    </Moldura>
  )
}

export function Cadastro() {
  const concluir = useConcluir()
  const { query } = useRota()
  const [f, setF] = useState({ nome: '', email: query.get('email') || '', senha: '', senha2: '', consentimento: false, banco_talentos: true })
  const [desafio, setDesafio] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const enviar = async (e) => {
    e.preventDefault(); setErro('')
    if (f.senha !== f.senha2) return setErro('As senhas não conferem.')
    setOcupado(true)
    try { setDesafio(await api.post('/auth/cadastro', f)) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  return (
    <Moldura titulo="Faça parte do nosso banco de talentos." texto="As lojas do Shopping Carpina consultam os perfis cadastrados sempre que abrem uma nova oportunidade.">
      {!desafio ? (
        <form onSubmit={enviar} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div><span className="eyebrow">Candidato</span><h1 style={{ fontSize: '1.9rem', marginTop: 6 }}>Criar conta</h1></div>
          <Campo label="Nome completo"><input className="input" required autoComplete="name" value={f.nome} onChange={set('nome')} /></Campo>
          <Campo label="E-mail"><input className="input" type="email" required autoComplete="email" value={f.email} onChange={set('email')} /></Campo>
          <div className="grid-2">
            <Campo label="Senha" ajuda="Mínimo 8 caracteres, letras e números."><input className="input" type="password" required autoComplete="new-password" value={f.senha} onChange={set('senha')} /></Campo>
            <Campo label="Confirmar senha"><input className="input" type="password" required autoComplete="new-password" value={f.senha2} onChange={set('senha2')} /></Campo>
          </div>
          <label className="check"><input type="checkbox" checked={f.banco_talentos} onChange={set('banco_talentos')} />
            <span><b>Quero entrar no banco de talentos</b>: as lojas podem me encontrar mesmo sem eu me candidatar a uma vaga específica.</span></label>
          <label className="check"><input type="checkbox" checked={f.consentimento} onChange={set('consentimento')} />
            <span>Autorizo o Shopping Carpina e suas lojas a tratar meus dados para fins de recrutamento, conforme a <a href="/privacidade" target="_blank" rel="noreferrer">política de privacidade</a> (LGPD).</span></label>
          <Alerta>{erro}</Alerta>
          <button className="btn bloco lg" disabled={ocupado || !f.consentimento}>{ocupado ? 'Enviando…' : 'Criar conta'}</button>
          <p className="small" style={{ margin: 0 }}>Já tem conta? <Link to="/entrar">Entrar</Link></p>
        </form>
      ) : (
        <EtapaCodigo desafio={desafio} setDesafio={setDesafio} onVoltar={() => setDesafio(null)} textoBotao="Confirmar e-mail"
          onSucesso={async (codigo) => { const r = await api.post('/auth/verificar', { desafio: desafio.desafio, codigo }); concluir(r.usuario) }} />
      )}
    </Moldura>
  )
}

export function Recuperar() {
  const [email, setEmail] = useState('')
  const [desafio, setDesafio] = useState(null)
  const [nova, setNova] = useState('')
  const [ok, setOk] = useState(false)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  return (
    <Moldura titulo="Recupere seu acesso." texto="Enviaremos um código para o e-mail cadastrado. Por segurança, todas as sessões abertas serão encerradas.">
      {ok ? (
        <>
          <Alerta tipo="ok">Senha redefinida com sucesso.</Alerta>
          <Link to="/entrar" className="btn bloco lg">Ir para o login</Link>
        </>
      ) : !desafio ? (
        <form style={{ display: 'flex', flexDirection: 'column', gap: 16 }} onSubmit={async (e) => {
          e.preventDefault(); setErro(''); setOcupado(true)
          try { setDesafio(await api.post('/auth/esqueci', { email })) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
        }}>
          <div><span className="eyebrow">Senha</span><h1 style={{ fontSize: '1.9rem', marginTop: 6 }}>Esqueci minha senha</h1></div>
          <Campo label="E-mail cadastrado"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Campo>
          <Alerta>{erro}</Alerta>
          <button className="btn bloco lg" disabled={ocupado}>Enviar código</button>
          <Link to="/entrar" className="small">← Voltar ao login</Link>
        </form>
      ) : (
        <EtapaCodigo desafio={desafio} setDesafio={setDesafio} onVoltar={() => setDesafio(null)} textoBotao="Redefinir senha"
          extra={<Campo label="Nova senha" ajuda="Mínimo 8 caracteres, letras e números."><input className="input" type="password" autoComplete="new-password" value={nova} onChange={(e) => setNova(e.target.value)} /></Campo>}
          onSucesso={async (codigo) => { await api.post('/auth/redefinir', { desafio: desafio.desafio, codigo, nova_senha: nova }); setOk(true) }} />
      )}
    </Moldura>
  )
}

export function TrocarSenhaObrigatoria() {
  const { setUsuario, usuario, sair } = useAuth()
  const [f, setF] = useState({ senha_atual: '', nova_senha: '', conf: '' })
  const [erro, setErro] = useState('')
  return (
    <Moldura titulo={`Olá, ${usuario.nome.split(' ')[0]}!`} texto="Por segurança, defina uma senha pessoal antes de continuar.">
      <form style={{ display: 'flex', flexDirection: 'column', gap: 16 }} onSubmit={async (e) => {
        e.preventDefault(); setErro('')
        if (f.nova_senha !== f.conf) return setErro('As senhas não conferem.')
        try { const r = await api.post('/auth/trocar-senha', f); setUsuario(r.usuario); navegar(destinoInicial(r.usuario), { replace: true }) }
        catch (e) { setErro(e.message) }
      }}>
        <div><span className="eyebrow">Primeiro acesso</span><h1 style={{ fontSize: '1.9rem', marginTop: 6 }}>Defina sua senha</h1></div>
        <Campo label="Senha provisória"><input className="input" type="password" required value={f.senha_atual} onChange={(e) => setF({ ...f, senha_atual: e.target.value })} /></Campo>
        <Campo label="Nova senha" ajuda="Mínimo 8 caracteres, letras e números."><input className="input" type="password" required autoComplete="new-password" value={f.nova_senha} onChange={(e) => setF({ ...f, nova_senha: e.target.value })} /></Campo>
        <Campo label="Confirmar nova senha"><input className="input" type="password" required autoComplete="new-password" value={f.conf} onChange={(e) => setF({ ...f, conf: e.target.value })} /></Campo>
        <Alerta>{erro}</Alerta>
        <button className="btn bloco lg">Salvar e continuar</button>
        <button type="button" className="btn ghost" onClick={sair}>Sair</button>
      </form>
    </Moldura>
  )
}


// ====================================================================== cadastro de loja pelo link de convite
const mascaraCnpj = (v) => {
  const d = v.replace(/\D/g, '').slice(0, 14)
  return d.replace(/^(\d{2})(\d)/, '$1.$2').replace(/^(\d{2})\.(\d{3})(\d)/, '$1.$2.$3').replace(/\.(\d{3})(\d)/, '.$1/$2').replace(/(\d{4})(\d)/, '$1-$2')
}

export function CadastroLoja() {
  const { query } = useRota()
  const { setUsuario } = useAuth()
  const convite = query.get('c') || ''
  const [info, setInfo] = useState(null)
  const [erroLink, setErroLink] = useState('')
  const [loja, setLoja] = useState({ nome: '', cnpj: '', luc: '', segmento: '', telefone: '' })
  const [resp, setResp] = useState({ nome: '', email: '', celular: '', cargo: '', senha: '', senha2: '' })
  const [receita, setReceita] = useState(null)
  const [consentimento, setConsentimento] = useState(false)
  const [desafio, setDesafio] = useState(null)
  const [pendente, setPendente] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  useEffect(() => { api.get(`/publico/convite-loja/${encodeURIComponent(convite)}`).then(setInfo).catch((e) => setErroLink(e.message)) }, [convite])
  const L = (k) => (e) => setLoja({ ...loja, [k]: k === 'cnpj' ? mascaraCnpj(e.target.value) : e.target.value })
  const R = (k) => (e) => setResp({ ...resp, [k]: e.target.value })

  const consultarCnpj = async () => {
    const d = loja.cnpj.replace(/\D/g, '')
    if (d.length !== 14) return
    setReceita({ carregando: true })
    try {
      const r = await api.get(`/publico/convite-loja/${encodeURIComponent(convite)}/cnpj/${d}`)
      setReceita(r)
      if (r.consultado && !loja.nome) setLoja((l) => ({ ...l, nome: r.nome_fantasia ? r.nome_fantasia.replace(/\b\w+/g, (w) => w[0] + w.slice(1).toLowerCase()) : l.nome }))
    } catch (e) { setReceita({ erro: e.message }) }
  }
  const enviar = async (e) => {
    e.preventDefault(); setErro('')
    if (resp.senha !== resp.senha2) return setErro('As senhas não conferem.')
    setOcupado(true)
    try {
      const r = await api.post('/publico/lojas/cadastro', { convite, consentimento, loja, responsavel: resp })
      setDesafio({ ...r, email_mascarado: r.email })
    } catch (ex) { setErro(ex.message) } finally { setOcupado(false) }
  }
  const confirmar = async (codigo) => {
    const r = await api.post('/publico/lojas/confirmar', { desafio: desafio.desafio, codigo })
    if (r.pendente) { setPendente(r.mensagem); return }
    setUsuario(r.usuario); navegar('/painel', { replace: true })
  }

  return (
    <Moldura titulo="Divulgue as vagas da sua loja." texto="Cadastre a loja no Banco de Talentos do Shopping Carpina, publique vagas e veja os currículos que combinam com cada uma.">
      {erroLink ? <div><h1 style={{ fontSize: '1.7rem' }}>Link indisponível</h1><Alerta>{erroLink}</Alerta></div>
        : !info ? <p className="muted">Carregando…</p>
        : pendente ? <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <h1 style={{ fontSize: '1.9rem', margin: 0 }}>Cadastro recebido</h1>
            <Alerta tipo="ok">{pendente}</Alerta>
            <Link to="/" className="btn sec">Voltar ao início</Link></div>
        : desafio ? <EtapaCodigo desafio={desafio} setDesafio={setDesafio} onVoltar={() => setDesafio(null)} textoBotao="Confirmar e concluir"
            urlReenviar="/publico/lojas/reenviar" onSucesso={confirmar} />
        : (
        <form onSubmit={enviar} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div><h1 style={{ fontSize: '1.9rem', margin: 0 }}>Cadastro da loja</h1>
            <p className="muted" style={{ margin: '4px 0 0' }}>Leva 2 minutos. Conferimos o CNPJ automaticamente.</p></div>
          <fieldset className="grupo-form"><legend>Loja</legend>
            <Campo label="CNPJ" ajuda={receita?.carregando ? 'Consultando a Receita…' : receita?.erro || (receita?.consultado
              ? `${receita.razao_social} · ${receita.situacao.toLowerCase()} · ${receita.municipio}/${receita.uf}${receita.ja_cadastrada ? ' · já cadastrada: seu acesso será liberado pelo admin' : ''}` : '')}>
              <input className="input" required inputMode="numeric" placeholder="00.000.000/0000-00" value={loja.cnpj} onChange={L('cnpj')} onBlur={consultarCnpj} /></Campo>
            <Campo label="Nome da loja (como aparece no shopping)"><input className="input" required value={loja.nome} onChange={L('nome')} /></Campo>
            <div className="grid-2">
              <Campo label="Segmento"><select className="input" required value={loja.segmento} onChange={L('segmento')}><option value="">Escolha…</option>{info.segmentos.map((s) => <option key={s}>{s}</option>)}</select></Campo>
              <Campo label="Número da loja / LUC (opcional)"><input className="input" value={loja.luc} onChange={L('luc')} /></Campo>
            </div>
            <Campo label="Telefone da loja (opcional)"><input className="input" inputMode="tel" value={loja.telefone} onChange={L('telefone')} /></Campo>
          </fieldset>
          <fieldset className="grupo-form"><legend>Responsável pelo acesso</legend>
            <Campo label="Nome completo"><input className="input" required autoComplete="name" value={resp.nome} onChange={R('nome')} /></Campo>
            <div className="grid-2">
              <Campo label="E-mail"><input className="input" type="email" required autoComplete="email" value={resp.email} onChange={R('email')} /></Campo>
              <Campo label="Celular"><input className="input" inputMode="tel" required value={resp.celular} onChange={R('celular')} /></Campo>
            </div>
            <Campo label="Cargo (opcional)"><input className="input" placeholder="Gerente, proprietário(a)…" value={resp.cargo} onChange={R('cargo')} /></Campo>
            <div className="grid-2">
              <Campo label="Senha" ajuda="Mínimo 8 caracteres, letras e números."><input className="input" type="password" required autoComplete="new-password" value={resp.senha} onChange={R('senha')} /></Campo>
              <Campo label="Confirmar senha"><input className="input" type="password" required autoComplete="new-password" value={resp.senha2} onChange={R('senha2')} /></Campo>
            </div>
          </fieldset>
          <label className="check"><input type="checkbox" checked={consentimento} onChange={(e) => setConsentimento(e.target.checked)} />
            <span>Uso os currículos só para recrutar para esta loja e sigo a <a href="/privacidade" target="_blank" rel="noreferrer">política de privacidade</a> (LGPD). Todo acesso a perfis fica registrado.</span></label>
          <Alerta>{erro}</Alerta>
          <button className="btn bloco lg" disabled={ocupado || !consentimento}>{ocupado ? 'Enviando…' : 'Cadastrar e receber código'}</button>
          <p className="small muted" style={{ margin: 0 }}>Enviaremos um código para o e-mail do responsável. Se os dados conferirem com a Receita, o acesso é liberado na hora; senão, a administração do shopping confere antes.</p>
        </form>)}
    </Moldura>
  )
}
