import { useEffect, useState } from 'react'
import { ICONES, Icone, Painel } from '../../components/Layout'
import { Alerta, Campo, Carregando, Chips, Confirmar, Modal, Progresso, Vazio, useAtraso, useDados, useToast } from '../../components/ui'
import { api, dataHoraBR, qs } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, casar, useRota } from '../../lib/router'
import { TrocarSenha } from '../candidato/Candidato'
import { BancoTalentos, CandidatoGaveta, ImportarPDFs, VagaCandidatos, VagasGestao } from '../recrutamento/Recrutamento'

export default function AreaAdmin() {
  const { usuario } = useAuth()
  const { path, query } = useRota()
  const itens = [
    { to: '/admin', label: 'Visão geral', icone: <Icone d={ICONES.painel} /> },
    { to: '/admin/vagas', label: 'Vagas', icone: <Icone d={ICONES.vagas} /> },
    { to: '/admin/banco', label: 'Candidatos', icone: <Icone d={ICONES.banco} /> },
    { to: '/admin/importar', label: 'Importar PDFs', icone: <Icone d={ICONES.upload} /> },
    { to: '/admin/buscar-email', label: 'Buscar em e-mail', icone: <Icone d={ICONES.email} /> },
    { to: '/admin/lojas', label: 'Lojas e setores', icone: <Icone d={ICONES.loja} /> },
    { to: '/admin/usuarios', label: 'Usuários', icone: <Icone d={ICONES.usuarios} /> },
    { to: '/admin/areas', label: 'Áreas', icone: <Icone d={ICONES.tag} /> },
    { to: '/admin/auditoria', label: 'Auditoria', icone: <Icone d={ICONES.escudo} /> },
    { to: '/admin/email', label: 'E-mails e avisos', icone: <Icone d={ICONES.email} /> },
    { to: '/admin/conta', label: 'Minha conta', icone: <Icone d={ICONES.conta} /> },
  ]
  let pagina = <VisaoGeral />
  const m = casar('/admin/vagas/:id', path)
  if (m) pagina = <VagaCandidatos id={m.id} base="/admin" />
  else if (path === '/admin/vagas') pagina = <VagasGestao base="/admin" />
  else if (path === '/admin/banco') pagina = <BancoTalentos query={query} key={query.toString()} />
  else if (path === '/admin/importar') pagina = <ImportarPDFs />
  else if (path === '/admin/buscar-email') pagina = <BuscarEmail />
  else if (path === '/admin/lojas') pagina = <Lojas />
  else if (path === '/admin/usuarios') pagina = <Usuarios />
  else if (path === '/admin/areas') pagina = <Areas />
  else if (path === '/admin/auditoria') pagina = <Auditoria />
  else if (path === '/admin/email') pagina = <TesteEmail />
  else if (path === '/admin/conta') pagina = <><div className="cabecalho"><h1>Minha conta</h1></div><TrocarSenha /></>
  return <Painel itens={itens} perfilTipo="Administrador" perfilNome={usuario.nome}>{pagina}</Painel>
}

const STATUS_NOMES = { recebida: 'Recebidas', em_analise: 'Em análise', entrevista: 'Entrevista', aprovada: 'Aprovadas', reprovada: 'Não selecionadas', desistiu: 'Desistências' }

function VisaoGeral() {
  const { dados: d, carregando } = useDados(() => api.get('/admin/painel'))
  if (carregando) return <Carregando />
  const maxArea = Math.max(1, ...d.por_area.map((a) => a.total))
  const maxStatus = Math.max(1, ...d.por_status.map((a) => a.total))
  return (
    <>
      <div className="cabecalho"><h1>Visão geral</h1><span className="spacer" /><Link to="/admin/vagas" className="btn">Gerenciar vagas</Link></div>
      <div className="kpis">
        <div className="kpi"><small>Candidatos ativos</small><b>{d.candidatos}</b><span className="small muted">+{d.candidatos_30d} em 30 dias</span></div>
        <div className="kpi"><small>Vagas abertas</small><b>{d.vagas_abertas}</b><span className="small muted">{d.lojas} lojas cadastradas</span></div>
        <div className="kpi"><small>Candidaturas</small><b>{d.candidaturas}</b><span className="small muted">+{d.candidaturas_7d} em 7 dias</span></div>
        <div className="kpi"><small>Currículos em PDF</small><b>{d.com_cv}</b><span className="small muted">{d.lojistas} usuários de lojas e setores</span></div>
      </div>
      <Armazenamento />
      <div className="grid-2">
        <div className="cartao">
          <div className="cartao-titulo"><span className="marca" /><h2>Candidatos por área de interesse</h2></div>
          <div className="barras">{d.por_area.map((a) => (
            <div key={a.nome} className="barra-linha"><span>{a.nome}</span><span className="trilho"><i style={{ width: `${(a.total / maxArea) * 100}%` }} /></span><b>{a.total}</b></div>))}</div>
        </div>
        <div className="cartao">
          <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Funil das candidaturas</h2></div>
          {d.por_status.length === 0 ? <Vazio>Sem candidaturas ainda.</Vazio> :
            <div className="barras">{d.por_status.map((a) => (
              <div key={a.status} className="barra-linha"><span>{STATUS_NOMES[a.status] || a.status}</span><span className="trilho"><i style={{ width: `${(a.total / maxStatus) * 100}%`, background: 'var(--ocre)' }} /></span><b>{a.total}</b></div>))}</div>}
        </div>
      </div>
    </>
  )
}

