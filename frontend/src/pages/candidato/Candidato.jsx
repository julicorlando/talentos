import { useEffect, useState } from 'react'
import { EscalaFit } from '../../components/Etapas'
import { ICONES, Icone, Painel } from '../../components/Layout'
import { Alerta, Campo, Carregando, Chips, Confirmar, Progresso, Status, Vazio, useDados, useToast } from '../../components/ui'
import { api, dataBR } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, useRota } from '../../lib/router'
import { VagaCard } from '../public/Home'
import { AnaliseCV } from '../recrutamento/Recrutamento'

const dias = (iso) => (iso ? (Date.now() - new Date(iso).getTime()) / 86400000 : 0)

export default function AreaCandidato() {
  const { usuario } = useAuth()
  const { path } = useRota()
  const itens = [
    { to: '/candidato', label: 'Meu perfil', icone: <Icone d={ICONES.perfil} /> },
    { to: '/candidato/candidaturas', label: 'Minhas candidaturas', icone: <Icone d={ICONES.lista} /> },
    { to: '/candidato/vagas', label: 'Vagas para mim', icone: <Icone d={ICONES.estrela} /> },
    { to: '/candidato/conta', label: 'Conta e privacidade', icone: <Icone d={ICONES.conta} /> },
  ]
  let pagina = <Perfil />
  if (path === '/candidato/candidaturas') pagina = <Candidaturas />
  else if (path === '/candidato/vagas') pagina = <Sugeridas />
  else if (path === '/candidato/conta') pagina = <Conta />
  return <Painel itens={itens} perfilTipo="Candidato" perfilNome={usuario.nome}>{pagina}</Painel>
}

