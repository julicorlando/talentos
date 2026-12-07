import { useState } from 'react'
import { ArteFaixas, ArteHero } from '../../components/Arte'
import { SeloPcD, SimboloPcD } from '../../components/Pcd'
import { Carregando, Vazio, useAtraso, useDados } from '../../components/ui'
import { api, haQuanto, prazoInfo, qs } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, navegar } from '../../lib/router'

const novaVaga = (v) => v.created_at && Date.now() - new Date(v.created_at).getTime() < 4 * 86400000

export function VagaCard({ v }) {
  const prazo = prazoInfo(v.encerra_em)
  return (
    <Link to={`/vagas/${v.id}`} className="vaga-card">
      {v.pcd && <SeloPcD />}
      <span className="eyebrow" style={{ fontSize: '.7rem' }}>{v.area_nome || 'Diversas áreas'}</span>
      <h3>{v.titulo}</h3>
      <div className="loja">{v.loja_nome || 'Shopping Carpina'}</div>
      <div className="tags">
        {v.tipo_contrato_label && <span className="tag teal">{v.tipo_contrato_label}</span>}
        {v.turno_label && <span className="tag amarelo">{v.turno_label}</span>}
        {v.quantidade > 1 && <span className="tag navy">{v.quantidade} vagas</span>}
        {v.salario && <span className="tag verde">{v.salario}</span>}
        {v.aderencia != null && <span className="tag laranja">{v.aderencia}% compatível</span>}
      </div>
      <div className="vaga-card-rodape">
        <span>{novaVaga(v) && <b className="nova">Nova</b>}Publicada {haQuanto(v.created_at)}</span>
        {prazo && <span className={prazo.dias <= 3 ? 'urgente' : ''}>{prazo.dias <= 1 ? 'Inscrições até amanhã' : prazo.dias <= 3 ? `Faltam ${prazo.dias} dias` : `Inscrições até ${prazo.texto}`}</span>}
      </div>
    </Link>
  )
}

export function ListaVagas({ limite }) {
  const { opcoes } = useAuth()
  const [busca, setBusca] = useState('')
  const [area, setArea] = useState('')
  const [pcd, setPcd] = useState(false)
  const buscaAtrasada = useAtraso(busca)
  const { dados, carregando } = useDados(() => api.get('/publico/vagas' + qs({ q: buscaAtrasada, area, pcd })), [buscaAtrasada, area, pcd])
  const lista = limite ? (dados || []).slice(0, limite) : dados || []
  return (
    <>
      <div className="filtros">
        <input className="input" placeholder="Buscar por cargo ou loja…" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar vagas" />
        <select className="input" value={area} onChange={(e) => setArea(e.target.value)} aria-label="Área" style={{ maxWidth: 280 }}>
          <option value="">Todas as áreas</option>
          {opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}
        </select>
        <button type="button" className={'chip pcd ' + (pcd ? 'on' : '')} aria-pressed={pcd} onClick={() => setPcd(!pcd)}>
          <SimboloPcD tamanho={18} titulo="Filtrar vagas PcD" />Vagas PcD</button>
      </div>
      {carregando && !dados ? <Carregando /> : lista.length === 0
        ? <Vazio>Nenhuma vaga aberta {busca || area || pcd ? 'com esses filtros' : 'no momento'}. <b>Entre para o banco de talentos</b> e seja avisado nas próximas oportunidades.
          <div style={{ marginTop: 14 }}><Link to="/cadastro" className="btn">Cadastrar meu currículo</Link></div></Vazio>
        : <div className="vagas">{lista.map((v) => <VagaCard key={v.id} v={v} />)}
          {!limite && <Link to="/cadastro" className="vaga-card banco-card">
            <span className="eyebrow" style={{ fontSize: '.7rem' }}>Banco de talentos</span>
            <h3>Nenhuma é a vaga que você procura?</h3>
            <div className="loja">Deixe seu currículo no banco de talentos. As lojas consultam os perfis sempre que abrem uma vaga e você recebe um aviso por e-mail.</div>
            <span className="btn sm" style={{ alignSelf: 'flex-start' }}>Entrar para o banco de talentos</span>
          </Link>}</div>}
      {limite && dados?.length > limite && <div className="center" style={{ marginTop: 24 }}><Link to="/vagas" className="btn sec">Ver todas as {dados.length} vagas</Link></div>}
    </>
  )
}

export default function Home() {
  const { dados: resumo } = useDados(() => api.get('/publico/resumo'))
  return (
    <>
      <section className="hero">
        <div className="container">
          <div>
            <span className="eyebrow">Banco de Talentos</span>
            <h1>Seu talento tem lugar no <span>Shopping Carpina</span>.</h1>
            <p className="lead">Candidate-se às vagas abertas nas lojas do shopping ou deixe seu currículo no nosso banco de talentos — as lojas consultam os perfis sempre que surge uma oportunidade.</p>
            <div className="acoes">
              <button className="btn lg" onClick={() => navegar('/cadastro')}>Cadastrar meu currículo</button>
              <button className="btn lg sec" onClick={() => navegar('/vagas')}>Ver vagas abertas</button>
            </div>
            {resumo && resumo.vagas_abertas >= 3 && (
              <div className="numeros">
                <div><b>{resumo.vagas_abertas}</b><small>vagas abertas</small></div>
                <div><b>{resumo.lojas_contratando}</b><small>lojas contratando</small></div>
              </div>
            )}
          </div>
          <ArteHero />
        </div>
      </section>

      <section className="secao cinza">
        <div className="container">
          <div className="secao-titulo"><div><span className="eyebrow">Como funciona</span><h2>Três passos até a sua vaga</h2></div></div>
          <div className="passos">
            <div className="passo"><h3>Crie sua conta</h3><p className="muted">Cadastro rápido com e-mail e senha. Seu acesso é protegido por código de verificação enviado ao seu e-mail.</p></div>
            <div className="passo"><h3>Monte seu perfil</h3><p className="muted">Informe suas áreas de interesse, experiências, turnos disponíveis e anexe seu currículo em PDF ou Word.</p></div>
            <div className="passo"><h3>Candidate-se</h3><p className="muted">Envie candidaturas para as vagas abertas e acompanhe o andamento. Seu perfil também fica visível para as lojas.</p></div>
          </div>
        </div>
      </section>

      <section className="secao">
        <div className="container">
          <div className="secao-titulo">
            <div><span className="eyebrow">Oportunidades</span><h2>Vagas abertas agora</h2></div>
          </div>
          <ListaVagas limite={9} />
        </div>
      </section>

      <section className="cta">
        <ArteFaixas className="arte" />
        <div className="container">
          <h2>Não encontrou a vaga ideal?</h2>
          <p>Cadastre-se no banco de talentos. Quando uma loja abrir uma oportunidade na sua área, seu perfil aparece na triagem.</p>
          <button className="btn amarelo lg" onClick={() => navegar('/cadastro')}>Quero fazer parte</button>
        </div>
      </section>
    </>
  )
}

export function Vagas() {
  return (
    <section className="secao">
      <div className="container">
        <div className="secao-titulo"><div><span className="eyebrow">Oportunidades</span><h1 style={{ fontSize: '2.2rem' }}>Vagas abertas</h1></div></div>
        <ListaVagas />
      </div>
    </section>
  )
}