// ------------------------------------------------------------------ lojas
function Lojas() {
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get('/admin/lojas'))
  const [ed, setEd] = useState(null)
  const [del, setDel] = useState(null)
  const [erro, setErro] = useState('')
  if (carregando && !dados) return <Carregando />
  const salvar = async () => {
    setErro('')
    try { ed.id ? await api.put(`/admin/lojas/${ed.id}`, ed) : await api.post('/admin/lojas', ed); setEd(null); toast('Loja salva.'); recarregar() }
    catch (e) { setErro(e.message) }
  }
  return (
    <>
      <div className="cabecalho"><h1>Lojas e setores internos</h1><span className="spacer" />
        <button className="btn sec" onClick={() => setEd({ nome: '', segmento: 'Setor interno', luc: '', contato: '', ativo: true, tipo: 'setor' })}>+ Novo setor</button>
        <button className="btn" onClick={() => setEd({ nome: '', segmento: '', luc: '', contato: '', ativo: true, tipo: 'loja' })}>+ Nova loja</button></div>
      {dados.length === 0 ? <Vazio>Cadastre as lojas do shopping para vincular vagas e lojistas.</Vazio> : (
        <div className="cartao tabela-wrap"><table className="tabela">
          <thead><tr><th>Nome</th><th>Tipo</th><th>Segmento</th><th>LUC</th><th>Vagas abertas</th><th>Usuários</th><th /></tr></thead>
          <tbody>{dados.map((l) => (
            <tr key={l.id} style={{ opacity: l.ativo ? 1 : .5 }}>
              <td><b>{l.nome}</b>{!l.ativo && <span className="tag" style={{ marginLeft: 6 }}>inativa</span>}<div className="small muted">{l.contato}</div></td>
              <td><span className={'tag ' + (l.tipo === 'setor' ? 'navy' : 'teal')}>{l.tipo === 'setor' ? 'Setor interno' : 'Loja'}</span></td>
              <td>{l.segmento}</td><td>{l.luc}</td><td>{l.vagas_abertas}</td><td>{l.usuarios}</td>
              <td className="row" style={{ justifyContent: 'flex-end' }}>
                <button className="btn ghost sm" onClick={() => setEd({ ...l, ativo: !!l.ativo })}>Editar</button>
                <button className="btn ghost sm" onClick={() => setDel(l)}>Excluir</button></td>
            </tr>))}</tbody></table></div>)}
      {ed && <Modal titulo={(ed.id ? 'Editar ' : 'Novo(a) ') + (ed.tipo === 'setor' ? 'setor' : 'loja')} onFechar={() => setEd(null)} largura={560}
        rodape={<><button className="btn sec" onClick={() => setEd(null)}>Cancelar</button><button className="btn" onClick={salvar}>Salvar</button></>}>
        <div className="grid-2">
          <Campo label="Nome *"><input className="input" value={ed.nome} onChange={(e) => setEd({ ...ed, nome: e.target.value })} /></Campo>
          <Campo label="Tipo"><select className="input" value={ed.tipo || 'loja'} onChange={(e) => setEd({ ...ed, tipo: e.target.value })}><option value="loja">Loja</option><option value="setor">Setor interno do shopping</option></select></Campo>
          <Campo label="Segmento"><input className="input" placeholder="Moda, alimentação…" value={ed.segmento || ''} onChange={(e) => setEd({ ...ed, segmento: e.target.value })} /></Campo>
          <Campo label="LUC / piso"><input className="input" value={ed.luc || ''} onChange={(e) => setEd({ ...ed, luc: e.target.value })} /></Campo>
        </div>
        <Campo label="Contato (responsável, telefone)"><input className="input" value={ed.contato || ''} onChange={(e) => setEd({ ...ed, contato: e.target.value })} /></Campo>
        {ed.id && <label className="check"><input type="checkbox" checked={ed.ativo} onChange={(e) => setEd({ ...ed, ativo: e.target.checked })} />Loja ativa</label>}
        <Alerta>{erro}</Alerta>
      </Modal>}
      {del && <Confirmar titulo="Excluir loja" perigo botao="Excluir" onFechar={() => setDel(null)}
        texto={`Excluir "${del.nome}"? As vagas passam a aparecer como da administração e os lojistas ficam sem loja. Prefira desativar se houver histórico.`}
        onConfirmar={async () => { await api.del(`/admin/lojas/${del.id}`); setDel(null); recarregar() }} />}
    </>
  )
}

