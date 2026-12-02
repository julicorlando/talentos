import { useState } from 'react'
import Compartilhar from '../../components/Compartilhar'
import { SeloPcD } from '../../components/Pcd'
import { Alerta, Carregando, useDados, useToast } from '../../components/ui'
import { api, dataBR } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, navegar } from '../../lib/router'

export default function Vaga({ id }) {
  const { usuario } = useAuth()
  const toast = useToast()
  const { dados: v, erro, carregando } = useDados(() => api.get(`/publico/vagas/${id}`), [id])
  const [enviando, setEnviando] = useState(false)
  const [msg, setMsg] = useState(null)

  if (carregando) return <Carregando />
  if (erro) return <div className="container secao"><Alerta>{erro}</Alerta><p style={{ marginTop: 16 }}><Link to="/vagas">← Ver vagas abertas</Link></p></div>

  const candidatar = async () => {
    if (!usuario) return navegar(`/entrar?proximo=/vagas/${id}`)
    setEnviando(true); setMsg(null)
    try {
      const r = await api.post(`/candidato/vagas/${id}/candidatar`)
      toast(r.mensagem); setMsg({ tipo: 'ok', texto: r.mensagem })
    } catch (e) {
      setMsg({ tipo: '', texto: e.message, perfil: e.data?.codigo === 'perfil_incompleto' })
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
          <div className="tags" style={{ marginBottom: 28 }}>
            {v.tipo_contrato_label && <span className="tag teal">{v.tipo_contrato_label}</span>}
            {v.turno_label && <span className="tag amarelo">Turno: {v.turno_label}</span>}
            {v.escolaridade_label && <span className="tag navy">{v.escolaridade_label}</span>}
            {v.quantidade > 1 && <span className="tag verde">{v.quantidade} vagas</span>}
          </div>
          {v.pcd && <div className="alerta info" style={{ marginBottom: 20, borderColor: '#0055A4', background: '#eef4fa', color: '#0b3c6e' }}>
            Vaga destinada a <b>pessoas com deficiência (PcD)</b>. Ao se candidatar, marque a opção PcD no seu perfil.</div>}
          {v.descricao && <><h3>Sobre a vaga</h3><p className="texto-longo">{v.descricao}</p></>}
          {v.requisitos && <><h3>Requisitos</h3><p className="texto-longo">{v.requisitos}</p></>}
          {v.beneficios && <><h3>Benefícios</h3><p className="texto-longo">{v.beneficios}</p></>}
        </div>
        <aside className="cartao lateral-vaga">
          {v.salario && <p><span className="rotulo">Remuneração</span><br />{v.salario}</p>}
          <p className="muted small">Publicada em {dataBR(v.created_at)}{v.encerra_em ? ` · inscrições até ${dataBR(v.encerra_em)}` : ''}</p>
          {v.status === 'aberta'
            ? <button className="btn bloco lg" onClick={candidatar} disabled={enviando || usuario?.role === 'admin' || usuario?.role === 'lojista'}>
                {usuario ? 'Quero me candidatar' : 'Entrar para me candidatar'}</button>
            : <Alerta tipo="aviso">Esta vaga está pausada no momento.</Alerta>}
          {msg && <div style={{ marginTop: 14 }}><Alerta tipo={msg.tipo}>{msg.texto}{msg.perfil && <> <Link to="/candidato">Completar perfil →</Link></>}</Alerta></div>}
          {!usuario && <p className="small muted" style={{ marginTop: 14 }}>Ainda não tem conta? <Link to={`/cadastro?proximo=/vagas/${id}`}>Cadastre-se grátis</Link>.</p>}
          <Compartilhar vaga={v} />
        </aside>
      </div>
    </section>
  )
}
