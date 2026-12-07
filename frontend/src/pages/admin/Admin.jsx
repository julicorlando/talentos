import { useEffect, useState } from 'react'
import { ICONES, Icone, Painel } from '../../components/Layout'
import { Alerta, Campo, Carregando, Chips, Confirmar, Modal, Progresso, Vazio, useAtraso, useDados, useToast } from '../../components/ui'
import { api, dataBR, dataHoraBR, qs } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, casar, navegar, useRota } from '../../lib/router'
import { TrocarSenha } from '../candidato/Candidato'
import { BancoTalentos, CandidatoGaveta, ImportarPDFs, ResumoPreferencia, VagaCandidatos, VagasGestao } from '../recrutamento/Recrutamento'

export default function AreaAdmin() {
  const { usuario } = useAuth()
  const { path, query } = useRota()
  const itens = [
    { to: '/admin', grupo: 'Recrutamento', label: 'Visão geral', icone: <Icone d={ICONES.painel} /> },
    { to: '/admin/vagas', grupo: 'Recrutamento', label: 'Vagas', icone: <Icone d={ICONES.vagas} /> },
    { to: '/admin/banco', grupo: 'Recrutamento', label: 'Candidatos', icone: <Icone d={ICONES.banco} /> },
    { to: '/admin/importar', grupo: 'Recrutamento', label: 'Importar PDFs', icone: <Icone d={ICONES.upload} /> },
    { to: '/admin/buscar-email', grupo: 'Recrutamento', label: 'Buscar em e-mail', icone: <Icone d={ICONES.email} /> },
    { to: '/admin/duplicados', grupo: 'Recrutamento', label: 'Duplicados', icone: <Icone d={ICONES.duplicado} /> },
    { to: '/admin/relatorios', grupo: 'Resultados', label: 'Relatórios', icone: <Icone d={ICONES.grafico} /> },
    { to: '/admin/divulgacao', grupo: 'Resultados', label: 'Divulgação', icone: <Icone d={ICONES.megafone} /> },
    { to: '/admin/lojas', grupo: 'Configurações', label: 'Lojas e setores', icone: <Icone d={ICONES.loja} /> },
    { to: '/admin/usuarios', grupo: 'Configurações', label: 'Usuários', icone: <Icone d={ICONES.usuarios} /> },
    { to: '/admin/areas', grupo: 'Configurações', label: 'Áreas', icone: <Icone d={ICONES.tag} /> },
    { to: '/admin/email', grupo: 'Configurações', label: 'E-mails e avisos', icone: <Icone d={ICONES.email} /> },
    { to: '/admin/lgpd', grupo: 'Segurança e dados', label: 'Privacidade (LGPD)', icone: <Icone d={ICONES.cadeado} /> },
    { to: '/admin/backups', grupo: 'Segurança e dados', label: 'Backups', icone: <Icone d={ICONES.backup} /> },
    { to: '/admin/auditoria', grupo: 'Segurança e dados', label: 'Auditoria', icone: <Icone d={ICONES.escudo} /> },
    { to: '/admin/conta', grupo: 'Segurança e dados', label: 'Minha conta', icone: <Icone d={ICONES.conta} /> },
  ]
  let pagina = <VisaoGeral />
  const m = casar('/admin/vagas/:id', path)
  if (m) pagina = <VagaCandidatos id={m.id} base="/admin" />
  else if (path === '/admin/vagas') pagina = <VagasGestao base="/admin" />
  else if (path === '/admin/banco') pagina = <BancoTalentos query={query} key={query.toString()} />
  else if (path === '/admin/importar') pagina = <ImportarPDFs />
  else if (path === '/admin/relatorios') pagina = <Relatorios />
  else if (path === '/admin/duplicados') pagina = <Duplicados />
  else if (path === '/admin/divulgacao') pagina = <Divulgacao />
  else if (path === '/admin/lgpd') pagina = <Lgpd />
  else if (path === '/admin/backups') pagina = <Backups />
  else if (path === '/admin/buscar-email') pagina = <BuscarEmail />
  else if (path === '/admin/lojas') pagina = <Lojas />
  else if (path === '/admin/usuarios') pagina = <Usuarios />
  else if (path === '/admin/areas') pagina = <Areas />
  else if (path === '/admin/auditoria') pagina = <Auditoria />
  else if (path === '/admin/email') pagina = <TesteEmail />
  else if (path === '/admin/conta') pagina = <><div className="cabecalho"><h1>Minha conta</h1></div><ResumoPreferencia /><TrocarSenha /></>
  return <Painel itens={itens} perfilTipo="Administrador" perfilNome={usuario.nome}>{pagina}</Painel>
}

const STATUS_NOMES = { recebida: 'Recebidas', em_analise: 'Em análise', entrevista: 'Entrevista', aprovada: 'Aprovadas', reprovada: 'Não selecionadas', desistiu: 'Desistências' }

const ICONE_PENDENCIA = { aguardando: '⏳', remarcar: '↺', entrevista: '📅', prazo: '⌛', lgpd: '🔒', duplicado: '⧉', backup: '⚠' }