// ------------------------------------------------------------------ usuários
function Usuarios() {
  const toast = useToast()
  const { opcoes, usuario } = useAuth()
  const { dados, carregando, recarregar } = useDados(() => api.get('/admin/usuarios'))
  const { dados: lojas } = useDados(() => api.get('/admin/lojas'))
  const [ed, setEd] = useState(null)
  const [erro, setErro] = useState('')
  const [senha, setSenha] = useState(null)
  const [del, setDel] = useState(null)
  if (carregando && !dados) return <Carregando />
  const salvar = async () => {
    setErro('')
    try {
      const r = ed.id ? await api.put(`/admin/usuarios/${ed.id}`, ed) : await api.post('/admin/usuarios', ed)
      setEd(null); recarregar()
      if (r.senha_provisoria) setSenha({ email: r.email, senha: r.senha_provisoria }); else toast('Usuário salvo.')
    } catch (e) { setErro(e.message) }
  }
  return (
    <>
      <div className="cabecalho"><h1>Usuários da equipe</h1><span className="spacer" />
        <button className="btn" onClick={() => setEd({ nome: '', email: '', role: 'lojista', loja_id: '', ver_banco: false, pode_publicar: false, area_ids: [], ativo: true })}>+ Novo usuário</button></div>
      <Alerta tipo="info"><b>Lojistas</b> veem as candidaturas das vagas da própria loja. <b>Setores internos</b> (Comercial, Marketing, Administrativo, Estacionamento…) consultam o banco de talentos e podem importar PDFs. Com <b>acesso ao banco</b>, a consulta é limitada às áreas marcadas (nenhuma marcada = todas). Somente candidatos usam código por e-mail no login.</Alerta>
      <div className="cartao tabela-wrap" style={{ marginTop: 16 }}><table className="tabela">
        <thead><tr><th>Nome</th><th>Perfil</th><th>Loja / setor</th><th>Permissões</th><th>Último acesso</th><th /></tr></thead>
        <tbody>{dados.map((u) => (
          <tr key={u.id} style={{ opacity: u.ativo ? 1 : .5 }}>
            <td><b>{u.nome}</b><div className="small muted">{u.email}</div></td>
            <td><span className={'tag ' + ({ admin: 'navy', lojista: 'teal', interno: 'amarelo' }[u.role])}>{{ admin: 'Administrador', lojista: 'Lojista', interno: 'Setor interno' }[u.role]}</span>{!u.ativo && <span className="tag" style={{ marginLeft: 4 }}>inativo</span>}</td>
            <td>{u.loja_nome || '—'}</td>
            <td className="small">{u.role === 'admin' ? 'Acesso total' : <>
              {u.role === 'interno' && <>Importa PDFs<br /></>}{u.pode_publicar ? 'Publica vagas' : 'Só visualiza vagas'}<br />
              {u.ver_banco ? `Banco: ${u.area_ids.length ? u.area_ids.map((a) => opcoes?.areas.find((x) => x.id === a)?.nome).filter(Boolean).join(', ') : 'todas as áreas'}` : 'Sem acesso ao banco'}</>}</td>
            <td className="small">{u.ultimo_login ? dataHoraBR(u.ultimo_login) : 'Nunca acessou'}</td>
            <td><div className="row" style={{ justifyContent: 'flex-end', gap: 4 }}>
              <button className="btn ghost sm" onClick={() => setEd({ ...u, loja_id: u.loja_id || '' })}>Editar</button>
              <button className="btn ghost sm" onClick={async () => { const r = await api.post(`/admin/usuarios/${u.id}/nova-senha`); setSenha({ email: u.email, senha: r.senha_provisoria }) }}>Nova senha</button>
              {u.id !== usuario.id && <button className="btn ghost sm" onClick={() => setDel(u)}>Excluir</button>}
            </div></td>
          </tr>))}</tbody></table></div>

      {ed && <Modal titulo={ed.id ? 'Editar usuário' : 'Novo usuário'} onFechar={() => setEd(null)} largura={640}
        rodape={<><button className="btn sec" onClick={() => setEd(null)}>Cancelar</button><button className="btn" onClick={salvar}>{ed.id ? 'Salvar' : 'Criar e enviar acesso'}</button></>}>
        <div className="grid-2">
          <Campo label="Nome *"><input className="input" value={ed.nome} onChange={(e) => setEd({ ...ed, nome: e.target.value })} /></Campo>
          <Campo label="E-mail *"><input className="input" type="email" disabled={!!ed.id} value={ed.email} onChange={(e) => setEd({ ...ed, email: e.target.value })} /></Campo>
          <Campo label="Perfil"><select className="input" value={ed.role} onChange={(e) => setEd({ ...ed, role: e.target.value, loja_id: '', ver_banco: e.target.value === 'interno' ? true : ed.ver_banco })}>
            <option value="lojista">Lojista</option><option value="interno">Setor interno do shopping</option><option value="admin">Administrador (acesso total)</option></select></Campo>
          {ed.role !== 'admin' && <Campo label={ed.role === 'interno' ? 'Setor *' : 'Loja *'}><select className="input" value={ed.loja_id} onChange={(e) => setEd({ ...ed, loja_id: e.target.value })}>
            <option value="">Selecione…</option>{lojas?.filter((l) => l.ativo && (ed.role === 'interno' ? l.tipo === 'setor' : l.tipo !== 'setor')).map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}</select></Campo>}
        </div>
        {ed.role !== 'admin' && <>
          <label className="check"><input type="checkbox" checked={ed.pode_publicar} onChange={(e) => setEd({ ...ed, pode_publicar: e.target.checked })} />Pode publicar e editar vagas {ed.role === 'interno' ? 'do setor' : 'da loja'}</label>
          <label className="check"><input type="checkbox" checked={ed.ver_banco} onChange={(e) => setEd({ ...ed, ver_banco: e.target.checked })} />Pode consultar o banco de talentos</label>
          {ed.ver_banco && <Campo label="Áreas que pode consultar no banco" ajuda="Nenhuma selecionada = todas as áreas.">
            <Chips opcoes={(opcoes?.areas || []).map((a) => ({ valor: a.id, label: a.nome }))} valor={ed.area_ids} onChange={(v) => setEd({ ...ed, area_ids: v })} /></Campo>}
        </>}
        {ed.id && ed.id !== usuario.id && <label className="check"><input type="checkbox" checked={ed.ativo} onChange={(e) => setEd({ ...ed, ativo: e.target.checked })} />Usuário ativo</label>}
        {!ed.id && <p className="small muted" style={{ margin: 0 }}>Uma senha provisória será gerada e enviada por e-mail. No primeiro acesso o usuário define a própria senha.</p>}
        <Alerta>{erro}</Alerta>
      </Modal>}
      {senha && <Modal titulo="Senha provisória" onFechar={() => setSenha(null)} largura={480} rodape={<button className="btn" onClick={() => setSenha(null)}>Fechar</button>}>
        <p style={{ margin: 0 }}>Enviada para <b>{senha.email}</b>. Ela aparece só desta vez:</p>
        <code style={{ fontSize: '1.4rem', background: 'var(--fundo)', padding: '12px 16px', borderRadius: 4, userSelect: 'all' }}>{senha.senha}</code>
      </Modal>}
      {del && <Confirmar titulo="Excluir usuário" perigo botao="Excluir" onFechar={() => setDel(null)} texto={`Excluir o acesso de ${del.nome}?`}
        onConfirmar={async () => { await api.del(`/admin/usuarios/${del.id}`); setDel(null); recarregar() }} />}
    </>
  )
}