function Perfil() {
  const { opcoes, setUsuario, usuario } = useAuth()
  const toast = useToast()
  const { dados, carregando, setDados } = useDados(() => api.get('/candidato/perfil'))
  const [f, setF] = useState(null)
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [enviandoCv, setEnviandoCv] = useState(false)

  useEffect(() => { if (dados) setF({ ...dados, turnos: dados.turnos_lista }) }, [dados])
  if (carregando || !f || !opcoes) return <Carregando />
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const salvar = async (e) => {
    e.preventDefault(); setErro(''); setSalvando(true)
    try {
      const r = await api.put('/candidato/perfil', f)
      setDados(r); setUsuario({ ...usuario, nome: r.nome }); toast('Perfil salvo!')
    } catch (e) { setErro(e.message) } finally { setSalvando(false) }
  }
  const enviarCv = async (file) => {
    if (!file) return
    setEnviandoCv(true)
    try { const r = await api.upload('/candidato/cv', file); setDados(r); toast('Currículo enviado e analisado! Campos vazios do perfil foram preenchidos.') }
    catch (e) { toast(e.message, 'erro') } finally { setEnviandoCv(false) }
  }

  return (
    <>
    <form onSubmit={salvar}>
      <div className="cabecalho"><h1>Meu perfil</h1><span className="spacer" /><button className="btn" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar perfil'}</button></div>

      {dias(dados.updated_at) > 90 && <div className="alerta aviso" style={{ marginBottom: 18 }}>
        Seu currículo foi atualizado há cerca de <b>{Math.round(dias(dados.updated_at) / 30)} meses</b>. Revise seus dados e o PDF para as lojas verem suas informações mais recentes.
        <div style={{ marginTop: 8 }}><button type="button" className="btn sm sec" onClick={async () => { setDados(await api.post('/candidato/confirmar-atual')); toast('Obrigado! Currículo confirmado como atual.') }}>Meu currículo continua atual</button></div></div>}
      <div className="cartao">
        <div className="row" style={{ marginBottom: 8 }}><b>Perfil {dados.completude}% completo</b><span className="spacer" />
          <span className="small muted">Perfis completos aparecem primeiro na triagem das lojas.</span></div>
        <Progresso valor={dados.completude} />
      </div>

      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" /><h2>Currículo</h2></div>
        <div className="upload">
          <svg className="icone" viewBox="0 0 46 54"><path d="M2 2h30l12 12v38H2z" fill="#fff" stroke="#007879" strokeWidth="2.5" /><path d="M32 2v12h12" fill="none" stroke="#007879" strokeWidth="2.5" /><rect x="8" y="30" width="24" height="10" fill="#E74011" /><text x="11" y="38" fontSize="8" fill="#fff" fontWeight="700">PDF</text></svg>
          <div style={{ flex: 1, minWidth: 200 }}>
            {dados.tem_cv
              ? <><b>{dados.cv_nome_original}</b><div className="small muted">Enviado em {dataBR(dados.cv_enviado_em)} · <a href="/api/candidato/cv" target="_blank" rel="noreferrer">visualizar</a></div></>
              : <><b>Nenhum currículo enviado</b><div className="small muted">PDF ou Word (.docx, .doc) de até 5 MB. Arquivos Word são convertidos em PDF automaticamente.</div></>}
          </div>
          <label className="btn sec">
            {enviandoCv ? 'Enviando…' : dados.tem_cv ? 'Substituir currículo' : 'Enviar currículo'}
            <input type="file" accept=".pdf,.docx,.doc,.odt,.rtf,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/msword" hidden onChange={(e) => enviarCv(e.target.files[0])} />
          </label>
        </div>
        {dados.cv_analise && <div style={{ marginTop: 16 }}><AnaliseCV analise={dados.cv_analise} titulo="O que identificamos no seu currículo" />
          <p className="small muted" style={{ margin: '8px 0 0' }}>Usamos essa leitura automática na triagem das vagas. Revise e complete os campos abaixo.</p></div>}
      </div>

      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" /><h2>Dados pessoais e contato</h2></div>
        <div className="grid-2">
          <Campo label="Nome completo" className="span-2"><input className="input" value={f.nome || ''} onChange={set('nome')} required /></Campo>
          <Campo label="Telefone / celular *"><input className="input" type="tel" placeholder="(81) 9 0000-0000" value={f.telefone || ''} onChange={set('telefone')} /></Campo>
          <Campo label=" "><label className="check" style={{ marginTop: 10 }}><input type="checkbox" checked={!!f.whatsapp} onChange={set('whatsapp')} />Este número tem WhatsApp</label></Campo>
          <Campo label="Cidade *"><input className="input" list="cidades" value={f.cidade || ''} onChange={set('cidade')} />
            <datalist id="cidades"><option value="Carpina" /><option value="Lagoa de Itaenga" /><option value="Paudalho" /><option value="Tracunhaém" /><option value="Nazaré da Mata" /><option value="Lagoa do Carro" /><option value="Limoeiro" /></datalist></Campo>
          <Campo label="Bairro"><input className="input" value={f.bairro || ''} onChange={set('bairro')} /></Campo>
          <Campo label="LinkedIn ou portfólio" className="span-2"><input className="input" placeholder="https://" value={f.linkedin || ''} onChange={set('linkedin')} /></Campo>
        </div>
      </div>

      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Interesses e disponibilidade</h2></div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <Campo label="Áreas de interesse (até 5)">
            <Chips max={5} opcoes={opcoes.areas.map((a) => ({ valor: a.id, label: a.nome }))} valor={f.area_ids} onChange={(v) => setF({ ...f, area_ids: v })} />
          </Campo>
          <Campo label="Turnos disponíveis">
            <Chips opcoes={opcoes.turnos} valor={f.turnos} onChange={(v) => setF({ ...f, turnos: v })} />
          </Campo>
          <div className="grid-2">
            <Campo label="Pretensão salarial (opcional)"><input className="input" placeholder="Ex.: R$ 1.800" value={f.pretensao_salarial || ''} onChange={set('pretensao_salarial')} /></Campo>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingTop: 22 }}>
              <label className="check"><input type="checkbox" checked={!!f.disponibilidade_imediata} onChange={set('disponibilidade_imediata')} />Disponibilidade para começar imediatamente</label>
              <label className="check"><input type="checkbox" checked={!!f.pcd} onChange={set('pcd')} />Sou pessoa com deficiência (PcD) — opcional</label>
            </div>
          </div>
        </div>
      </div>

      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Formação e experiência</h2></div>
        <div className="grid-2">
          <Campo label="Escolaridade *"><select className="input" value={f.escolaridade || ''} onChange={set('escolaridade')}>
            <option value="">Selecione…</option>{opcoes.escolaridades.map((e) => <option key={e.valor} value={e.valor}>{e.label}</option>)}</select></Campo>
          <Campo label="Curso / formação"><input className="input" placeholder="Ex.: Técnico em Administração" value={f.curso || ''} onChange={set('curso')} /></Campo>
          <Campo label="Resumo profissional" className="span-2" ajuda="Conte em poucas linhas quem você é e o que busca."><textarea className="input" maxLength={2000} value={f.resumo || ''} onChange={set('resumo')} /></Campo>
          <div className="span-2"><label className="check"><input type="checkbox" checked={!!f.primeiro_emprego} onChange={set('primeiro_emprego')} />Estou em busca do primeiro emprego</label></div>
          <Campo label="Experiências" className="span-2" ajuda="Empresa, cargo, período e principais atividades."><textarea className="input" style={{ minHeight: 150 }} maxLength={5000} value={f.experiencias || ''} onChange={set('experiencias')} /></Campo>
          <Campo label="Habilidades" className="span-2" ajuda="Separe por vírgulas. Ex.: atendimento ao cliente, caixa, Excel, vendas, inglês básico"><input className="input" value={f.habilidades || ''} onChange={set('habilidades')} /></Campo>
        </div>
      </div>

      <div className="cartao" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <label className="check"><input type="checkbox" checked={!!f.receber_avisos} onChange={set('receber_avisos')} />
          <span><b>Quero receber avisos de novas vagas por e-mail</b> quando abrir uma vaga compatível com meu perfil.</span></label>
        <label className="check"><input type="checkbox" checked={!!f.no_banco} onChange={set('no_banco')} />
          <span><b>Manter meu perfil no banco de talentos.</b> As lojas autorizadas poderão encontrar meu perfil mesmo sem candidatura a uma vaga específica.</span></label>
      </div>

      <div style={{ marginTop: 18 }}><Alerta>{erro}</Alerta></div>
      <div className="row" style={{ marginTop: 18 }}><span className="spacer" /><button className="btn lg" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar perfil'}</button></div>
    </form>
    <JeitoDeTrabalhar inicial={dados.fit_perfil} />
    </>
  )
}

