import { useState } from 'react'
import { ICONES, Icone, Painel } from '../../components/Layout'
import { Alerta, Campo, Carregando, Confirmar, Modal, useDados, useToast } from '../../components/ui'
import { api, dataHoraBR } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { casar, useRota } from '../../lib/router'
import { TrocarSenha } from '../candidato/Candidato'
import { BancoTalentos, Indicados, ResumoPreferencia, VagaCandidatos, VagasGestao } from '../recrutamento/Recrutamento'

export default function AreaLojista() {
  const { usuario } = useAuth()
  const { path, query } = useRota()
  const itens = [
    { to: '/painel/vagas', label: 'Vagas e candidatos', icone: <Icone d={ICONES.vagas} /> },
    { to: '/painel/banco', label: 'Banco de talentos', icone: <Icone d={ICONES.banco} /> },
    { to: '/painel/indicados', label: <>Indicados para mim{usuario.indicados_novos > 0 && <span className="contador">{usuario.indicados_novos}</span>}</>, icone: <Icone d={ICONES.estrela} /> },
    usuario.gestor_equipe && { to: '/painel/equipe', label: 'Minha equipe', icone: <Icone d={ICONES.usuarios} /> },
    { to: '/painel/conta', label: 'Minha conta', icone: <Icone d={ICONES.conta} /> },
  ].filter(Boolean)
  let pagina = <VagasGestao base="/painel" />
  const m = casar('/painel/vagas/:id', path)
  if (m) pagina = <VagaCandidatos id={m.id} base="/painel" />
  else if (path === '/painel/banco') pagina = <BancoTalentos query={query} key={query.toString()} />
  else if (path === '/painel/indicados') pagina = <Indicados query={query} key={query.toString()} />
  else if (path === '/painel/equipe' && usuario.gestor_equipe) pagina = <Equipe />
  else if (path === '/painel/conta') pagina = <><div className="cabecalho"><h1>Minha conta</h1></div><ResumoPreferencia /><TrocarSenha /></>
  return <Painel itens={itens} perfilTipo={`Lojista · ${usuario.loja_nome || ''}`} perfilNome={usuario.nome}>{pagina}</Painel>
}