// ------------------------------------------------------------------ áreas
function Areas() {
  const { dados, carregando, recarregar } = useDados(() => api.get('/admin/areas'))
  const [nome, setNome] = useState('')
  const [erro, setErro] = useState('')
  if (carregando && !dados) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Áreas de interesse</h1></div>
      <p className="muted">As áreas organizam as vagas, os interesses dos candidatos e as permissões de consulta dos lojistas.</p>
      <form className="row" style={{ marginBottom: 16 }} onSubmit={async (e) => {
        e.preventDefault(); setErro('')
        try { await api.post('/admin/areas', { nome }); setNome(''); recarregar() } catch (e) { setErro(e.message) }
      }}><input className="input" style={{ maxWidth: 360 }} placeholder="Nova área" value={nome} onChange={(e) => setNome(e.target.value)} /><button className="btn">Adicionar</button></form>
      <Alerta>{erro}</Alerta>
      <div className="cartao tabela-wrap"><table className="tabela"><thead><tr><th>Área</th><th>Candidatos interessados</th><th>Situação</th><th /></tr></thead>
        <tbody>{dados.map((a) => <tr key={a.id} style={{ opacity: a.ativo ? 1 : .5 }}><td><b>{a.nome}</b></td><td>{a.candidatos}</td><td>{a.ativo ? 'Ativa' : 'Oculta'}</td>
          <td><button className="btn ghost sm" onClick={async () => { await api.put(`/admin/areas/${a.id}`, { ativo: !a.ativo }); recarregar() }}>{a.ativo ? 'Ocultar' : 'Reativar'}</button></td></tr>)}</tbody></table></div>
    </>
  )
}

// ------------------------------------------------------------------ auditoria
const ACOES = { login: 'Login', limpeza_nao_curriculos: 'Apagou não-currículos', encerrou_processo: 'Encerrou processo da vaga', importar_email: 'Buscou currículos no e-mail', compactou_pdfs: 'Compactou PDFs', revisou_cvs: 'Revisou currículos', config_avisos: 'Configurou avisos', avisos_vaga: 'Enviou avisos da vaga', disponibilizou_cv: 'Disponibilizou currículo', removeu_acesso_cv: 'Removeu acesso a currículo', teste_smtp: 'Teste de e-mail', importou_zip: 'Importou ZIP', importou_cv: 'Importou PDF', reanalisou_cvs: 'Reanalisou PDFs', visualizou_perfil: 'Visualizou perfil', baixou_cv: 'Abriu currículo', busca_banco: 'Busca no banco', exportou_csv: 'Exportou CSV',
  status_candidatura: 'Mudou situação', vaga_criada: 'Criou vaga', vaga_editada: 'Editou vaga', vaga_excluida: 'Excluiu vaga', usuario_criado: 'Criou usuário',
  usuario_editado: 'Editou usuário', usuario_excluido: 'Excluiu usuário', senha_resetada: 'Gerou nova senha', loja_criada: 'Criou loja', loja_editada: 'Editou loja',
  loja_excluida: 'Excluiu loja', candidato_excluido: 'Excluiu candidato', candidato_editado: 'Editou candidato', conta_excluida_pelo_titular: 'Candidato excluiu a conta', trocou_senha: 'Trocou senha' }