function JeitoDeTrabalhar({ inicial }) {
  const toast = useToast()
  const { dados: eixos } = useDados(() => api.get('/candidato/fit/eixos'))
  const [fit, setFit] = useState(inicial)
  const [salvando, setSalvando] = useState(false)
  if (!eixos) return null
  const completo = eixos.every((e) => fit?.[e.id])
  return (
    <div className="cartao" style={{ marginTop: 18 }}>
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} /><h2>Como você prefere trabalhar</h2></div>
      <p className="small muted" style={{ marginTop: 0 }}>Opcional. Algumas vagas comparam o ambiente da loja com o seu jeito de trabalhar. Não existe resposta certa: seja sincero(a), assim você encontra vagas que combinam com você.</p>
      <EscalaFit eixos={eixos} valor={fit} onChange={setFit} />
      <div className="row" style={{ marginTop: 10 }}><span className="spacer" />
        <button type="button" className="btn sec" disabled={!completo || salvando} onClick={async () => { setSalvando(true); try { await api.put('/candidato/fit', { fit }); toast('Salvo.') } finally { setSalvando(false) } }}>Salvar</button></div>
    </div>
  )
}

const ETAPAS = [['recebida', 'Inscrição'], ['em_analise', 'Análise do currículo'], ['entrevista', 'Entrevista'], ['proposta', 'Proposta'], ['aprovada', 'Contratação']]

function BarraEtapas({ c }) {
  const encerrada = c.status === 'reprovada' || c.status === 'desistiu'
  const idx = Math.max(0, ETAPAS.findIndex(([e]) => e === (c.etapa_alcancada || 'recebida')))
  return (
    <ol className={'etapas' + (encerrada ? ' encerrada' : '') + (c.status === 'aprovada' ? ' sucesso' : '')}>
      {ETAPAS.map(([e, nome], i) => (
        <li key={e} className={i < idx ? 'feita' : i === idx ? 'atual' : ''}>
          <span className="bolinha">{i < idx || c.status === 'aprovada' ? '✓' : i + 1}</span>
          <span className="nome">{nome}</span>
          {c.historico?.[e] && i <= idx && <span className="data">{dataBR(c.historico[e])}</span>}
        </li>))}
    </ol>
  )
}

