import { useEffect, useRef, useState } from 'react'
import Compartilhar from '../../components/Compartilhar'
import { FluxoCandidatura } from '../../components/Etapas'
import { SeloPcD } from '../../components/Pcd'
import { Alerta, Carregando, useDados, useToast } from '../../components/ui'
import { api, dataBR } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, navegar, useRota } from '../../lib/router'

export default function Vaga({ id }) {
  const { usuario } = useAuth()
  const toast = useToast()
  const { dados: v, erro, carregando } = useDados(() => api.get(`/publico/vagas/${id}`), [id])
  const [enviando, setEnviando] = useState(false)
  const [msg, setMsg] = useState(null)
  const [fluxo, setFluxo] = useState(null)
  const lateral = useRef(null)
  const mostrarLateral = () => setTimeout(() => lateral.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  const { query } = useRota()

  // Conta a visualização (1 por visitante por dia) e de onde a pessoa veio
  useEffect(() => {
    let visitante = ''
    try {
      visitante = localStorage.getItem('talentos_visitante') || ''
      if (!visitante) { visitante = Math.random().toString(36).slice(2) + Date.now().toString(36); localStorage.setItem('talentos_visitante', visitante) }
    } catch { /* navegador sem armazenamento: o servidor usa outro identificador anônimo */ }
    let origem = query.get('o') || ''
    if (!origem && document.referrer) {
      const r = document.referrer
      origem = /whatsapp|wa\.me/.test(r) ? 'whatsapp' : /instagram/.test(r) ? 'instagram' : /facebook|fb\./.test(r) ? 'facebook'
        : /linkedin|lnkd/.test(r) ? 'linkedin' : /t\.me|telegram/.test(r) ? 'telegram' : /google\./.test(r) ? 'google'
        : r.startsWith(window.location.origin) ? 'site' : 'outro'
    }
    try { if (origem) sessionStorage.setItem(`origem_vaga_${id}`, origem) } catch { /* sem armazenamento */ }
    api.post(`/publico/vagas/${id}/ver`, { visitante, origem: origem || 'direto' }).catch(() => {})
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (carregando) return <Carregando />
  if (erro) return <div className="container secao"><Alerta>{erro}</Alerta><p style={{ marginTop: 16 }}><Link to="/vagas">← Ver vagas abertas</Link></p></div>

  const temEtapas = v.etapas && (v.etapas.perguntas || v.etapas.situacionais || v.etapas.fit || v.etapas.teste)
  const enviar = async (extra = {}) => {
    let origem = ''
    try { origem = sessionStorage.getItem(`origem_vaga_${id}`) || '' } catch { /* sem armazenamento */ }
    const r = await api.post(`/candidato/vagas/${id}/candidatar`, { origem: origem || 'site', ...extra })
    toast(r.mensagem); setMsg({ tipo: 'ok', texto: r.mensagem }); setFluxo(null)
  }
  const candidatar = async () => {
    if (!usuario) return navegar(`/entrar?proximo=/vagas/${id}`)
    setEnviando(true); setMsg(null)
    try {
      if (temEtapas) {
        // confere o perfil antes de começar as etapas, para ninguém fazer o teste e travar no fim
        const p = await api.get('/candidato/perfil')
        if (!p.telefone || !p.escolaridade || !p.cidade) {
          setMsg({ tipo: '', texto: 'Complete seu perfil (telefone, cidade e escolaridade) antes de se candidatar.', perfil: true })
          mostrarLateral()
          return
        }
        setFluxo({ fit: p.fit_perfil })
        return
      }
      await enviar()
    } catch (e) {
      setMsg({ tipo: '', texto: e.message, perfil: e.data?.codigo === 'perfil_incompleto' })
      mostrarLateral()
    } finally { setEnviando(false) }
  }

  return (
    <section className="secao">
      <div className="container detalhe-vaga">
        <div>
          <p><Link to="/vagas">← Todas as vagas</Link></p>
          <div className="row" style={{ gap: 10 }}><span className="eyebrow">{v.area_nome || 'Oportunidade'}</span>{v.pcd && <SeloPcD grande />}</div>
          <h1 style={{ fontSize: '2.4rem' }}>{v.titulo}</h1>
          <p className="muted" style={{ fontSize: '1.15rem' }}>{v.loja_nome || 'Shopping Carpina'}{v.loja_segmento && !v.confidencial ? ` · ${v.loja_segmento}` : ''}</p>
          <dl className="fichas-vaga">
            {v.tipo_contrato_label && <div><dt>Contrato</dt><dd>{v.tipo_contrato_label}</dd></div>}
            {v.turno_label && <div><dt>Turno</dt><dd>{v.turno_label}</dd></div>}
            {v.salario && <div><dt>Remuneração</dt><dd>{v.salario}</dd></div>}
            {v.escolaridade_label && <div><dt>Escolaridade</dt><dd>{v.escolaridade_label}</dd></div>}
            {v.quantidade > 1 && <div><dt>Vagas</dt><dd>{v.quantidade}</dd></div>}
            {v.encerra_em && <div><dt>Inscrições até</dt><dd>{dataBR(v.encerra_em.slice(0, 10) + 'T12:00:00')}</dd></div>}
          </dl>
          {v.pcd && <div className="alerta info" style={{ marginBottom: 20, borderColor: '#0055A4', background: '#eef4fa', color: '#0b3c6e' }}>
            Vaga destinada a <b>pessoas com deficiência (PcD)</b>. Ao se candidatar, marque a opção PcD no seu perfil.</div>}
          {v.descricao && <><h3>Sobre a vaga</h3><p className="texto-longo">{v.descricao}</p></>}
          {v.requisitos && <><h3>Requisitos</h3><p className="texto-longo">{v.requisitos}</p></>}
          {v.beneficios && <><h3>Benefícios</h3><p className="texto-longo">{v.beneficios}</p></>}
        </div>
        <aside className="cartao lateral-vaga" ref={lateral}>
          <p className="muted small">Publicada em {dataBR(v.created_at)}{v.encerra_em ? ` · inscrições até ${dataBR(v.encerra_em.slice(0, 10) + 'T12:00:00')}` : ''}</p>
          {v.status === 'aberta' && !v.inscricoes_abertas
            ? <Alerta tipo="aviso">As inscrições para esta vaga foram encerradas{v.encerra_em ? ` em ${dataBR(v.encerra_em.slice(0, 10) + 'T12:00:00')}` : ''}. Deixe seu currículo no banco de talentos para as próximas oportunidades.</Alerta>
            : v.status === 'aberta'
            ? <button className="btn bloco lg" onClick={candidatar} disabled={enviando || usuario?.role === 'admin' || usuario?.role === 'lojista'}>
                {usuario ? 'Quero me candidatar' : 'Entrar para me candidatar'}</button>
            : <Alerta tipo="aviso">Esta vaga está pausada no momento.</Alerta>}
          {temEtapas && v.status === 'aberta' && v.inscricoes_abertas && <p className="small muted" style={{ marginTop: 10 }}>
            Esta candidatura tem {[v.etapas.perguntas && 'perguntas rápidas', v.etapas.situacionais && 'perguntas sobre situações do dia a dia', v.etapas.fit && 'seu jeito de trabalhar',
              v.etapas.teste && `um teste de ${v.etapas.teste.questoes} questões${v.etapas.teste.tempo_min ? ` (${v.etapas.teste.tempo_min} min)` : ''}`].filter(Boolean).join(', ')}. Leva poucos minutos.</p>}
          {fluxo && <FluxoCandidatura vaga={v} fitAtual={fluxo.fit} onFechar={() => setFluxo(null)} onEnviar={enviar} />}
          {msg && <div style={{ marginTop: 14 }}><Alerta tipo={msg.tipo}>{msg.texto}{msg.perfil && <> <Link to="/candidato">Completar perfil →</Link></>}</Alerta></div>}
          {!usuario && <p className="small muted" style={{ marginTop: 14 }}>Ainda não tem conta? <Link to={`/cadastro?proximo=/vagas/${id}`}>Cadastre-se grátis</Link>.</p>}
          <Compartilhar vaga={v} />
          {(!usuario || usuario.role === 'candidato') && <div className="banco-mini">
            <b>Não é bem essa vaga?</b>
            <p className="small muted" style={{ margin: '4px 0 10px' }}>{usuario ? 'Seu perfil fica no banco de talentos e as lojas podem encontrar você em outras oportunidades.' : 'Deixe seu currículo no banco de talentos: as lojas consultam sempre que abrem uma vaga.'}</p>
            <Link to={usuario ? '/candidato' : '/cadastro'} className="btn sec sm">{usuario ? 'Revisar meu perfil' : 'Entrar para o banco de talentos'}</Link>
          </div>}
        </aside>
      </div>
      {v.status === 'aberta' && v.inscricoes_abertas && msg?.tipo !== 'ok' && usuario?.role !== 'admin' && usuario?.role !== 'lojista' && usuario?.role !== 'interno' &&
        <div className="barra-candidatar">
          <div><b>{v.titulo}</b><span>{v.encerra_em ? `Inscrições até ${dataBR(v.encerra_em.slice(0, 10) + 'T12:00:00')}` : 'Inscrições abertas'}</span></div>
          <button className="btn" onClick={candidatar} disabled={enviando}>{usuario ? 'Candidatar-me' : 'Entrar e candidatar'}</button>
        </div>}
    </section>
  )
}