function Auditoria() {
  const [acao, setAcao] = useState('')
  const [busca, setBusca] = useState('')
  const [pagina, setPagina] = useState(1)
  const b = useAtraso(busca)
  const { dados, carregando } = useDados(() => api.get('/admin/auditoria' + qs({ acao, q: b, pagina })), [acao, b, pagina])
  return (
    <>
      <div className="cabecalho"><h1>Auditoria</h1></div>
      <p className="muted">Registro de acessos a perfis e currículos e de alterações administrativas — base para atender solicitações da LGPD.</p>
      <div className="filtros">
        <input className="input" placeholder="Buscar por usuário ou alvo…" value={busca} onChange={(e) => { setPagina(1); setBusca(e.target.value) }} />
        <select className="input" style={{ maxWidth: 260 }} value={acao} onChange={(e) => { setPagina(1); setAcao(e.target.value) }}>
          <option value="">Todas as ações</option>{Object.entries(ACOES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      {carregando && !dados ? <Carregando /> : (
        <div className="cartao tabela-wrap"><table className="tabela"><thead><tr><th>Data</th><th>Usuário</th><th>Ação</th><th>Alvo</th><th>Detalhe</th><th>IP</th></tr></thead>
          <tbody>{dados.itens.map((a) => <tr key={a.id}><td className="small">{dataHoraBR(a.created_at)}</td><td>{a.user_nome || '—'}</td><td>{ACOES[a.acao] || a.acao}</td>
            <td className="small">{a.alvo}</td><td className="small muted" style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.detalhe}</td><td className="small">{a.ip}</td></tr>)}</tbody></table>
          {dados.total > 50 && <div className="paginacao">
            <button className="btn sec sm" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>← Anterior</button>
            <span className="small">Página {pagina} de {Math.ceil(dados.total / 50)}</span>
            <button className="btn sec sm" disabled={pagina >= Math.ceil(dados.total / 50)} onClick={() => setPagina(pagina + 1)}>Próxima →</button></div>}
        </div>)}
    </>
  )
}


// ------------------------------------------------------------------ teste de e-mail (SMTP)
function TesteEmail() {
  const { dados: c, carregando } = useDados(() => api.get('/admin/email'))
  const [f, setF] = useState(null)
  const [res, setRes] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  if (carregando) return <Carregando />
  const v = f || { host: c.host, porta: String(c.porta), seguranca: c.seguranca }
  const set = (k) => (e) => setF({ ...v, [k]: e.target.value })
  const alterado = v.host !== c.host || v.porta !== String(c.porta) || v.seguranca !== c.seguranca
  const testar = async () => {
    setOcupado(true); setRes(null)
    try { setRes(await api.post('/admin/email/testar', v)) } catch (e) { setRes({ ok: false, etapas: [{ etapa: 'Erro', ok: false, detalhe: e.message }] }) }
    finally { setOcupado(false) }
  }
  return (
    <>
      <div className="cabecalho"><h1>E-mails e avisos</h1></div>
      <AvisosConfig />
      <h2 style={{ margin: '28px 0 6px', fontSize: '1.3rem' }}>Servidor de e-mail (SMTP)</h2>
      <p className="muted" style={{ maxWidth: 760 }}>Os candidatos recebem por e-mail o código de acesso, e a equipe recebe a senha provisória. Use o teste abaixo para conferir o envio — a mensagem vai para <b>{c.destino}</b>.</p>
      {c.somente_log && <Alerta tipo="aviso">MAIL_LOG_ONLY está ativo: os e-mails do sistema só aparecem nos logs. Desative em produção.</Alerta>}
      <div className="cartao" style={{ marginTop: 16 }}>
        <div className="cartao-titulo"><span className="marca" /><h2>Configuração atual (Coolify)</h2></div>
        <dl className="dl">
          <dt>Servidor</dt><dd>{c.host || <i>não definido</i>}</dd>
          <dt>Porta / segurança</dt><dd>{c.porta} · {c.seguranca}</dd>
          <dt>Usuário</dt><dd>{c.usuario || '—'}</dd>
          <dt>Senha</dt><dd>{c.senha_definida ? 'definida' : <b style={{ color: 'var(--erro)' }}>não definida</b>}</dd>
          <dt>Remetente</dt><dd>{c.remetente}</dd>
        </dl>
      </div>
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Enviar e-mail de teste</h2></div>
        <div className="grid-3">
          <Campo label="Servidor SMTP" className="span-2" ajuda="Pode testar outro servidor aqui antes de alterar no Coolify. A senha usada é sempre a do SMTP_PASSWORD."><input className="input" value={v.host} onChange={set('host')} /></Campo>
          <div className="grid-2" style={{ gap: 12 }}>
            <Campo label="Porta"><input className="input" inputMode="numeric" value={v.porta} onChange={set('porta')} /></Campo>
            <Campo label="Segurança"><select className="input" value={v.seguranca} onChange={set('seguranca')}><option value="ssl">SSL (465)</option><option value="starttls">STARTTLS (587)</option><option value="none">Nenhuma</option></select></Campo>
          </div>
        </div>
        <div className="row" style={{ marginTop: 16 }}>
          <button className="btn" onClick={testar} disabled={ocupado}>{ocupado ? 'Testando…' : `Enviar teste para ${c.destino}`}</button>
          {alterado && <button className="btn ghost" onClick={() => setF(null)}>Voltar para a configuração atual</button>}
        </div>
        {res && <div style={{ marginTop: 18 }}>
          <div className="barras" style={{ gap: 6 }}>{res.etapas.map((e, i) => (
            <div key={i} className="row" style={{ alignItems: 'flex-start', gap: 10 }}>
              <span style={{ fontWeight: 700, color: e.ok ? 'var(--ok)' : 'var(--erro)', width: 18 }}>{e.ok ? '✓' : '✗'}</span>
              <div><b>{e.etapa}</b>{e.detalhe && <div className="small muted">{e.detalhe}</div>}</div>
            </div>))}</div>
          <div style={{ marginTop: 14 }}>{res.ok
            ? <Alerta tipo="ok">E-mail enviado! Confira a caixa de entrada (e o spam) de {res.destino}.{alterado && ' Este servidor funcionou: atualize SMTP_HOST / SMTP_PORT / SMTP_SECURITY no Coolify e faça o redeploy.'}</Alerta>
            : <Alerta>O envio falhou na etapa marcada com ✗.</Alerta>}</div>
        </div>}
      </div>
    </>
  )
}

function AvisosConfig() {
  const toast = useToast()
  const { dados, carregando, setDados } = useDados(() => api.get('/admin/avisos'))
  if (carregando) return <Carregando />
  const c = dados.config
  const salvar = async (novo) => {
    const r = await api.put('/admin/avisos', { ...c, ...novo })
    setDados({ ...dados, ...r }); toast('Configuração salva.')
  }
  return (
    <>
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Aviso automático de currículo desatualizado</h2></div>
        <p className="muted" style={{ marginTop: 0 }}>Quando uma vaga é aberta, os candidatos <b>compatíveis com a vaga</b> (mesma área e aderência mínima) cujo currículo não é atualizado há algum tempo recebem um e-mail com o link da vaga, um botão para atualizar o currículo e outro para confirmar que ele continua atual. Todo e-mail tem link para parar de receber avisos.</p>
        <label className="check" style={{ marginBottom: 14 }}><input type="checkbox" checked={c.ativo} onChange={(e) => salvar({ ativo: e.target.checked })} /><b>Enviar avisos automaticamente ao abrir vagas</b></label>
        <div className="grid-3">
          <Campo label="Considerar desatualizado após">
            <div className="chips">{[3, 6, 12].map((m) => <button key={m} type="button" className={'chip ' + (c.meses === m ? 'on' : '')} onClick={() => salvar({ meses: m })}>{m} meses</button>)}</div></Campo>
          <Campo label="Intervalo mínimo entre avisos" ajuda="Para a mesma pessoa, em dias."><select className="input" value={c.intervalo_dias} onChange={(e) => salvar({ intervalo_dias: e.target.value })}>
            {[15, 30, 60, 90].map((d) => <option key={d} value={d}>{d} dias</option>)}</select></Campo>
          <Campo label="Aderência mínima à vaga"><select className="input" value={c.score_min} onChange={(e) => salvar({ score_min: e.target.value })}>
            {[40, 50, 60, 70].map((d) => <option key={d} value={d}>{d}%</option>)}</select></Campo>
        </div>
        <p className="small" style={{ marginBottom: 0 }}><b>{dados.desatualizados}</b> candidato(s) hoje com currículo desatualizado há mais de {c.meses} meses e que aceitam avisos.</p>
        {dados.ultimos.length > 0 && <table className="tabela" style={{ marginTop: 12 }}><thead><tr><th>Últimos envios</th><th>E-mails</th><th>Data</th></tr></thead>
          <tbody>{dados.ultimos.map((u) => <tr key={u.id}><td>{u.titulo}</td><td>{u.total}</td><td className="small">{dataHoraBR(u.ultimo)}</td></tr>)}</tbody></table>}
      </div>
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} /><h2>Análise de currículos</h2></div>
        {dados.ia_ativa
          ? <Alerta tipo="ok">Análise com IA <b>ativa</b>: depois da leitura automática, cada currículo é revisado pela IA (nome próprio, experiências, áreas, setores sugeridos, resumo e pontos fortes).</Alerta>
          : <Alerta tipo="info">Análise automática <b>por regras</b> ativa (lê o currículo inteiro: nome, contato, seções, experiências, cursos, idiomas, áreas e setores sugeridos). Para ativar a análise com IA, adicione a variável <code>ANTHROPIC_API_KEY</code> no Coolify e faça o redeploy.</Alerta>}
      </div>
    </>
  )
}