function Candidaturas() {
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get('/candidato/candidaturas'))
  if (carregando) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Minhas candidaturas</h1><span className="spacer" /><Link to="/vagas" className="btn sec">Ver vagas abertas</Link></div>
      {dados.length === 0 ? <Vazio>Você ainda não se candidatou a nenhuma vaga. Seu perfil já está no banco de talentos — as lojas podem encontrar você.</Vazio> : dados.map((c) => (
        <div key={c.id} className="cartao candidatura">
          <div className="row" style={{ alignItems: 'flex-start' }}>
            <div style={{ flex: 1 }}>
              <Link to={`/vagas/${c.vaga_id}`}><h3 style={{ margin: 0 }}>{c.titulo}</h3></Link>
              <div className="muted small">{c.loja_nome} · inscrição em {dataBR(c.created_at)}</div>
            </div>
            <Status valor={c.status} label={c.status_label} />
          </div>
          <BarraEtapas c={c} />
          {c.entrevistas?.filter((e) => e.status !== 'cancelada').slice(0, 1).map((e) => <EntrevistaCandidato key={e.id} e={e} onMudou={recarregar} />)}
          {c.status === 'reprovada' && <div className="alerta info" style={{ marginTop: 4 }}>
            Obrigado por participar! Desta vez o processo seguiu com outros perfis. <b>Seu currículo continua no banco de talentos</b> e será considerado nas próximas oportunidades.</div>}
          {c.status === 'aprovada' && <div className="alerta ok" style={{ marginTop: 4 }}>Parabéns! Você foi selecionado(a). A equipe entrará em contato com as orientações.</div>}
          {c.status === 'desistiu' && <p className="small muted" style={{ margin: 0 }}>Você retirou esta candidatura.</p>}
          {!['desistiu', 'reprovada', 'aprovada'].includes(c.status) && (
            <div className="row" style={{ marginTop: 4 }}><span className="small muted">Você recebe um e-mail a cada mudança de etapa.</span><span className="spacer" />
              <button className="btn ghost sm" onClick={async () => { await api.post(`/candidato/candidaturas/${c.id}/desistir`); toast('Candidatura retirada.'); recarregar() }}>Desistir da vaga</button></div>)}
        </div>))}
    </>
  )
}

const MODALIDADE = { presencial: 'Presencial', video: 'Por vídeo', telefone: 'Por telefone' }
const quando = (inicio) => {
  const [d, h] = inicio.split('T'); const [a, m, dia] = d.split('-')
  const dt = new Date(Number(a), Number(m) - 1, Number(dia))
  return `${dt.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })}, às ${h.slice(0, 5)}`
}

function EntrevistaCandidato({ e, onMudou }) {
  const toast = useToast()
  const [remarcar, setRemarcar] = useState(false)
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const responder = async (resposta) => {
    setErro('')
    try { await api.post(`/candidato/entrevistas/${e.id}/responder`, { resposta, mensagem: msg }); toast(resposta === 'confirmar' ? 'Presença confirmada!' : 'Pedido enviado à equipe.'); onMudou() }
    catch (ex) { setErro(ex.message) }
  }
  return (
    <div className="alerta info" style={{ marginTop: 4 }}>
      <b>📅 Entrevista: {quando(e.inicio)}</b> · {MODALIDADE[e.modalidade]}{e.local ? ` · ${e.local}` : ''}
      {e.observacao && <div className="small" style={{ marginTop: 4 }}>{e.observacao}</div>}
      <div className="row" style={{ marginTop: 8 }}>
        {e.status === 'confirmada' && <span className="tag verde">Presença confirmada</span>}
        {e.status === 'remarcar' && <span className="tag laranja">Você pediu outro horário — aguarde o contato</span>}
        {e.status === 'agendada' && <button className="btn sm" onClick={() => responder('confirmar')}>Confirmar presença</button>}
        {e.status !== 'remarcar' && !remarcar && <button className="btn ghost sm" onClick={() => setRemarcar(true)}>Preciso de outro horário</button>}
      </div>
      {remarcar && <div style={{ marginTop: 8 }}>
        <textarea className="input" style={{ minHeight: 60 }} maxLength={500} placeholder="Quais dias e horários são melhores para você?" value={msg} onChange={(ev) => setMsg(ev.target.value)} />
        <div className="row" style={{ marginTop: 6 }}><button className="btn sm" onClick={() => responder('remarcar')}>Enviar pedido</button><button className="btn ghost sm" onClick={() => setRemarcar(false)}>Cancelar</button></div></div>}
      {erro && <div className="small" style={{ color: 'var(--erro)', marginTop: 6 }}>{erro}</div>}
    </div>
  )
}