function VisaoGeral() {
  const { dados: d, carregando } = useDados(() => api.get('/admin/painel'))
  if (carregando) return <Carregando />
  const maxArea = Math.max(1, ...d.por_area.map((a) => a.total))
  const maxStatus = Math.max(1, ...d.por_status.map((a) => a.total))
  return (
    <>
      <div className="cabecalho"><h1>Visão geral</h1><span className="spacer" /><Link to="/admin/vagas" className="btn">Gerenciar vagas</Link></div>
      <div className="cartao pendencias">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Para fazer agora</h2></div>
        {d.pendencias.length === 0 ? <p className="muted" style={{ margin: 0 }}>Tudo em dia. Nenhuma candidatura parada, entrevista próxima ou pendência de LGPD e backup.</p> :
          <ul>{d.pendencias.map((p, i) => <li key={i}><Link to={p.link}>
            <span className={'ic ' + p.tipo} aria-hidden="true">{ICONE_PENDENCIA[p.tipo]}</span>
            <span><b>{p.texto}</b><small>{p.detalhe}</small></span><span className="ir" aria-hidden="true">›</span></Link></li>)}</ul>}
      </div>
      <div className="kpis">
        <div className="kpi"><small>Pessoas no banco</small><b>{d.pessoas_banco}</b><span className="small muted">{d.pessoas_banco - d.importados} com conta · {d.importados} importadas</span></div>
        <div className="kpi"><small>Vagas abertas</small><b>{d.vagas_abertas}</b><span className="small muted">{d.lojas} lojas e setores</span></div>
        <div className="kpi"><small>Candidaturas</small><b>{d.candidaturas}</b><span className="small muted">{d.candidaturas_7d} nos últimos 7 dias</span></div>
        <div className="kpi"><small>Entrevistas</small><b>{d.entrevistas_7d}</b><span className="small muted">nos próximos 7 dias</span></div>
      </div>
      <div className="grid-2">
        <div className="cartao">
          <div className="cartao-titulo"><span className="marca" /><h2>Candidatos por área de interesse</h2></div>
          <div className="barras">{d.por_area.map((a) => (
            <div key={a.nome} className="barra-linha"><span>{a.nome}</span><span className="trilho"><i style={{ width: `${(a.total / maxArea) * 100}%` }} /></span><b>{a.total}</b></div>))}</div>
        </div>
        <div className="cartao">
          <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Situação das candidaturas</h2></div>
          {d.por_status.length === 0 ? <Vazio>Sem candidaturas ainda.</Vazio> :
            <div className="barras">{d.por_status.map((a) => (
              <div key={a.status} className="barra-linha"><span>{STATUS_NOMES[a.status] || a.status}</span><span className="trilho"><i style={{ width: `${(a.total / maxStatus) * 100}%`, background: 'var(--ocre)' }} /></span><b>{a.total}</b></div>))}</div>}
          <p className="small" style={{ marginBottom: 0 }}><Link to="/admin/relatorios">Ver relatórios completos</Link></p>
        </div>
      </div>
      <Armazenamento />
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
      <LinkCadastroLojas />
      <CadastrosLoja onMudou={recarregar} />
      {dados.length === 0 ? <Vazio>Cadastre as lojas do shopping para vincular vagas e lojistas.</Vazio> : (
        <div className="cartao tabela-wrap"><table className="tabela">
          <thead><tr><th>Nome</th><th>Tipo</th><th>Segmento</th><th>LUC</th><th>Vagas abertas</th><th>Usuários</th><th /></tr></thead>
          <tbody>{dados.map((l) => (
            <tr key={l.id} style={{ opacity: l.ativo ? 1 : .5 }}>
              <td><b>{l.nome}</b>{l.em_analise > 0 ? <span className="tag laranja" style={{ marginLeft: 6 }}>em análise</span> : !l.ativo && <span className="tag" style={{ marginLeft: 6 }}>inativa</span>}
                {l.origem === 'autocadastro' && <span className="tag" style={{ marginLeft: 6 }} title="Cadastrada pela própria loja pelo link">pelo link</span>}
                <div className="small muted">{[l.contato, l.cnpj && l.cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5')].filter(Boolean).join(' · ')}</div></td>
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
        {ed.tipo !== 'setor' && <div className="grid-2">
          <Campo label="CNPJ"><input className="input" inputMode="numeric" value={ed.cnpj || ''} onChange={(e) => setEd({ ...ed, cnpj: e.target.value })} /></Campo>
          <Campo label="Razão social"><input className="input" value={ed.razao_social || ''} onChange={(e) => setEd({ ...ed, razao_social: e.target.value })} /></Campo>
          <Campo label="Telefone"><input className="input" value={ed.telefone || ''} onChange={(e) => setEd({ ...ed, telefone: e.target.value })} /></Campo>
          <Campo label="E-mail"><input className="input" type="email" value={ed.email || ''} onChange={(e) => setEd({ ...ed, email: e.target.value })} /></Campo>
        </div>}
        {ed.id && <label className="check"><input type="checkbox" checked={ed.ativo} onChange={(e) => setEd({ ...ed, ativo: e.target.checked })} />
          <span>{ed.tipo === 'setor' ? 'Setor ativo' : 'Loja ativa'}{!ed.ativo && <span className="small muted"> — inativa: os usuários dela perdem o acesso e as vagas abertas são pausadas</span>}</span></label>}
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
              {u.role === 'interno' && <>Importa PDFs<br /></>}{u.pode_publicar ? 'Publica vagas' : 'Só visualiza vagas'}<br />{u.gestor_equipe && <>Gerencia a equipe<br /></>}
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
          {ed.role === 'lojista' && <label className="check"><input type="checkbox" checked={!!ed.gestor_equipe} onChange={(e) => setEd({ ...ed, gestor_equipe: e.target.checked })} />Gerencia a equipe da loja (convida e remove pessoas)</label>}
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
const ACOES = { login: 'Login', titular_excluiu_dados: 'Titular pediu exclusão', titular_manteve_dados: 'Titular quis continuar', retencao_excluiu: 'Excluído por inatividade', lgpd_aviso_importados: 'Enviou aviso LGPD', config_lgpd: 'Configurou LGPD', backup_manual: 'Fez backup', baixou_backup: 'Baixou backup', mesclou_perfis: 'Juntou perfis duplicados', agendou_entrevista: 'Agendou entrevista', exportou_relatorio: 'Exportou relatório', limpeza_nao_curriculos: 'Apagou não-currículos', encerrou_processo: 'Encerrou processo da vaga', importar_email: 'Buscou currículos no e-mail', compactou_pdfs: 'Compactou PDFs', revisou_cvs: 'Revisou currículos', config_avisos: 'Configurou avisos', avisos_vaga: 'Enviou avisos da vaga', disponibilizou_cv: 'Disponibilizou currículo', removeu_acesso_cv: 'Removeu acesso a currículo', teste_smtp: 'Teste de e-mail', importou_zip: 'Importou ZIP', importou_cv: 'Importou PDF', reanalisou_cvs: 'Reanalisou PDFs', visualizou_perfil: 'Visualizou perfil', baixou_cv: 'Abriu currículo', busca_banco: 'Busca no banco', exportou_csv: 'Exportou CSV',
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
      <p className="muted" style={{ maxWidth: 780 }}>Conecte temporariamente a caixa de e-mail onde os currículos chegam. O sistema lê as mensagens <b>sem alterar nada</b> (elas continuam como lidas/não lidas), pega os anexos <b>PDF</b>, <b>Word</b> (convertidos em PDF) e <b>ZIP</b>, faz a análise completa e coloca no banco de talentos. Anexos repetidos são pulados. <b>A senha é usada só nesta busca e não fica salva.</b></p>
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
          <div className="kpi"><small>Mensagens lidas</small><b>{r.mensagens || 0}</b><span className="small muted">{r.anexos || 0} anexos PDF/Word/ZIP</span></div>
          <div className="kpi"><small>Novos no banco</small><b>{r.criado || 0}</b><span className="small muted">{r.atualizado || 0} atualizados</span></div>
          <div className="kpi"><small>Repetidos pulados</small><b>{r.repetido || 0}</b><span className="small muted">{r.ja_cadastrado || 0} já tinham cadastro</span></div>
          <div className="kpi"><small>Não importados</small><b>{r.erro || 0}</b><span className="small muted">{r.word || 0} Word convertido(s) em PDF</span></div>
        </div>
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


// ------------------------------------------------------------------ relatórios
const ORIGEM_NOME = { whatsapp: 'WhatsApp', instagram: 'Instagram', facebook: 'Facebook', linkedin: 'LinkedIn', telegram: 'Telegram',
  link: 'Link copiado', google: 'Google', email: 'E-mail', aviso: 'Aviso por e-mail', site: 'Site', direto: 'Acesso direto', outro: 'Outros sites',
  importacao: 'Importação pelo RH', agregador: 'Sites de vagas (Jooble etc.)', rss: 'RSS', cadastro: 'Cadastro no site', importado: 'Importados (PDF/e-mail)' }

function Barras({ itens, rotulo = (i) => i.origem, valor = (i) => i.total }) {
  const max = Math.max(1, ...itens.map(valor))
  if (!itens.length) return <p className="small muted">Sem dados no período.</p>
  return itens.map((i) => <div key={rotulo(i)} className="barra-rel"><span>{ORIGEM_NOME[rotulo(i)] || rotulo(i)}</span>
    <span className="fundo"><i style={{ width: `${(valor(i) / max) * 100}%` }} /></span><b>{valor(i)}</b></div>)
}

function Relatorios() {
  const [dias, setDias] = useState(90)
  const { dados: r, carregando } = useDados(() => api.get(`/admin/relatorios?dias=${dias}`), [dias])
  const pct = (a, b) => (b ? `${Math.round((a / b) * 100)}%` : '—')
  return (
    <>
      <div className="cabecalho"><h1>Relatórios</h1><span className="spacer" />
        <select className="input" style={{ width: 'auto' }} value={dias} onChange={(e) => setDias(Number(e.target.value))} aria-label="Período">
          {[[7, 'Últimos 7 dias'], [30, 'Últimos 30 dias'], [90, 'Últimos 90 dias'], [180, 'Últimos 6 meses'], [365, 'Último ano'], [3650, 'Todo o período']].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <a className="btn sec" href={`/api/admin/relatorios.csv?dias=${dias}`}>Exportar CSV</a></div>
      {carregando || !r ? <Carregando /> : <>
        <div className="kpis">
          <div className="kpi"><small>Candidaturas</small><b>{r.funil.total}</b><span className="small muted">no período</span></div>
          <div className="kpi"><small>Chegaram à entrevista</small><b>{r.funil.entrevista}</b><span className="small muted">{pct(r.funil.entrevista, r.funil.total)} dos inscritos</span></div>
          <div className="kpi"><small>Contratados</small><b>{r.funil.aprovada}</b><span className="small muted">{pct(r.funil.aprovada, r.funil.total)} dos inscritos</span></div>
          <div className="kpi"><small>Tempo até contratar</small><b>{r.tempo_contratacao_dias != null ? `${String(r.tempo_contratacao_dias).replace('.', ',')} dias` : '—'}</b><span className="small muted">média da inscrição à contratação</span></div>
          <div className="kpi"><small>Primeira resposta</small><b>{r.primeira_resposta_dias != null ? `${String(r.primeira_resposta_dias).replace('.', ',')} dias` : '—'}</b><span className="small muted">até o candidato mudar de etapa</span></div>
        </div>
        <div className="grid-2" style={{ marginTop: 18 }}>
          <div className="cartao"><div className="cartao-titulo"><span className="marca" /><h2>Funil do processo seletivo</h2></div>
            <Barras itens={[['Inscritos', r.funil.total], ['Análise do currículo', r.funil.em_analise], ['Entrevista', r.funil.entrevista], ['Proposta', r.funil.proposta], ['Contratados', r.funil.aprovada]].map(([o, t]) => ({ origem: o, total: t }))} />
            <p className="small muted" style={{ marginBottom: 0 }}>{r.funil.reprovada} não selecionado(s) · {r.funil.desistiu} desistência(s) · Entrevistas: {r.entrevistas.agendadas || 0} agendada(s), {r.entrevistas.confirmadas || 0} confirmada(s), {r.entrevistas.realizadas || 0} realizada(s)</p></div>
          <div className="cartao"><div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>De onde vêm as candidaturas</h2></div>
            <Barras itens={r.origem_candidaturas} /></div>
          <div className="cartao"><div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} /><h2>Visitas às vagas por origem</h2></div>
            <Barras itens={r.origem_visitas} /></div>
          <div className="cartao"><div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Novos perfis no banco</h2></div>
            <Barras itens={r.origem_perfis} /></div>
        </div>
        <div className="cartao tabela-wrap" style={{ marginTop: 18 }}>
          <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-navy)' }} /><h2>Por loja / setor</h2></div>
          <table className="tabela"><thead><tr><th>Loja / setor</th><th>Vagas</th><th>Candidaturas</th><th>Entrevistas</th><th>Contratados</th></tr></thead>
            <tbody>{r.por_loja.map((l) => <tr key={l.loja}><td>{l.loja}</td><td>{l.vagas}</td><td>{l.candidaturas}</td><td>{l.entrevistas}</td><td>{l.contratados}</td></tr>)}</tbody></table>
        </div>
        <div className="cartao tabela-wrap" style={{ marginTop: 18 }}>
          <div className="cartao-titulo"><span className="marca" /><h2>Funil por vaga</h2></div>
          {r.vagas.length === 0 ? <Vazio>Nenhuma candidatura no período.</Vazio> :
            <table className="tabela"><thead><tr><th>Vaga</th><th>Viram</th><th>Inscritos</th><th>Análise</th><th>Entrevista</th><th>Proposta</th><th>Contratados</th><th>Conversão</th></tr></thead>
              <tbody>{r.vagas.map((v) => <tr key={v.vaga_id} className="clicavel" onClick={() => navegar(`/admin/vagas/${v.vaga_id}`)}>
                <td><b>{v.titulo}</b><div className="small muted">{v.loja}</div></td><td>{v.visualizacoes}</td><td>{v.total}</td><td>{v.em_analise}</td>
                <td>{v.entrevista}</td><td>{v.proposta}</td><td>{v.aprovada}</td><td>{pct(v.aprovada, v.total)}</td></tr>)}</tbody></table>}
        </div>
      </>}
    </>
  )
}

// ------------------------------------------------------------------ duplicados
function Duplicados() {
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get('/admin/duplicados'))
  const [confirmar, setConfirmar] = useState(null)
  const [aberto, setAberto] = useState(null)
  if (carregando && !dados) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Perfis duplicados</h1></div>
      <p className="muted" style={{ maxWidth: 780 }}>O sistema compara <b>nome completo</b> e <b>telefone</b> e agrupa os perfis que parecem ser da mesma pessoa (por exemplo, importada de um PDF e depois cadastrada no site). Ao <b>juntar</b>, o perfil principal recebe as candidaturas, anotações, marcadores, áreas e os dados que faltavam; o outro é apagado.</p>
      {dados.length === 0 ? <Vazio>Nenhum perfil duplicado encontrado. 🎉</Vazio> : dados.map((g) => {
        const [principal, ...outros] = g.perfis
        return (
          <div key={g.perfis.map((p) => p.id).join('-')} className="cartao">
            <div className="row"><span className="tag amarelo">{g.motivos.join(' + ')}</span><span className="spacer" />
              <button className="btn ghost sm" onClick={async () => { await api.post('/admin/duplicados/ignorar', { ids: g.perfis.map((p) => p.id) }); toast('Marcados como pessoas diferentes.'); recarregar() }}>São pessoas diferentes</button></div>
            <div className="tabela-wrap"><table className="tabela" style={{ marginTop: 8 }}>
              <thead><tr><th>Perfil</th><th>Contato</th><th>Origem</th><th>Candidaturas</th><th>Atualizado</th><th /></tr></thead>
              <tbody>{g.perfis.map((p, i) => <tr key={p.id}>
                <td><button className="link-btn" onClick={() => setAberto(p.id)}><b>{p.nome}</b></button>{i === 0 && <div><span className="tag teal">principal sugerido</span></div>}</td>
                <td className="small">{p.email || 'sem e-mail'}<br />{p.telefone}</td>
                <td className="small">{p.tem_login ? 'Conta no site' : 'Importado (sem senha)'}{p.tem_cv ? ' · PDF' : ''}<br />{p.cidade}</td>
                <td>{p.candidaturas}</td><td className="small">{dataHoraBR(p.updated_at)}</td>
                <td>{i > 0 && <button className="btn sm" onClick={() => setConfirmar({ principal, outro: p })}>Juntar no principal</button>}
                  {i > 0 && !principal.tem_login && !p.tem_login && <button className="btn ghost sm" onClick={() => setConfirmar({ principal: p, outro: principal })}>Usar este como principal</button>}</td>
              </tr>)}</tbody></table></div>
            {outros.some((o) => o.tem_login) && principal.tem_login && <Alerta tipo="aviso">Dois perfis têm conta com senha: peça à pessoa para excluir a conta que não usa.</Alerta>}
          </div>)
      })}
      {confirmar && <Confirmar titulo="Juntar perfis" botao="Juntar" onFechar={() => setConfirmar(null)}
        texto={<>Juntar <b>{confirmar.outro.nome}</b> ({confirmar.outro.email || 'sem e-mail'}) em <b>{confirmar.principal.nome}</b> ({confirmar.principal.email || 'sem e-mail'})? O segundo perfil será apagado depois de transferir os dados.</>}
        onConfirmar={async () => { try { await api.post('/admin/duplicados/mesclar', { principal: confirmar.principal.id, outro: confirmar.outro.id }); toast('Perfis juntados.') } catch (e) { toast(e.message, 'erro') } setConfirmar(null); recarregar() }} />}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => setAberto(null)} onAlterado={recarregar} />}
    </>
  )
}

// ------------------------------------------------------------------ LGPD
function Lgpd() {
  const toast = useToast()
  const { dados: d, carregando, setDados } = useDados(() => api.get('/admin/lgpd'))
  const [ocupado, setOcupado] = useState(false)
  if (carregando || !d) return <Carregando />
  const a = d.ajustes
  const salvar = async (novo) => { setDados(await api.put('/admin/lgpd', novo)); toast('Configuração salva.') }
  return (
    <>
      <div className="cabecalho"><h1>Privacidade (LGPD)</h1></div>
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" /><h2>Aviso aos currículos importados</h2></div>
        <p className="muted" style={{ marginTop: 0 }}>Quem entrou no banco pela importação (PDF, ZIP ou busca no e-mail) recebe um e-mail informando que o currículo está no Banco de Talentos, com três opções: <b>criar senha e atualizar o perfil</b>, <b>continuar no banco</b> ou <b>excluir os dados</b>.</p>
        <div className="kpis">
          <div className="kpi"><small>Aguardando aviso</small><b>{d.importados_pendentes}</b><span className="small muted">importados com e-mail</span></div>
          <div className="kpi"><small>Avisados</small><b>{d.importados_avisados}</b></div>
          <div className="kpi"><small>Confirmaram</small><b>{d.importados_confirmaram}</b><span className="small muted">querem continuar</span></div>
          <div className="kpi"><small>Sem e-mail no PDF</small><b>{d.importados_sem_email}</b><span className="small muted">não dá para avisar</span></div>
        </div>
        <label className="check" style={{ margin: '14px 0' }}><input type="checkbox" checked={a.aviso_auto} onChange={(e) => salvar({ aviso_auto: e.target.checked })} />
          <span><b>Avisar automaticamente</b> todo dia às 10h quem for importado daqui para frente.</span></label>
        {d.importados_pendentes_antigos > 0 && <Alerta tipo="info"><b>{d.importados_pendentes_antigos}</b> currículo(s) importado(s) antes deste recurso ainda não foram avisados. Eles só recebem o e-mail quando você clicar no botão abaixo.</Alerta>}
        <button className="btn" disabled={ocupado || !d.importados_pendentes} onClick={async () => { setOcupado(true); try { const r = await api.post('/admin/lgpd/avisar-importados'); setDados(r); toast(`${r.enviados} e-mail(s) enviado(s).`) } finally { setOcupado(false) } }}>
          Enviar agora para {d.importados_pendentes} pendente(s)</button>
      </div>
      <DecisoesTitulares decisoes={d.decisoes} />
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Tempo de guarda dos dados</h2></div>
        <p className="muted" style={{ marginTop: 0 }}>Perfis <b>sem nenhuma atividade</b> (login, atualização, candidatura ou confirmação) pelo prazo abaixo são <b>excluídos automaticamente</b>, com o currículo. Quem tem e-mail recebe um aviso <b>30 dias antes</b> com o botão “Quero continuar no banco”. Candidatos em processo seletivo ativo nunca são excluídos.</p>
        <Campo label="Excluir perfis inativos após"><div className="chips">
          {[[12, '12 meses'], [18, '18 meses'], [24, '2 anos'], [36, '3 anos'], [60, '5 anos'], [0, 'Nunca']].map(([m, l]) => <button key={m} type="button" className={'chip ' + (a.retencao_meses === m ? 'on' : '')} onClick={() => salvar({ retencao_meses: m })}>{l}</button>)}</div></Campo>
        {a.retencao_meses > 0 ? <p className="small">Hoje: <b>{d.retencao_avisar}</b> perfil(is) a avisar e <b>{d.retencao_excluir}</b> a excluir. A rotina roda todo dia às 4h.</p>
          : <Alerta tipo="aviso">Sem prazo de guarda, os dados ficam indefinidamente — a LGPD pede que sejam mantidos só enquanto forem necessários.</Alerta>}
        {d.proximos.length > 0 && <table className="tabela"><thead><tr><th>Próximos</th><th>Prazo</th></tr></thead>
          <tbody>{d.proximos.map((p) => <tr key={p.id}><td>{p.nome}</td><td className="small">{dataHoraBR(p.vence)}</td></tr>)}</tbody></table>}
        {(d.retencao_avisar > 0 || d.retencao_excluir > 0) && <button className="btn sec" style={{ marginTop: 12 }} disabled={ocupado}
          onClick={async () => { setOcupado(true); try { const r = await api.post('/admin/lgpd/retencao'); setDados(r); toast(`${r.avisados} aviso(s) enviado(s), ${r.excluidos} perfil(is) excluído(s).`) } finally { setOcupado(false) } }}>Aplicar agora</button>}
      </div>
    </>
  )
}

// ------------------------------------------------------------------ backups
function Backups() {
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get('/admin/backups'))
  const [ocupado, setOcupado] = useState(false)
  if (carregando && !dados) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Backups</h1><span className="spacer" />
        <button className="btn" disabled={ocupado} onClick={async () => { setOcupado(true); try { const r = await api.post('/admin/backups'); toast(`Backup criado: ${r.curriculos} currículo(s) + banco de dados.`); recarregar() } catch (e) { toast(e.message, 'erro') } finally { setOcupado(false) } }}>
          {ocupado ? 'Criando…' : 'Fazer backup agora'}</button></div>
      <Alerta tipo="info">Todo dia às {dados.hora}h o sistema faz um backup completo (<b>banco de dados + todos os currículos</b>) e guarda os <b>{dados.manter} mais recentes</b>. Cada arquivo .zip traz um LEIA-ME com o passo a passo para restaurar.</Alerta>
      {!dados.pasta_externa && <div style={{ marginTop: 12 }}><Alerta tipo="aviso">Os backups estão no <b>mesmo disco</b> do sistema. Para se proteger de falha do servidor, <b>baixe um backup de vez em quando</b> (por exemplo, toda semana) ou monte a variável <code>BACKUP_DIR</code> em outro disco no Coolify.</Alerta></div>}
      {!dados.rotinas && <div style={{ marginTop: 12 }}><Alerta>As rotinas automáticas estão desligadas (ROTINAS=0): só os backups manuais serão feitos.</Alerta></div>}
      <div className="cartao tabela-wrap" style={{ marginTop: 18 }}>
        {dados.itens.length === 0 ? <Vazio>Nenhum backup ainda. Clique em “Fazer backup agora”.</Vazio> :
          <table className="tabela"><thead><tr><th>Backup</th><th>Data</th><th>Tamanho</th><th /></tr></thead>
            <tbody>{dados.itens.map((b) => <tr key={b.nome}><td className="small">{b.nome}</td><td>{dataHoraBR(b.quando)}</td><td>{mb(b.bytes)}</td>
              <td><a className="btn sec sm" href={`/api/admin/backups/${b.nome}`}>Baixar</a></td></tr>)}</tbody></table>}
      </div>
    </>
  )
}


const DECISAO = {
  titular_excluiu_dados: ['Pediu exclusão', 'laranja'],
  titular_manteve_dados: ['Quer continuar', 'verde'],
  retencao_excluiu: ['Excluído por inatividade', 'navy'],
}

function DecisoesTitulares({ decisoes }) {
  const [filtro, setFiltro] = useState('')
  const lista = filtro ? decisoes.filter((x) => x.acao === filtro) : decisoes
  const n = (a) => decisoes.filter((x) => x.acao === a).length
  return (
    <div className="cartao">
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Respostas dos titulares</h2></div>
      <p className="muted" style={{ marginTop: 0 }}>Quem clicou nos links do e-mail e quem foi excluído por inatividade. Guardamos só o nome e o e-mail mascarado, como comprovação de que o pedido foi atendido (o perfil e o currículo são apagados).</p>
      <div className="chips" style={{ marginBottom: 10 }}>
        <button type="button" className={'chip ' + (!filtro ? 'on' : '')} onClick={() => setFiltro('')}>Todas ({decisoes.length})</button>
        {Object.entries(DECISAO).map(([k, [l]]) => <button key={k} type="button" className={'chip ' + (filtro === k ? 'on' : '')} onClick={() => setFiltro(k)}>{l} ({n(k)})</button>)}
      </div>
      {lista.length === 0 ? <Vazio>Nenhuma resposta ainda.</Vazio> :
        <div className="tabela-wrap"><table className="tabela"><thead><tr><th>Pessoa</th><th>Decisão</th><th>Quando</th></tr></thead>
          <tbody>{lista.map((x, i) => <tr key={i}><td>{x.quem}</td><td><span className={'tag ' + DECISAO[x.acao][1]}>{DECISAO[x.acao][0]}</span></td><td className="small">{dataHoraBR(x.quando)}</td></tr>)}</tbody></table></div>}
    </div>
  )
}


// ------------------------------------------------------------------ divulgação nas buscas de emprego
function Copiavel({ valor }) {
  const toast = useToast()
  return <span className="row" style={{ gap: 6, flexWrap: 'nowrap' }}><code style={{ wordBreak: 'break-all' }}>{valor}</code>
    <button className="btn ghost sm" onClick={() => { navigator.clipboard?.writeText(valor); toast('Copiado.') }}>Copiar</button></span>
}

function Passo({ feito, titulo, children }) {
  return <div style={{ display: 'grid', gridTemplateColumns: '28px 1fr', gap: 10, padding: '12px 0', borderTop: '1px solid var(--borda)' }}>
    <span aria-label={feito ? 'feito' : 'pendente'} style={{ fontSize: 20, lineHeight: 1 }}>{feito ? '✅' : '⬜'}</span>
    <div><b>{titulo}</b><div className="small" style={{ marginTop: 4 }}>{children}</div></div></div>
}

function Divulgacao() {
  const toast = useToast()
  const { dados: d, carregando, recarregar } = useDados(() => api.get('/admin/divulgacao'))
  const [ocupado, setOcupado] = useState(false)
  if (carregando || !d) return <Carregando />
  const dominio = d.url.replace(/^https?:\/\//, '')
  return (
    <>
      <div className="cabecalho"><h1>Divulgação nas buscas de emprego</h1><span className="spacer" />
        <button className="btn" disabled={ocupado || !d.vagas_publicadas} onClick={async () => { setOcupado(true); try { const r = await api.post('/admin/divulgacao/notificar'); toast(`${r.enviadas} vaga(s) enviada(s) aos buscadores.`); setTimeout(recarregar, 4000) } finally { setOcupado(false) } }}>
          Avisar buscadores agora</button></div>
      <div className="kpis">
        <div className="kpi"><small>Vagas publicadas</small><b>{d.vagas_publicadas}</b><span className="small muted">abertas e no prazo</span></div>
        <div className="kpi"><small>Google (aviso imediato)</small><b>{d.canais.google ? 'Ligado' : 'Desligado'}</b><span className="small muted">{d.canais.google ? d.google_conta : 'veja o passo 3'}</span></div>
        <div className="kpi"><small>Bing e outros (IndexNow)</small><b>{d.canais.indexnow ? 'Ligado' : 'Desligado'}</b><span className="small muted">automático, sem cadastro</span></div>
      </div>
      <Alerta tipo="info">Toda vaga aberta já sai pronta para o <b>Google Empregos</b> (dados estruturados com cargo, salário, turno, escolaridade e o endereço do shopping) e o site se apresenta como <b>“vagas de emprego em {d.endereco.cidade} - {d.endereco.uf} e região”</b> — {d.regiao}. Quando uma vaga abre, muda, pausa, vence ou é encerrada, o sistema avisa os buscadores na hora.</Alerta>

      <div className="cartao" style={{ marginTop: 18 }}>
        <div className="cartao-titulo"><span className="marca" /><h2>Passo a passo (uma vez só)</h2></div>
        <Passo feito={d.verificacao.google} titulo="1. Google Search Console — dizer ao Google que o site é seu">
          Entre em <a href="https://search.google.com/search-console" target="_blank" rel="noreferrer">search.google.com/search-console</a>, adicione a propriedade <b>Prefixo do URL</b> <code>{d.url}</code> e escolha a verificação por <b>Tag HTML</b>. Copie só o código do <code>content="..."</code> e cadastre no Coolify a variável <code>GOOGLE_SITE_VERIFICATION</code>. Depois do deploy, clique em Verificar e, em <b>Sitemaps</b>, envie: <Copiavel valor={d.feeds.sitemap} />
        </Passo>
        <Passo feito={d.verificacao.bing} titulo="2. Bing Webmaster Tools (Bing, DuckDuckGo, Copilot)">
          Em <a href="https://www.bing.com/webmasters" target="_blank" rel="noreferrer">bing.com/webmasters</a> dá para <b>importar do Google Search Console</b> com um clique (depois do passo 1). Se preferir verificar por tag, use a variável <code>BING_SITE_VERIFICATION</code>. O aviso imediato (IndexNow) já funciona sem esse cadastro.
        </Passo>
        <Passo feito={d.canais.google} titulo="3. Aviso imediato ao Google (Indexing API) — opcional, recomendado">
          Faz a vaga aparecer no Google em minutos, em vez de dias. No <a href="https://console.cloud.google.com/" target="_blank" rel="noreferrer">Google Cloud Console</a>: crie um projeto → ative a <b>Web Search Indexing API</b> → crie uma <b>conta de serviço</b> e baixe a chave <b>JSON</b>. No Search Console, em Configurações → Usuários e permissões, adicione o e-mail da conta de serviço como <b>Proprietário</b>. Cole o conteúdo do JSON na variável <code>GOOGLE_INDEXING_JSON</code> do Coolify (marque como segredo) e faça o deploy.
        </Passo>
        <Passo feito={false} titulo="4. Sites que juntam vagas (Jooble, Talent.com, Careerjet)">
          Eles leem o arquivo de vagas abaixo e publicam de graça (com opção paga para destaque). Envie o endereço abaixo: no <a href="https://br.jooble.org/how-jooble-works" target="_blank" rel="noreferrer">Jooble</a> (botão para empresas, com plano gratuito), no <a href="https://www.talent.com/integrations" target="_blank" rel="noreferrer">Talent.com</a> (integração por arquivo XML) e, no <a href="https://www.careerjet.com.br/" target="_blank" rel="noreferrer">Careerjet</a>, pelo formulário de contato.
          <div style={{ marginTop: 6 }}><Copiavel valor={d.feeds.xml} /></div>
          As candidaturas que vierem desses sites aparecem em Relatórios como “Sites de vagas”.
        </Passo>
        <Passo feito={false} titulo="5. Indeed">
          Desde 31/03/2026 o Indeed só aceita arquivos de vagas gratuitos de sistemas de recrutamento integrados a ele. Ele continua lendo sozinho páginas públicas de vagas, e as nossas já estão no formato que ele entende. Para garantir, dá para publicar as vagas mais importantes direto no <a href="https://br.indeed.com/hire" target="_blank" rel="noreferrer">Indeed para empresas</a> (grátis), com o link da vaga do site.
        </Passo>
        <Passo feito={!!d.endereco.rua} titulo="Endereço usado nas vagas">
          {d.endereco.rua}, {d.endereco.cidade} - {d.endereco.uf}, CEP {d.endereco.cep}. Para mudar, use as variáveis <code>ENDERECO_RUA</code> e <code>ENDERECO_CEP</code>.
        </Passo>
      </div>

      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Endereços para divulgação</h2></div>
        <table className="tabela"><tbody>
          <tr><td>Mapa do site (Google, Bing)</td><td><Copiavel valor={d.feeds.sitemap} /></td></tr>
          <tr><td>Arquivo de vagas (Jooble e outros)</td><td><Copiavel valor={d.feeds.xml} /></td></tr>
          <tr><td>RSS (leitores de notícias, automações)</td><td><Copiavel valor={d.feeds.rss} /></td></tr>
        </tbody></table>
        <p className="small muted" style={{ marginBottom: 0 }}>Teste como o Google vê uma vaga em <a href="https://search.google.com/test/rich-results" target="_blank" rel="noreferrer">Teste de pesquisa aprimorada</a> (cole o link de uma vaga aberta de {dominio}).</p>
      </div>

      <div className="cartao tabela-wrap">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-navy)' }} /><h2>Últimos avisos aos buscadores</h2></div>
        {d.ultimos.length === 0 ? <Vazio>Nenhum aviso ainda. Eles são enviados quando uma vaga abre, muda ou sai do ar.</Vazio> :
          <table className="tabela"><thead><tr><th>Quando</th><th>Buscador</th><th>Vaga</th><th>Situação</th></tr></thead>
            <tbody>{d.ultimos.map((u, i) => <tr key={i}><td className="small">{dataHoraBR(u.created_at)}</td><td>{u.canal === 'google' ? 'Google' : 'IndexNow (Bing etc.)'}</td>
              <td className="small">{u.url.replace(d.url, '')} · {u.acao}</td>
              <td>{u.ok ? <span className="tag verde">aceito</span> : <span className="tag laranja" title={u.resposta}>falhou</span>}</td></tr>)}</tbody></table>}
      </div>
    </>
  )
}


// ------------------------------------------------------------------ link de cadastro para lojas
function LinkCadastroLojas() {
  const toast = useToast()
  const { dados, carregando, setDados } = useDados(() => api.get('/admin/convite-loja'))
  const [dias, setDias] = useState(30)
  const [ocupado, setOcupado] = useState(false)
  if (carregando || !dados) return null
  const c = dados.convite
  const ativo = c?.valido
  const msg = `Olá! A sua loja já pode publicar vagas no Banco de Talentos do Shopping Carpina. Faça o cadastro por este link: ${dados.url}`
  return (
    <div className="cartao link-lojas">
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} /><h2>Link de cadastro para lojistas</h2></div>
      <p className="muted" style={{ marginTop: 0 }}>Envie o link às lojas. Cada uma cadastra os dados e o responsável; o sistema confere o CNPJ na Receita e libera na hora quando tudo confere. Nos outros casos, o cadastro aparece abaixo para você aprovar.</p>
      {ativo ? <>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <input className="input" readOnly value={dados.url} onFocus={(e) => e.target.select()} aria-label="Link de cadastro" />
          <button className="btn sec" onClick={() => { navigator.clipboard?.writeText(dados.url); toast('Link copiado.') }}>Copiar</button>
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <a className="btn sm" href={`https://wa.me/?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer">Enviar pelo WhatsApp</a>
          <span className="small muted">Válido até {dataBR(c.expira_em)}.</span><span className="spacer" />
          <button className="btn ghost sm" disabled={ocupado} onClick={async () => { setOcupado(true); try { setDados(await api.del('/admin/convite-loja')); toast('Link desativado.') } finally { setOcupado(false) } }}>Desativar link</button>
        </div>
        <p className="small muted" style={{ marginBottom: 0 }}>Gerar um link novo desativa o anterior.</p>
      </> : <div className="row">
        {c && !c.valido && <span className="small muted">O último link expirou.</span>}
        <select className="input" style={{ width: 'auto' }} value={dias} onChange={(e) => setDias(Number(e.target.value))} aria-label="Validade do link">
          {[7, 15, 30, 60, 90].map((d) => <option key={d} value={d}>Válido por {d} dias</option>)}</select>
        <button className="btn" disabled={ocupado} onClick={async () => { setOcupado(true); try { setDados(await api.post('/admin/convite-loja', { dias })); toast('Link gerado.') } finally { setOcupado(false) } }}>Gerar link</button>
      </div>}
    </div>
  )
}

const STATUS_CAD = { pendente: ['Aguardando análise', 'laranja'], aprovado_auto: ['Aprovado automaticamente', 'verde'], aprovado: ['Aprovado', 'verde'], reprovado: ['Reprovado', ''] }

function CadastrosLoja({ onMudou }) {
  const toast = useToast()
  const { dados, recarregar } = useDados(() => api.get('/admin/cadastros-loja'))
  const [reprovar, setReprovar] = useState(null)
  const [motivo, setMotivo] = useState('')
  const [todos, setTodos] = useState(false)
  if (!dados || dados.length === 0) return null
  const pend = dados.filter((c) => c.status === 'pendente')
  const lista = todos ? dados : pend.length ? pend : dados.slice(0, 3)
  const decidir = async (c, acao, m = '') => {
    try { await api.post(`/admin/cadastros-loja/${c.id}/${acao}`, { motivo: m }); toast(acao === 'aprovar' ? 'Cadastro aprovado. O responsável foi avisado por e-mail.' : 'Cadastro reprovado.'); recarregar(); onMudou() }
    catch (e) { toast(e.message, 'erro') }
  }
  return (
    <div className="cartao">
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Cadastros pelo link {pend.length > 0 && <span className="tag laranja">{pend.length} para analisar</span>}</h2>
        <span className="spacer" />{dados.length > lista.length || todos ? <button className="link-btn" onClick={() => setTodos(!todos)}>{todos ? 'Só os pendentes' : `Ver todos (${dados.length})`}</button> : null}</div>
      {lista.map((c) => {
        const [rot, cor] = STATUS_CAD[c.status] || [c.status, '']
        return (
          <div key={c.id} className="cadastro-loja">
            <div className="row" style={{ alignItems: 'flex-start' }}>
              <div style={{ flex: 1, minWidth: 220 }}>
                <b>{c.dados.loja.nome}</b> <span className={'tag ' + cor}>{rot}</span>
                <div className="small muted">CNPJ {c.dados.loja.cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5')} · {c.dados.loja.segmento}{c.dados.loja.luc ? ` · LUC ${c.dados.loja.luc}` : ''}</div>
                <div className="small">{c.dados.responsavel.nome} · {c.dados.responsavel.email} · {c.dados.responsavel.celular}{c.dados.responsavel.cargo ? ` · ${c.dados.responsavel.cargo}` : ''}</div>
                <div className="small muted">{dataHoraBR(c.created_at)}{c.decidido_nome ? ` · decidido por ${c.decidido_nome}` : ''}{c.motivo ? ` · ${c.motivo}` : ''}</div>
              </div>
              {c.status === 'pendente' && <div className="row"><button className="btn sm" onClick={() => decidir(c, 'aprovar')}>Aprovar</button>
                <button className="btn ghost sm" onClick={() => { setReprovar(c); setMotivo('') }}>Reprovar</button></div>}
              {(c.status === 'aprovado_auto' || c.status === 'aprovado') && <button className="btn ghost sm" onClick={() => { setReprovar(c); setMotivo('') }}>Revogar acesso</button>}
            </div>
            {c.analise && <ul className="analise-lista">{c.analise.itens.map((i, n) => <li key={n} className={i.ok === true ? 'ok' : i.ok === false ? 'ruim' : 'duvida'}>{i.texto}</li>)}</ul>}
          </div>)
      })}
      {reprovar && <Modal titulo={`Reprovar — ${reprovar.dados.loja.nome}`} onFechar={() => setReprovar(null)} largura={520} rodape={<>
        <button className="btn sec" onClick={() => setReprovar(null)}>Cancelar</button>
        <button className="btn perigo" onClick={() => { decidir(reprovar, 'reprovar', motivo); setReprovar(null) }}>Reprovar e avisar</button></>}>
        <Campo label="Motivo (vai no e-mail ao responsável)"><textarea className="input" value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: o CNPJ informado não é de uma loja do shopping." /></Campo>
        <p className="small muted">O usuário perde o acesso. Se a loja foi criada por este cadastro e não tem outros usuários, ela é inativada e as vagas são pausadas.</p>
      </Modal>}
    </div>
  )
}