// ------------------------------------------------------------------ tarefas em segundo plano (progresso)
function useTarefa(id) {
  const [t, setT] = useState(null)
  useEffect(() => {
    if (!id) return undefined
    let vivo = true
    const tick = async () => {
      try { const r = await api.get(`/admin/tarefas/${id}`); if (!vivo) return; setT(r); if (r.status === 'executando') setTimeout(tick, 2000) }
      catch { if (vivo) setTimeout(tick, 4000) }
    }
    tick()
    return () => { vivo = false }
  }, [id])
  return t
}

const mb = (b) => (b >= 1024 * 1024 * 1024 ? `${(b / 1024 / 1024 / 1024).toFixed(2)} GB` : `${(b / 1024 / 1024).toFixed(1)} MB`).replace('.', ',')

function Armazenamento() {
  const { dados, recarregar } = useDados(() => api.get('/admin/armazenamento'))
  const [tid, setTid] = useState(null)
  useEffect(() => { if (dados?.ultima?.status === 'executando' && !tid) setTid(dados.ultima.id) }, [dados]) // eslint-disable-line react-hooks/exhaustive-deps
  const [erro, setErro] = useState('')
  const t = useTarefa(tid)
  useEffect(() => { if (t && t.status !== 'executando') recarregar() }, [t?.status]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!dados) return null
  const r = t?.resultado
  return (
    <div className="cartao" style={{ marginBottom: 18 }}>
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-navy)' }} /><h2>Armazenamento</h2><span className="spacer" />
        <button className="btn sec sm" disabled={t?.status === 'executando'} onClick={async () => { setErro(''); try { setTid((await api.post('/admin/armazenamento/compactar')).tarefa) } catch (e) { setErro(e.message) } }}>
          {t?.status === 'executando' ? 'Compactando…' : 'Compactar arquivos existentes'}</button></div>
      <p style={{ margin: 0 }}><b>{dados.pdfs}</b> currículos em PDF ocupando <b>{mb(dados.pdfs_bytes)}</b> · banco de dados {mb(dados.banco_bytes)}. Todo PDF novo já é reduzido automaticamente ao ser enviado.</p>
      <Alerta>{erro}</Alerta>
      {t && <div style={{ marginTop: 12 }}>
        <Progresso valor={t.total ? Math.round((100 * t.progresso) / t.total) : 0} />
        <p className="small muted" style={{ margin: '6px 0 0' }}>{t.status === 'interrompida' ? 'A compactação foi interrompida (o servidor reiniciou). Clique em "Compactar arquivos existentes" para continuar — os arquivos já reduzidos não são refeitos.' : t.mensagem}{r?.antes ? ` · ${mb(r.antes)} → ${mb(r.depois)} (economia de ${Math.round(100 - (100 * r.depois) / r.antes)}%)` : ''}</p>
      </div>}
    </div>
  )
}