function Sugeridas() {
  const { dados, carregando } = useDados(() => api.get('/candidato/vagas-sugeridas'))
  if (carregando) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Vagas para mim</h1></div>
      <p className="muted">Vagas abertas ordenadas pela compatibilidade com o seu perfil. Mantenha o perfil atualizado para melhorar as sugestões.</p>
      {dados.length === 0 ? <Vazio>Nenhuma vaga nova no momento.</Vazio> : <div className="vagas">{dados.map((v) => <VagaCard key={v.id} v={v} />)}</div>}
    </>
  )
}

export function TrocarSenha() {
  const toast = useToast()
  const { setUsuario } = useAuth()
  const [f, setF] = useState({ senha_atual: '', nova_senha: '' })
  const [erro, setErro] = useState('')
  return (
    <form className="cartao" onSubmit={async (e) => {
      e.preventDefault(); setErro('')
      try { const r = await api.post('/auth/trocar-senha', f); setUsuario(r.usuario); setF({ senha_atual: '', nova_senha: '' }); toast('Senha alterada.') }
      catch (e) { setErro(e.message) }
    }}>
      <div className="cartao-titulo"><span className="marca" /><h2>Alterar senha</h2></div>
      <div className="grid-2">
        <Campo label="Senha atual"><input className="input" type="password" autoComplete="current-password" value={f.senha_atual} onChange={(e) => setF({ ...f, senha_atual: e.target.value })} /></Campo>
        <Campo label="Nova senha"><input className="input" type="password" autoComplete="new-password" value={f.nova_senha} onChange={(e) => setF({ ...f, nova_senha: e.target.value })} /></Campo>
      </div>
      <div style={{ marginTop: 14 }}><Alerta>{erro}</Alerta></div>
      <div className="row" style={{ marginTop: 14 }}>
        <button className="btn">Alterar senha</button>
        <button type="button" className="btn ghost" onClick={async () => { await api.post('/auth/sair-de-todos'); window.location.href = '/entrar' }}>Encerrar sessão em todos os dispositivos</button>
      </div>
    </form>
  )
}

function Conta() {
  const [excluir, setExcluir] = useState(false)
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState('')
  return (
    <>
      <div className="cabecalho"><h1>Conta e privacidade</h1></div>
      <TrocarSenha />
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} /><h2>Seus dados (LGPD)</h2></div>
        <p className="muted">Baixe uma cópia de tudo o que guardamos sobre você, incluindo o histórico de quem acessou seu perfil.</p>
        <a className="btn sec" href="/api/candidato/meus-dados">Baixar meus dados</a>
      </div>
      <div className="cartao">
        <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-laranja)' }} /><h2>Excluir conta</h2></div>
        <p className="muted">Apaga definitivamente seu perfil, currículo e candidaturas. Esta ação não pode ser desfeita.</p>
        <button className="btn perigo" onClick={() => setExcluir(true)}>Excluir minha conta</button>
      </div>
      {excluir && (
        <Confirmar titulo="Excluir conta" perigo botao="Excluir definitivamente" onFechar={() => setExcluir(false)}
          texto={<>Digite sua senha para confirmar.<input className="input" type="password" style={{ marginTop: 12 }} value={senha} onChange={(e) => setSenha(e.target.value)} />{erro && <span className="small" style={{ color: 'var(--erro)' }}>{erro}</span>}</>}
          onConfirmar={async () => {
            try { await api.post('/candidato/excluir-conta', { senha }); window.location.href = '/' } catch (e) { setErro(e.message) }
          }} />
      )}
    </>
  )
}
