import { useEffect, useState } from 'react'
import { Alerta, Carregando } from '../../components/ui'
import { api } from '../../lib/api'
import { Link, useRota } from '../../lib/router'

// LGPD: o titular escolhe continuar no banco de talentos ou excluir os dados (link do e-mail)
export default function Dados() {
  const { query } = useRota()
  const t = query.get('t')
  const [info, setInfo] = useState(null)
  const [res, setRes] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [confirmarExclusao, setConfirmarExclusao] = useState(query.get('acao') === 'excluir')
  useEffect(() => {
    api.post('/publico/dados', { t, acao: 'ver' }).then((r) => {
      setInfo(r)
      if (r.excluido) setRes({ ok: true, msg: r.mensagem })
      else if (query.get('acao') === 'manter') executar('manter')
    }).catch((e) => setRes({ ok: false, msg: e.message }))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const executar = async (acao) => {
    setOcupado(true)
    try { const r = await api.post('/publico/dados', { t, acao }); setRes({ ok: true, msg: r.mensagem, excluido: r.excluido }) }
    catch (e) { setRes({ ok: false, msg: e.message }) } finally { setOcupado(false) }
  }
  return (
    <section className="secao"><div className="container" style={{ maxWidth: 680 }}>
      <span className="eyebrow">Banco de Talentos · Privacidade</span>
      <h1 style={{ fontSize: '2rem' }}>Seus dados no Banco de Talentos</h1>
      {!info && !res ? <Carregando /> : res ? <>
        <Alerta tipo={res.ok ? 'ok' : ''}>{res.msg}</Alerta>
        {res.ok && !res.excluido && <div className="row" style={{ marginTop: 20 }}>
          {!info?.tem_conta && <Link to={`/cadastro?email=${encodeURIComponent(info?.email || '')}`} className="btn">Criar senha e atualizar meu perfil</Link>}
          <Link to="/vagas" className="btn sec">Ver vagas abertas</Link></div>}
      </> : confirmarExclusao ? <div className="cartao">
        <p style={{ marginTop: 0 }}>{info.nome}, tem certeza? Seu perfil e seu currículo serão <b>apagados definitivamente</b> do Banco de Talentos do Shopping Carpina, e você deixará de ser considerado(a) para as vagas das lojas.</p>
        <div className="row"><button className="btn perigo" disabled={ocupado} onClick={() => executar('excluir')}>Sim, excluir meus dados</button>
          <button className="btn sec" onClick={() => setConfirmarExclusao(false)}>Não, voltar</button></div>
      </div> : <div className="cartao">
        <p style={{ marginTop: 0 }}>Olá, {info.nome}! O que você quer fazer com o seu currículo no Banco de Talentos do Shopping Carpina?</p>
        <div className="row">
          <button className="btn" disabled={ocupado} onClick={() => executar('manter')}>Quero continuar no banco</button>
          {!info.tem_conta && <Link to={`/cadastro?email=${encodeURIComponent(info.email)}`} className="btn sec">Criar senha e atualizar meu perfil</Link>}
          <button className="btn ghost" onClick={() => setConfirmarExclusao(true)}>Excluir meus dados</button>
        </div>
        <p className="small muted" style={{ marginBottom: 0 }}>Usamos seus dados apenas para recrutamento nas lojas e setores do shopping. <Link to="/privacidade">Política de privacidade</Link>.</p>
      </div>}
    </div></section>
  )
}