// ------------------------------------------------------------------ buscar currículos numa caixa de e-mail
const ST_EMAIL = { criado: ['Novo no banco', 'teal'], atualizado: ['Atualizado', 'amarelo'], ja_cadastrado: ['Já tinha cadastro', 'navy'], erro: ['Erro', 'laranja'], ignorado: ['Ignorado', ''] }

function BuscarEmail() {
  const { opcoes } = useAuth()
  const { dados: vagas } = useDados(() => api.get('/recrutamento/vagas?status=aberta'))
  const [f, setF] = useState({ host: 'mail.shoppingcarpina.com.br', porta: '993', usuario: '', senha: '', pasta: 'INBOX', desde: '', area_id: '', vaga_id: '' })
  const [pastas, setPastas] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [tid, setTid] = useState(null)
  const [aberto, setAberto] = useState(null)
  const t = useTarefa(tid)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const carregarPastas = async () => {
    setErro(''); setOcupado(true)
    try { const r = await api.post('/admin/email-importar/pastas', f); setPastas(r.pastas) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const iniciar = async () => {
    setErro(''); setOcupado(true)
    try { const r = await api.post('/admin/email-importar', f); setTid(r.tarefa); setF((x) => ({ ...x, senha: '' })) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const r = t?.resultado || {}
  return (
    <>
      <div className="cabecalho"><h1>Buscar currículos em e-mail</h1></div>
      <p className="muted" style={{ maxWidth: 780 }}>Conecte temporariamente a caixa de e-mail onde os currículos chegam. O sistema lê as mensagens <b>sem alterar nada</b> (elas continuam como lidas/não lidas), pega os anexos <b>PDF</b> e <b>ZIP</b>, faz a análise completa e coloca no banco de talentos. Anexos repetidos são pulados. <b>A senha é usada só nesta busca e não fica salva.</b></p>
      <div className="cartao">
        <div className="grid-3">
          <Campo label="Servidor IMAP" className="span-2"><input className="input" value={f.host} onChange={set('host')} /></Campo>
          <Campo label="Porta (SSL)"><input className="input" inputMode="numeric" value={f.porta} onChange={set('porta')} /></Campo>
          <Campo label="E-mail da caixa"><input className="input" type="email" autoComplete="off" value={f.usuario} onChange={set('usuario')} placeholder="rh@shoppingcarpina.com.br" /></Campo>
          <Campo label="Senha do e-mail"><input className="input" type="password" autoComplete="new-password" value={f.senha} onChange={set('senha')} /></Campo>
          <Campo label="Pasta">{pastas
            ? <select className="input" value={f.pasta} onChange={set('pasta')}>{pastas.map((p) => <option key={p}>{p}</option>)}</select>
            : <div className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><input className="input" value={f.pasta} onChange={set('pasta')} /><button className="btn sec sm" disabled={ocupado || !f.usuario || !f.senha} onClick={carregarPastas}>Listar</button></div>}</Campo>
          <Campo label="Somente e-mails desde (opcional)"><input className="input" type="date" value={f.desde} onChange={set('desde')} /></Campo>
          <Campo label="Área (opcional)"><select className="input" value={f.area_id} onChange={set('area_id')}><option value="">Detectar automaticamente</option>{opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}</select></Campo>
          <Campo label="Vincular a uma vaga (opcional)"><select className="input" value={f.vaga_id} onChange={set('vaga_id')}><option value="">Só banco de talentos</option>{vagas?.map((v) => <option key={v.id} value={v.id}>{v.titulo}{v.loja_nome ? ` · ${v.loja_nome}` : ''}</option>)}</select></Campo>
        </div>
        <Alerta>{erro}</Alerta>
        <div className="row" style={{ marginTop: 16 }}>
          <button className="btn" disabled={ocupado || !f.usuario || !f.senha || t?.status === 'executando'} onClick={iniciar}>{ocupado ? 'Conectando…' : 'Buscar currículos'}</button>
          <span className="small muted">Para o Gmail/Outlook use uma "senha de app". Caixas grandes podem levar alguns minutos — pode sair desta tela que a busca continua.</span>
        </div>
      </div>
      {t && <div className="cartao">
        <div className="cartao-titulo"><span className="marca" /><h2>{t.status === 'executando' ? 'Buscando…' : t.status === 'erro' ? 'A busca parou' : 'Busca concluída'}</h2></div>
        <Progresso valor={t.total ? Math.round((100 * t.progresso) / t.total) : (t.status === 'executando' ? 2 : 100)} />
        <p className="small muted">{t.mensagem}</p>
        <div className="kpis">
          <div className="kpi"><small>Mensagens lidas</small><b>{r.mensagens || 0}</b><span className="small muted">{r.anexos || 0} anexos PDF/ZIP</span></div>
          <div className="kpi"><small>Novos no banco</small><b>{r.criado || 0}</b><span className="small muted">{r.atualizado || 0} atualizados</span></div>
          <div className="kpi"><small>Repetidos pulados</small><b>{r.repetido || 0}</b><span className="small muted">{r.ja_cadastrado || 0} já tinham cadastro</span></div>
          <div className="kpi"><small>Não importados</small><b>{(r.erro || 0) + (r.word || 0)}</b><span className="small muted">{r.word || 0} em Word (.doc/.docx)</span></div>
        </div>
        {r.word > 0 && <Alerta tipo="aviso">{r.word} currículo(s) estavam em Word (.doc/.docx). Salve-os como PDF e use <b>Importar PDFs</b>.</Alerta>}
        {r.itens?.length > 0 && <div className="tabela-wrap" style={{ maxHeight: 420, overflowY: 'auto', marginTop: 12 }}><table className="tabela">
          <thead><tr><th>Anexo</th><th>Remetente</th><th>Resultado</th><th>Nome identificado</th><th>Áreas</th></tr></thead>
          <tbody>{r.itens.map((x, i) => (
            <tr key={i} className={x.candidato_id ? 'clicavel' : ''} onClick={() => x.candidato_id && setAberto(x.candidato_id)}>
              <td className="small">{x.arquivo}</td><td className="small">{x.remetente}</td>
              <td><span className={'tag ' + (ST_EMAIL[x.status]?.[1] || '')}>{ST_EMAIL[x.status]?.[0] || x.status}</span>{x.erro && <div className="small" style={{ color: 'var(--erro)' }}>{x.erro}</div>}</td>
              <td><b>{x.nome}</b><div className="small muted">{x.email}</div></td><td className="small">{x.areas?.join(', ')}</td>
            </tr>))}</tbody></table></div>}
      </div>}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => setAberto(null)} />}
    </>
  )
}
