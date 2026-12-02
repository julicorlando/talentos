import { useEffect, useState } from 'react'
import { Alerta, Carregando } from '../../components/ui'
import { api } from '../../lib/api'
import { Link, useRota } from '../../lib/router'

export default function Aviso() {
  const { query } = useRota()
  const acao = query.get('acao')
  const [res, setRes] = useState(null)
  useEffect(() => {
    api.post(acao === 'sair_resumo' ? '/publico/aviso-resumo' : '/publico/aviso', { acao, t: query.get('t') }).then((r) => setRes({ ok: true, msg: r.mensagem }))
      .catch((e) => setRes({ ok: false, msg: e.message }))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <section className="secao"><div className="container" style={{ maxWidth: 640 }}>
      <span className="eyebrow">Banco de Talentos</span>
      <h1 style={{ fontSize: '2rem' }}>{acao === 'sair_resumo' ? 'Resumo diário' : acao === 'sair' ? 'Avisos de vagas' : 'Currículo atualizado'}</h1>
      {!res ? <Carregando /> : <Alerta tipo={res.ok ? 'ok' : ''}>{res.msg}</Alerta>}
      <div className="row" style={{ marginTop: 20 }}>
        <Link to="/vagas" className="btn">Ver vagas abertas</Link>
        <Link to="/candidato" className="btn sec">Entrar no meu perfil</Link>
      </div>
    </div></section>
  )
}