function Equipe() {
  const { usuario } = useAuth()
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get('/recrutamento/equipe'), [])
  const [novo, setNovo] = useState(null)
  const [erro, setErro] = useState('')
  const [senha, setSenha] = useState(null)
  const [remover, setRemover] = useState(null)

  const convidar = async (e) => {
    e.preventDefault(); setErro('')
    try {
      const r = await api.post('/recrutamento/equipe', novo)
      setNovo(null); recarregar(); setSenha({ nome: r.nome, email: r.email, senha: r.senha_provisoria })
    } catch (err) { setErro(err.message) }
  }
  const muda = async (m, campo, valor) => {
    try { await api.put(`/recrutamento/equipe/${m.id}`, { [campo]: valor }); recarregar(); toast('Acesso atualizado.') }
    catch (err) { toast(err.message) }
  }
  const reenviar = async (m) => {
    try { const r = await api.post(`/recrutamento/equipe/${m.id}/reenviar`); setSenha({ nome: m.nome, email: m.email, senha: r.senha_provisoria }) }
    catch (err) { toast(err.message) }
  }

  return <>
    <div className="cabecalho"><h1>Minha equipe</h1><span className="spacer" />
      <button className="btn" onClick={() => { setErro(''); setNovo({ nome: '', email: '', pode_publicar: false, gestor_equipe: false }) }}>+ Convidar pessoa</button></div>
    <p className="muted" style={{ marginTop: 0, maxWidth: 680 }}>Quem você convidar recebe um e-mail com uma senha provisória e entra no painel da {usuario.loja_nome || 'loja'}.
      Todos veem as vagas e os candidatos da loja. Acesso ao banco de talentos completo só a administração do shopping libera.</p>
    {carregando && !dados ? <Carregando /> : (
      <div className="cartao" style={{ padding: 0 }}><table className="tabela"><thead><tr>
        <th>Pessoa</th><th>Pode publicar vagas</th><th>Gerencia a equipe</th><th>Último acesso</th><th /></tr></thead>
        <tbody>{dados.map((m) => <tr key={m.id}>
          <td><b>{m.nome}</b>{m.eu && <span className="tag" style={{ marginLeft: 6 }}>você</span>}<div className="small muted">{m.email}</div></td>
          <td><label className="check"><input type="checkbox" checked={m.pode_publicar} disabled={m.eu || !usuario.pode_publicar}
            onChange={(e) => muda(m, 'pode_publicar', e.target.checked)} aria-label={`${m.nome} pode publicar vagas`} />{m.pode_publicar ? 'Sim' : 'Não'}</label></td>
          <td><label className="check"><input type="checkbox" checked={m.gestor_equipe} disabled={m.eu}
            onChange={(e) => muda(m, 'gestor_equipe', e.target.checked)} aria-label={`${m.nome} gerencia a equipe`} />{m.gestor_equipe ? 'Sim' : 'Não'}</label></td>
          <td className="small">{m.ultimo_login ? dataHoraBR(m.ultimo_login) : <span className="tag laranja">ainda não entrou</span>}</td>
          <td>{!m.eu && <div className="row" style={{ justifyContent: 'flex-end', gap: 4, flexWrap: 'nowrap' }}>
            {!m.ultimo_login && <button className="btn ghost sm" onClick={() => reenviar(m)}>Reenviar convite</button>}
            <button className="btn ghost sm perigo-txt" onClick={() => setRemover(m)}>Remover</button></div>}</td>
        </tr>)}</tbody></table></div>)}

    {novo && <Modal titulo="Convidar para a equipe" onFechar={() => setNovo(null)} largura={520}
      rodape={<><button className="btn sec" onClick={() => setNovo(null)}>Cancelar</button><button className="btn" form="form-convite">Enviar convite</button></>}>
      <form id="form-convite" onSubmit={convidar}>
        <Alerta>{erro}</Alerta>
        <Campo label="Nome completo"><input className="input" required minLength={3} value={novo.nome} onChange={(e) => setNovo({ ...novo, nome: e.target.value })} /></Campo>
        <Campo label="E-mail" ajuda="A senha provisória vai para este e-mail."><input className="input" type="email" required value={novo.email} onChange={(e) => setNovo({ ...novo, email: e.target.value })} /></Campo>
        {usuario.pode_publicar && <label className="check"><input type="checkbox" checked={novo.pode_publicar} onChange={(e) => setNovo({ ...novo, pode_publicar: e.target.checked })} />Pode publicar, editar e fechar vagas da loja</label>}
        <label className="check" style={{ marginTop: 6 }}><input type="checkbox" checked={novo.gestor_equipe} onChange={(e) => setNovo({ ...novo, gestor_equipe: e.target.checked })} />Também pode convidar e remover pessoas da equipe</label>
      </form>
    </Modal>}
    {senha && <Modal titulo="Convite enviado" onFechar={() => setSenha(null)} largura={480} rodape={<button className="btn" onClick={() => setSenha(null)}>Fechar</button>}>
      <p style={{ marginTop: 0 }}>Enviamos o acesso para <b>{senha.email}</b>. Se o e-mail não chegar, passe esta senha provisória para {senha.nome.split(' ')[0]}. Ela aparece só desta vez:</p>
      <code style={{ fontSize: '1.4rem', background: 'var(--fundo)', padding: '12px 16px', borderRadius: 4, userSelect: 'all' }}>{senha.senha}</code>
      <p className="small muted" style={{ marginBottom: 0 }}>No primeiro acesso a pessoa cria a própria senha.</p>
    </Modal>}
    {remover && <Confirmar titulo="Remover da equipe" perigo botao="Remover" onFechar={() => setRemover(null)}
      texto={`${remover.nome} perde o acesso ao painel da loja na hora. As anotações e vagas que essa pessoa criou continuam.`}
      onConfirmar={async () => { await api.del(`/recrutamento/equipe/${remover.id}`); setRemover(null); recarregar(); toast('Pessoa removida da equipe.') }} />}
  </>
}
