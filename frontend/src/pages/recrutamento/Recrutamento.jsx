import { useEffect, useRef, useState } from 'react'
import { EtapasVaga, ResultadoEtapas, SelosEtapas } from '../../components/Etapas'
import Compartilhar from '../../components/Compartilhar'
import { SeloPcD, SimboloPcD } from '../../components/Pcd'
import { Alerta, Campo, Carregando, Confirmar, Gaveta, Modal, Score, Status, Vazio, useAtraso, useDados, useToast } from '../../components/ui'
import { api, dataBR, qs } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, navegar } from '../../lib/router'

// ------------------------------------------------------------------ formulário de vaga
const VAZIA = { titulo: '', loja_id: '', area_id: '', descricao: '', requisitos: '', beneficios: '', tipo_contrato: 'clt', turno: '',
  salario: '', escolaridade_min: '', palavras_chave: '', quantidade: 1, status: 'aberta', confidencial: false, pcd: false, encerra_em: '',
  perguntas: [], fit_perfil: null, teste: null }

export function VagaForm({ vaga, onFechar, onSalvo }) {
  const { opcoes, usuario } = useAuth()
  const admin = usuario.role === 'admin'
  const { dados: lojas } = useDados(() => (admin ? api.get('/admin/lojas') : Promise.resolve([])))
  const [f, setF] = useState(vaga ? { ...VAZIA, ...vaga, loja_id: vaga.loja_id || '', area_id: vaga.area_id || '', encerrar_candidatos: true } : VAZIA)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const salvar = async () => {
    setErro(''); setOcupado(true)
    try {
      const r = vaga ? await api.put(`/recrutamento/vagas/${vaga.id}`, f) : await api.post('/recrutamento/vagas', f)
      onSalvo(r)
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  return (
    <Modal titulo={vaga ? 'Editar vaga' : 'Nova vaga'} onFechar={onFechar} largura={820} rodape={<>
      <button className="btn sec" onClick={onFechar}>Cancelar</button>
      <button className="btn" onClick={salvar} disabled={ocupado}>{ocupado ? 'Salvando…' : 'Salvar vaga'}</button></>}>
      <div className="grid-2">
        <Campo label="Título da vaga *" className="span-2"><input className="input" value={f.titulo} onChange={set('titulo')} placeholder="Ex.: Vendedor(a)" /></Campo>
        {admin && <Campo label="Loja ou setor"><select className="input" value={f.loja_id} onChange={set('loja_id')}>
          <option value="">Shopping Carpina (administração)</option>
          <optgroup label="Setores internos">{lojas?.filter((l) => l.tipo === 'setor').map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}</optgroup>
          <optgroup label="Lojas">{lojas?.filter((l) => l.tipo !== 'setor').map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}</optgroup></select></Campo>}
        <Campo label="Área"><select className="input" value={f.area_id} onChange={set('area_id')}>
          <option value="">—</option>{opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}</select></Campo>
        <Campo label="Tipo de contrato"><select className="input" value={f.tipo_contrato} onChange={set('tipo_contrato')}>
          {opcoes?.tipos_contrato.map((t) => <option key={t.valor} value={t.valor}>{t.label}</option>)}</select></Campo>
        <Campo label="Turno"><select className="input" value={f.turno} onChange={set('turno')}>
          <option value="">A combinar</option>{opcoes?.turnos.map((t) => <option key={t.valor} value={t.valor}>{t.label}</option>)}</select></Campo>
        <Campo label="Escolaridade mínima"><select className="input" value={f.escolaridade_min} onChange={set('escolaridade_min')}>
          <option value="">Não exigida</option>{opcoes?.escolaridades.map((t) => <option key={t.valor} value={t.valor}>{t.label}</option>)}</select></Campo>
        <Campo label="Remuneração (opcional)"><input className="input" value={f.salario} onChange={set('salario')} placeholder="Ex.: R$ 1.600 + comissão" /></Campo>
        <Campo label="Quantidade de vagas"><input className="input" type="number" min={1} value={f.quantidade} onChange={set('quantidade')} /></Campo>
        <Campo label="Inscrições até (opcional)" ajuda="Depois desta data a vaga sai do site e para de receber inscrições; você recebe um aviso e continua o processo."><input className="input" type="date" value={(f.encerra_em || '').slice(0, 10)} onChange={set('encerra_em')} /></Campo>
        <Campo label="Situação"><select className="input" value={f.status} onChange={set('status')}>
          <option value="aberta">Aberta</option><option value="pausada">Pausada</option><option value="encerrada">Encerrada</option></select></Campo>
        {vaga && vaga.status !== 'encerrada' && f.status === 'encerrada' && <label className="check span-2" style={{ background: '#fff8dc', padding: '10px 12px', borderRadius: 4 }}>
          <input type="checkbox" checked={!!f.encerrar_candidatos} onChange={set('encerrar_candidatos')} />
          <span>Encerrar o processo dos candidatos que ainda estão em andamento e enviar a eles a <b>mensagem de agradecimento</b> (eles continuam no banco de talentos).</span></label>}
        <Campo label="Descrição" className="span-2"><textarea className="input" value={f.descricao} onChange={set('descricao')} /></Campo>
        <Campo label="Requisitos" className="span-2"><textarea className="input" value={f.requisitos} onChange={set('requisitos')} /></Campo>
        <Campo label="Benefícios" className="span-2"><textarea className="input" style={{ minHeight: 70 }} value={f.beneficios} onChange={set('beneficios')} /></Campo>
        <Campo label="Palavras-chave da triagem" className="span-2" ajuda="Separadas por vírgula. Não aparecem para o candidato; são buscadas nas habilidades, resumo e experiências. Ex.: vendas, atendimento, caixa">
          <input className="input" value={f.palavras_chave} onChange={set('palavras_chave')} /></Campo>
        <label className="check span-2" style={{ alignItems: 'center' }}><input type="checkbox" checked={!!f.pcd} onChange={set('pcd')} />
          <SimboloPcD tamanho={24} /><span><b>Vaga PcD</b> — destinada a pessoas com deficiência. O anúncio mostra o símbolo de acessibilidade e a triagem dá prioridade a candidatos PcD.</span></label>
        <label className="check span-2"><input type="checkbox" checked={!!f.confidencial} onChange={set('confidencial')} />Vaga confidencial (oculta o nome da loja no site)</label>
        <EtapasVaga f={f} setF={setF} />
      </div>
      <Alerta>{erro}</Alerta>
    </Modal>
  )
}

// ------------------------------------------------------------------ lista de vagas
export function VagasGestao({ base }) {
  const { usuario } = useAuth()
  const toast = useToast()
  const podeEditar = usuario.role === 'admin' || usuario.pode_publicar
  const [status, setStatus] = useState('')
  const { dados, carregando, recarregar } = useDados(() => api.get('/recrutamento/vagas' + qs({ status })), [status])
  const [editando, setEditando] = useState(null)
  const [apagando, setApagando] = useState(null)
  return (
    <>
      <div className="cabecalho">
        <h1>{usuario.role === 'admin' ? 'Vagas' : usuario.role === 'interno' ? 'Vagas do setor' : 'Vagas da loja'}</h1><span className="spacer" />
        <select className="input" style={{ width: 'auto' }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrar situação">
          <option value="">Todas</option><option value="aberta">Abertas</option><option value="pausada">Pausadas</option><option value="encerrada">Encerradas</option>
        </select>
        {podeEditar && <button className="btn" onClick={() => setEditando('nova')}>+ Nova vaga</button>}
      </div>
      {carregando && !dados ? <Carregando /> : dados.length === 0 ? <Vazio>Nenhuma vaga cadastrada{usuario.role === 'lojista' && !podeEditar ? '. Solicite à administração a publicação das vagas da sua loja.' : '.'}</Vazio> : (
        <div className="cartao tabela-wrap">
          <table className="tabela">
            <thead><tr><th>Vaga</th>{usuario.role === 'admin' && <th>Loja / setor</th>}<th>Área</th><th title="Pessoas que abriram a página da vaga">Viram</th><th>Candidatos</th><th>Situação</th><th>Publicada</th><th /></tr></thead>
            <tbody>{dados.map((v) => (
              <tr key={v.id} className="clicavel" onClick={() => navegar(`${base}/vagas/${v.id}`)}>
                <td><div className="row" style={{ gap: 8 }}><b>{v.titulo}</b>{v.pcd && <SeloPcD />}{v.confidencial && <span className="tag navy">confidencial</span>}{v.status === 'aberta' && !v.inscricoes_abertas && <span className="tag laranja">inscrições encerradas</span>}</div></td>
                {usuario.role === 'admin' && <td>{v.loja_nome || 'Administração'}</td>}
                <td>{v.area_nome || '—'}</td>
                <td>{v.pessoas_viram}</td>
                <td><b>{v.total_candidaturas}</b></td>
                <td><Status valor={v.status} label={{ aberta: 'Aberta', pausada: 'Pausada', encerrada: 'Encerrada' }[v.status]} /></td>
                <td>{dataBR(v.created_at)}</td>
                <td onClick={(e) => e.stopPropagation()}><div className="row" style={{ gap: 4, flexWrap: 'nowrap' }}>{podeEditar && <button className="btn ghost sm" onClick={() => setEditando(v)}>Editar</button>}
                  {usuario.role === 'admin' && <button className="btn ghost sm perigo-txt" onClick={() => setApagando(v)} aria-label={`Apagar a vaga ${v.titulo}`}>Apagar</button>}</div></td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {apagando && <Confirmar titulo="Apagar vaga" perigo botao="Apagar vaga" onFechar={() => setApagando(null)}
        texto={`Apagar definitivamente a vaga "${apagando.titulo}"?${apagando.total_candidaturas ? ` As ${apagando.total_candidaturas} candidatura(s) dela também serão apagadas (os currículos continuam no banco).` : ''} Se quiser só tirar do ar, use Editar e mude a situação para Encerrada.`}
        onConfirmar={async () => { await api.del(`/recrutamento/vagas/${apagando.id}`); toast('Vaga apagada.'); setApagando(null); recarregar() }} />}
      {editando && <VagaForm vaga={editando === 'nova' ? null : editando} onFechar={() => setEditando(null)}
        onSalvo={(r) => {
          const nova = !editando?.id
          setEditando(null)
          toast([nova ? 'Vaga publicada.' : 'Vaga salva.', r?.sugestoes ? `${r.sugestoes} currículo(s) do banco combinam com ela.` : '',
            r?.avisos_enviados ? `${r.avisos_enviados} candidato(s) foram avisados por e-mail.` : ''].filter(Boolean).join(' '))
          if (nova && r?.id) navegar(`${base}/vagas/${r.id}${r.sugestoes ? '#sugestoes' : ''}`)
          else recarregar()
        }} />}
    </>
  )
}

// ------------------------------------------------------------------ candidatos de uma vaga (triagem)
export function VagaCandidatos({ id, base }) {
  const { usuario, opcoes } = useAuth()
  const toast = useToast()
  const { dados, carregando, erro, recarregar, setDados } = useDados(() => api.get(`/recrutamento/vagas/${id}/candidatos`), [id])
  const [filtro, setFiltro] = useState('')
  const [aberto, setAberto] = useState(null)
  const [editando, setEditando] = useState(false)
  const [compartilhar, setCompartilhar] = useState(false)
  const [agendar, setAgendar] = useState(null)
  const { dados: avisos, recarregar: recarregarAvisos } = useDados(() => (usuario.role === 'admin' ? api.get(`/recrutamento/vagas/${id}/avisos`) : Promise.resolve(null)), [id])
  if (carregando && !dados) return <Carregando />
  if (erro) return <Alerta>{erro}</Alerta>
  const { vaga, candidatos } = dados
  const lista = filtro ? candidatos.filter((c) => c.status === filtro) : candidatos
  const podeEditar = usuario.role === 'admin' || usuario.pode_publicar

  const PROXIMA = { recebida: 'em_analise', em_analise: 'entrevista', entrevista: 'proposta', proposta: 'aprovada' }
  const mudarStatus = async (c, status) => {
    const r = await api.put(`/recrutamento/candidaturas/${c.candidatura_id}`, { status })
    setDados((d) => ({ ...d, candidatos: d.candidatos.map((x) => (x.candidatura_id === c.candidatura_id ? { ...x, status: r.status, status_label: r.status_label } : x)) }))
    toast(r.avisado ? `${c.nome.split(' ')[0]}: ${r.status_label}. Candidato avisado por e-mail.` : 'Etapa atualizada.')
  }

  return (
    <>
      <p><Link to={`${base}/vagas`}>← Vagas</Link></p>
      <div className="cabecalho">
        <div><div className="row" style={{ gap: 10 }}><h1>{vaga.titulo}</h1>{vaga.pcd && <SeloPcD grande />}</div><div className="muted">{vaga.loja_nome || 'Administração'} · {vaga.area_nome || 'Sem área'} · <Status valor={vaga.status} label={vaga.status} /></div></div>
        <span className="spacer" />
        {vaga.status === 'aberta' && !vaga.inscricoes_abertas && <span className="tag laranja">Inscrições encerradas em {dataBR(vaga.encerra_em + 'T12:00:00')}</span>}
        {vaga.status === 'aberta' && <button className="btn sec" onClick={() => setCompartilhar(true)}>Compartilhar</button>}
        {vaga.status === 'aberta' && avisos?.pendentes > 0 && <button className="btn sec" title="Candidatos compatíveis com currículo desatualizado"
          onClick={async () => { const r = await api.post(`/recrutamento/vagas/${id}/avisos`); toast(`${r.enviados} candidato(s) avisado(s) por e-mail.`); recarregarAvisos() }}>
          Avisar banco ({avisos.pendentes})</button>}
        <Link to={`${base}/banco?vaga_id=${vaga.id}`} className="btn sec">Buscar no banco de talentos</Link>
        {podeEditar && <button className="btn" onClick={() => setEditando(true)}>Editar vaga</button>}
      </div>
      <AlcanceVaga id={id} />
      <div className="row" style={{ marginBottom: 14 }}>
        <div className="chips">
          <button className={'chip ' + (!filtro ? 'on' : '')} onClick={() => setFiltro('')}>Todos ({candidatos.length})</button>
          {opcoes?.status_candidatura.map((s) => {
            const n = candidatos.filter((c) => c.status === s.valor).length
            return n ? <button key={s.valor} className={'chip ' + (filtro === s.valor ? 'on' : '')} onClick={() => setFiltro(s.valor)}>{s.label} ({n})</button> : null
          })}
        </div>
      </div>
      <details className="ajuda-curta">
        <summary>Como funciona a nota e as etapas</summary>
        <p>A <b>nota</b> junta a triagem do perfil (área, palavras-chave, escolaridade, turno, cidade e disponibilidade) com o teste, o fit cultural e as perguntas da vaga, quando houver. Quem não atende a uma pergunta obrigatória aparece no fim, sinalizado. Passe o mouse sobre a nota para ver os critérios.</p>
        <p>Cada mudança de etapa (Análise, Entrevista, Proposta, Contratação) envia um e-mail ao candidato e atualiza a barra de progresso dele. Ao <b>encerrar</b>, ele recebe um agradecimento e continua no banco de talentos.</p>
      </details>
      {lista.length === 0 ? <div style={{ marginTop: 16 }}><Vazio>Nenhuma candidatura {filtro ? 'nesta situação' : 'ainda'}.</Vazio></div> : (
        <div className="cartao tabela-wrap" style={{ marginTop: 16 }}>
          <table className="tabela">
            <thead><tr><th title="Triagem do perfil + teste + fit + perguntas">Nota</th><th>Candidato</th><th className="col-sec">Cidade</th><th className="col-sec">Escolaridade</th><th>CV</th><th>Entrevista</th><th>Etapa do processo</th></tr></thead>
            <tbody>{lista.map((c) => (
              <tr key={c.candidatura_id} className="clicavel" onClick={() => setAberto(c.id)}>
                <td><Score valor={c.etapas?.nota_geral ?? c.score} motivos={[`Perfil: ${c.score}`, ...c.motivos]} /></td>
                <td><b>{c.favorito && <span title="Favorito" style={{ color: '#EABC00' }}>★ </span>}{c.nome}</b><div className="small muted so-largo">{c.motivos.slice(0, 2).join(' · ')}</div>
                  <div className="small muted so-estreito">{[c.cidade, c.escolaridade_label].filter(Boolean).join(' · ')}</div>
                  <SelosEtapas e={c.etapas} /></td>
                <td className="col-sec">{c.cidade}</td>
                <td className="col-sec">{c.escolaridade_label}</td>
                <td>{c.tem_cv ? <a href={`/api/recrutamento/candidatos/${c.id}/cv`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>PDF</a> : '—'}</td>
                <td onClick={(e) => e.stopPropagation()} style={{ minWidth: 150 }}>
                  {c.entrevista ? <button className="link-btn" onClick={() => setAgendar(c)}><EntrevistaResumo e={c.entrevista} /></button>
                    : !['reprovada', 'desistiu', 'aprovada'].includes(c.status) && <button className="btn sec sm" onClick={() => setAgendar(c)}>Agendar</button>}</td>
                <td onClick={(e) => e.stopPropagation()}>
                  <div className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                    <select className="input" style={{ padding: '6px 8px', minWidth: 170 }} value={c.status} onChange={(e) => mudarStatus(c, e.target.value)} aria-label="Etapa">
                      {opcoes?.status_candidatura.map((s) => <option key={s.valor} value={s.valor}>{s.label}</option>)}
                    </select>
                    {PROXIMA[c.status] && <button className="btn sm" title={`Avançar para ${opcoes?.status_candidatura.find((s) => s.valor === PROXIMA[c.status])?.label}`} onClick={() => mudarStatus(c, PROXIMA[c.status])}>Avançar ›</button>}
                    {PROXIMA[c.status] && <button className="btn ghost sm" title="Não seguir no processo (envia agradecimento)" onClick={() => mudarStatus(c, 'reprovada')}>Encerrar</button>}
                  </div>
                </td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => { setAberto(null); recarregar() }} />}
      <SugestoesBanco vaga={vaga} onMudou={recarregar} />
      {editando && <VagaForm vaga={vaga} onFechar={() => setEditando(false)} onSalvo={() => { setEditando(false); recarregar() }} />}
      {agendar && <AgendarEntrevista candidatura={agendar} onFechar={() => setAgendar(null)} onSalvo={(msg) => { setAgendar(null); toast(msg); recarregar() }} />}
      {compartilhar && <Modal titulo="Compartilhar vaga" onFechar={() => setCompartilhar(false)} largura={560}>
        <p className="muted" style={{ margin: 0 }}>Divulgue <b>{vaga.titulo}</b>. O link abre a página pública da vaga, com título e imagem na prévia.</p>
        <Compartilhar vaga={vaga} compacto /></Modal>}
    </>
  )
}

// ------------------------------------------------------------------ perfil do candidato
export function CandidatoGaveta({ id, onFechar, onAlterado }) {
  const { usuario } = useAuth()
  const toast = useToast()
  const { dados: c, carregando, erro, setDados } = useDados(() => api.get(`/recrutamento/candidatos/${id}`), [id])
  const [excluir, setExcluir] = useState(false)
  const [disponibilizar, setDisponibilizar] = useState(false)
  const [revisarUm, setRevisarUm] = useState(false)
  const wpp = c?.telefone ? 'https://wa.me/55' + c.telefone.replace(/\D/g, '').replace(/^55/, '') : null
  return (
    <Gaveta titulo={c?.nome || 'Candidato'} subtitulo={c ? `${c.cidade || ''}${c.bairro ? ' · ' + c.bairro : ''}` : ''} onFechar={onFechar}
      acoes={c && <>
        {c.tem_cv && <a className="btn amarelo sm" href={`/api/recrutamento/candidatos/${id}/cv`} target="_blank" rel="noreferrer">Abrir currículo (PDF)</a>}
        {c.email && !c.email.endsWith('@importado.invalid') && <a className="btn sm" href={`mailto:${c.email}`}>E-mail</a>}
        {wpp && c.whatsapp && <a className="btn sm" href={wpp} target="_blank" rel="noreferrer">WhatsApp</a>}
        {usuario.role === 'admin' && <button className="btn sec sm" style={{ background: '#fff' }} onClick={() => setDisponibilizar(true)}>Disponibilizar para usuário</button>}
        <button className="btn sec sm" style={{ background: '#fff' }} aria-pressed={c.favorito}
          onClick={async () => { const r = await api.post(`/recrutamento/candidatos/${id}/favorito`); setDados({ ...c, favorito: r.favorito }); onAlterado?.() }}>
          {c.favorito ? '★ Favorito' : '☆ Favoritar'}</button>
      </>}>
      {carregando ? <Carregando /> : erro ? <Alerta>{erro}</Alerta> : (
        <>
          {c.indicacao && <div className="alerta info">
            <b>{c.indicacao.por || 'A administração'}</b> disponibilizou este currículo para você em {dataBR(c.indicacao.created_at)}.
            {c.indicacao.mensagem && <div style={{ marginTop: 6 }}>“{c.indicacao.mensagem}”</div>}</div>}
          <div className="tags">
            {c.areas.map((a) => <span key={a} className="tag teal">{a}</span>)}
            {c.disponibilidade_imediata && <span className="tag amarelo">Disponibilidade imediata</span>}
            {c.primeiro_emprego && <span className="tag verde">Primeiro emprego</span>}
            {c.pcd && <span className="tag navy">PcD</span>}
            {!c.no_banco && <span className="tag laranja">Fora do banco de talentos</span>}
            {c.importado && <span className="tag amarelo">Importado de PDF (sem conta)</span>}
          </div>
          <dl className="dl">
            <dt>E-mail</dt><dd>{c.email?.endsWith('@importado.invalid') ? 'não identificado no PDF' : c.email}</dd>
            <dt>Telefone</dt><dd>{c.telefone}{c.whatsapp ? ' (WhatsApp)' : ''}</dd>
            <dt>Escolaridade</dt><dd>{c.escolaridade_label}{c.curso ? ` — ${c.curso}` : ''}</dd>
            <dt>Turnos</dt><dd>{c.turnos_lista.join(', ') || '—'}</dd>
            {c.pretensao_salarial && <><dt>Pretensão</dt><dd>{c.pretensao_salarial}</dd></>}
            {c.linkedin && <><dt>LinkedIn / portfólio</dt><dd><a href={c.linkedin.startsWith('http') ? c.linkedin : 'https://' + c.linkedin} target="_blank" rel="noreferrer">{c.linkedin}</a></dd></>}
            <dt>Atualizado em</dt><dd>{dataBR(c.updated_at)}</dd>
          </dl>
          <AnaliseCV analise={c.cv_analise} />
          {c.resumo && <div><h3>Resumo</h3><p className="texto-longo">{c.resumo}</p></div>}
          {c.experiencias && <div><h3>Experiências</h3><p className="texto-longo">{c.experiencias}</p></div>}
          {c.habilidades && <div><h3>Habilidades</h3><div className="tags">{c.habilidades.split(',').filter((h) => h.trim()).map((h) => <span key={h} className="tag">{h.trim()}</span>)}</div></div>}
          <AnotacoesPerfil c={c} id={id} onMudou={(novo) => { setDados({ ...c, ...novo }); onAlterado?.() }} />
          {c.candidaturas?.length > 0 && <div><h3>Candidaturas{usuario.role === 'lojista' ? ' na sua loja' : usuario.role === 'interno' ? ' no seu setor' : ''}</h3>
            <table className="tabela"><tbody>{c.candidaturas.map((x) => <tr key={x.id}><td>{x.titulo}<div className="small muted">{x.loja_nome}</div>
              {x.entrevistas?.filter((e) => e.status !== 'cancelada').map((e) => <div key={e.id} className="small"><EntrevistaResumo e={e} /></div>)}
              <SelosEtapas e={x.etapas} /><ResultadoEtapas e={x.etapas} /></td>
              <td>{dataBR(x.created_at)}</td><td><Status valor={x.status} label={x.status_label} /></td></tr>)}</tbody></table></div>}
          {usuario.role === 'admin' && (
            <div className="row" style={{ borderTop: '1px solid var(--borda)', paddingTop: 16 }}>
              <span className="small muted">Administração:</span>
              {c.tem_cv && <button className="btn sec sm" onClick={() => setRevisarUm(true)}>Revisar este currículo</button>}
              <button className="btn sec sm" onClick={async () => { await api.put(`/admin/candidatos/${id}`, { ativo: !c.ativo }); toast(c.ativo ? 'Candidato desativado.' : 'Candidato reativado.'); onAlterado?.(); onFechar() }}>{c.ativo ? 'Desativar acesso' : 'Reativar acesso'}</button>
              <button className="btn perigo sm" onClick={() => setExcluir(true)}>Excluir cadastro</button>
            </div>)}
          <p className="small muted">Seu acesso a este perfil foi registrado na auditoria (LGPD).</p>
        </>
      )}
      {disponibilizar && <Disponibilizar candidato={c} onFechar={() => setDisponibilizar(false)} />}
      {revisarUm && <RevisarCurriculos ids={[id]} onFechar={() => { setRevisarUm(false); onAlterado?.(); onFechar() }} />}
      {excluir && <Confirmar titulo="Excluir cadastro" perigo botao="Excluir" onFechar={() => setExcluir(false)}
        texto={`Excluir definitivamente o cadastro e o currículo de ${c.nome}?`}
        onConfirmar={async () => { await api.del(`/admin/candidatos/${id}`); toast('Cadastro excluído.'); onAlterado?.(); onFechar() }} />}
    </Gaveta>
  )
}

// ------------------------------------------------------------------ banco de talentos
export function BancoTalentos({ query }) {
  const { usuario, opcoes } = useAuth()
  const admin = usuario.role === 'admin'
  const [f, setF] = useState({ q: '', area: '', escolaridade: '', turno: '', cidade: '', disponibilidade_imediata: false,
    primeiro_emprego: false, pcd: false, com_cv: false, origem: '', setor: '', meu_setor: false, marcador: '', favoritos: false, vaga_id: query.get('vaga_id') || '', somente_banco: admin ? '0' : '1' })
  const [pagina, setPagina] = useState(1)
  const [aberto, setAberto] = useState(null)
  const [revisar, setRevisar] = useState(false)
  const [limpar, setLimpar] = useState(false)
  const [maisFiltros, setMaisFiltros] = useState(false)
  const extrasAtivos = ['escolaridade', 'turno', 'cidade', 'setor', 'marcador', 'origem'].filter((k) => f[k]).length
    + ['disponibilidade_imediata', 'primeiro_emprego', 'pcd', 'com_cv', 'favoritos', 'meu_setor'].filter((k) => f[k]).length
  const fAtrasado = useAtraso(f)
  const { dados: vagas } = useDados(() => api.get('/recrutamento/vagas?status=aberta'))
  const { dados: marcadores } = useDados(() => api.get('/recrutamento/marcadores'))
  const { dados, carregando, erro, recarregar } = useDados(() => api.get('/recrutamento/banco' + qs({ ...fAtrasado, pagina })), [fAtrasado, pagina])
  const set = (k) => (e) => { setPagina(1); setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }

  const podeImportar = admin || usuario.role === 'interno'
  const base = admin ? '/admin' : usuario.role === 'interno' ? '/interno' : '/painel'
  if (!admin && !usuario.ver_banco) return <><div className="cabecalho"><h1>Banco de talentos</h1></div><Alerta tipo="aviso">Seu usuário ainda não tem acesso ao banco de talentos. Solicite a liberação à administração do shopping.</Alerta></>
  const totalPag = dados ? Math.max(1, Math.ceil(dados.total / dados.por_pagina)) : 1
  return (
    <>
      <div className="cabecalho"><h1>{admin ? 'Candidatos e banco de talentos' : 'Banco de talentos'}</h1><span className="spacer" />
        {admin && <button className="btn" onClick={() => setRevisar(true)}>Revisar currículos</button>}
        {admin && <button className="btn sec" onClick={() => setLimpar(true)}>Limpar o que não é currículo</button>}
        {podeImportar && <Link to={`${base}/importar`} className="btn sec">Importar PDFs</Link>}
        <a className="btn sec" href={'/api/recrutamento/banco.csv' + qs(f)}>Exportar CSV</a></div>
      <div className="cartao" style={{ marginBottom: 18 }}>
        <div className="grid-3">
          <Campo label="Busca livre" className="span-2"><input className="input" placeholder="Habilidade, experiência, curso, nome…" value={f.q} onChange={set('q')} /></Campo>
          <Campo label="Comparar com a vaga (triagem)"><select className="input" value={f.vaga_id} onChange={set('vaga_id')}>
            <option value="">— nenhuma —</option>{vagas?.map((v) => <option key={v.id} value={v.id}>{v.titulo}{admin && v.loja_nome ? ` · ${v.loja_nome}` : ''}</option>)}</select></Campo>
          <Campo label="Área"><select className="input" value={f.area} onChange={set('area')}><option value="">Todas permitidas</option>{opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}</select></Campo>
          <div className="mais-filtros span-3"><button type="button" className="link-btn" aria-expanded={maisFiltros} onClick={() => setMaisFiltros(!maisFiltros)}>
            {maisFiltros ? 'Menos filtros' : 'Mais filtros'}{extrasAtivos > 0 && ` (${extrasAtivos} em uso)`}</button></div>
          {(maisFiltros || extrasAtivos > 0) && <>
          <Campo label="Escolaridade mínima"><select className="input" value={f.escolaridade} onChange={set('escolaridade')}><option value="">Qualquer</option>{opcoes?.escolaridades.map((a) => <option key={a.valor} value={a.valor}>{a.label}</option>)}</select></Campo>
          <Campo label="Turno"><select className="input" value={f.turno} onChange={set('turno')}><option value="">Qualquer</option>{opcoes?.turnos.map((a) => <option key={a.valor} value={a.valor}>{a.label}</option>)}</select></Campo>
          <Campo label="Cidade"><input className="input" value={f.cidade} onChange={set('cidade')} /></Campo>
          {usuario.role === 'interno'
            ? <Campo label="Setor"><label className="check" style={{ marginTop: 10 }}><input type="checkbox" checked={f.meu_setor} onChange={set('meu_setor')} />Só sugeridos para {usuario.loja_nome}</label></Campo>
            : <Campo label="Setor sugerido pela análise"><select className="input" value={f.setor} onChange={set('setor')}><option value="">Qualquer</option>{opcoes?.setores?.map((x) => <option key={x}>{x}</option>)}</select></Campo>}
          <Campo label="Marcador"><select className="input" value={f.marcador} onChange={set('marcador')}><option value="">Qualquer</option>
            {marcadores?.map((m) => <option key={m.marcador} value={m.marcador}>{m.marcador} ({m.total})</option>)}</select></Campo>
          <Campo label="Origem"><select className="input" value={f.origem} onChange={set('origem')}><option value="">Todos</option><option value="cadastro">Cadastrados no site</option><option value="importado">Importados de PDF</option></select></Campo>
          <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', alignItems: 'flex-end', paddingBottom: 8 }}>
            <label className="check"><input type="checkbox" checked={f.disponibilidade_imediata} onChange={set('disponibilidade_imediata')} />Disponível já</label>
            <label className="check"><input type="checkbox" checked={f.primeiro_emprego} onChange={set('primeiro_emprego')} />Primeiro emprego</label>
            <label className="check"><input type="checkbox" checked={f.pcd} onChange={set('pcd')} />PcD</label>
            <label className="check"><input type="checkbox" checked={f.com_cv} onChange={set('com_cv')} />Com currículo PDF</label>
            <label className="check"><input type="checkbox" checked={f.favoritos} onChange={set('favoritos')} />★ Só meus favoritos</label>
            {admin && <label className="check"><input type="checkbox" checked={f.somente_banco === '1'} onChange={(e) => setF({ ...f, somente_banco: e.target.checked ? '1' : '0' })} />Só quem está no banco</label>}
          </div>
          </>}
        </div>
      </div>
      {erro ? <Alerta>{erro}</Alerta> : carregando && !dados ? <Carregando /> : (
        <>
          <p className="muted"><b>{dados.total}</b> perfil(is) encontrado(s){f.vaga_id ? ', ordenados pela aderência à vaga' : ', ordenados por completude do perfil'}.</p>
          {dados.itens.length === 0 ? <Vazio>Nenhum perfil com esses filtros.</Vazio> : (
            <div className="cartao tabela-wrap">
              <table className="tabela">
                <thead><tr>{f.vaga_id && <th>Aderência</th>}<th>Candidato</th><th>Áreas</th><th>Escolaridade</th><th>Turnos</th><th>Perfil</th><th>Atualizado</th></tr></thead>
                <tbody>{dados.itens.map((c) => (
                  <tr key={c.id} className="clicavel" onClick={() => setAberto(c.id)}>
                    {f.vaga_id && <td><Score valor={c.score} motivos={c.motivos} /></td>}
                    <td><b>{c.favorito && <span title="Favorito" style={{ color: '#EABC00' }}>★ </span>}{c.nome}</b>{c.importado && <span className="tag amarelo" style={{ marginLeft: 6 }}>PDF</span>}<div className="small muted">{c.cidade}{c.bairro ? ` · ${c.bairro}` : ''}</div>
                      {c.marcadores?.length > 0 && <div className="tags" style={{ marginTop: 4 }}>{c.marcadores.map((m) => <span key={m} className="tag teal">{m}</span>)}</div>}</td>
                    <td className="small">{c.areas.join(', ')}{c.setores_sugeridos?.length > 0 && <div className="tags" style={{ marginTop: 4 }}>{c.setores_sugeridos.map((x) => <span key={x} className="tag amarelo">{x}</span>)}</div>}</td>
                    <td className="small">{c.escolaridade_label}</td>
                    <td className="small">{c.turnos_lista.join(', ')}</td>
                    <td style={{ minWidth: 90 }}><div className="small">{c.completude}%{c.tem_cv ? ' · PDF' : ''}</div><div className="progresso" style={{ height: 5 }}><i style={{ width: c.completude + '%' }} /></div></td>
                    <td className="small">{dataBR(c.updated_at)}</td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
          {totalPag > 1 && <div className="paginacao">
            <button className="btn sec sm" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>← Anterior</button>
            <span className="small">Página {pagina} de {totalPag}</span>
            <button className="btn sec sm" disabled={pagina >= totalPag} onClick={() => setPagina(pagina + 1)}>Próxima →</button></div>}
        </>
      )}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => setAberto(null)} onAlterado={recarregar} />}
      {limpar && <LimparNaoCurriculos onFechar={() => { setLimpar(false); recarregar() }} onAbrir={(id) => setAberto(id)} />}
      {revisar && <RevisarCurriculos onFechar={() => { setRevisar(false); recarregar() }} onAbrir={(id) => { setRevisar(false); setAberto(id); recarregar() }} />}
    </>
  )
}

// ------------------------------------------------------------------ revisão detalhada dos currículos do banco (admin)
const CAMPOS_MUDANCA = { nome: 'Nome', areas: 'Áreas', setores: 'Setores sugeridos', escolaridade: 'Escolaridade', cidade: 'Cidade' }

export function RevisarCurriculos({ onFechar, onAbrir, ids }) {
  const { opcoes } = useAuth()
  const [escopo, setEscopo] = useState('importados')
  const [res, setRes] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState('')
  const esc = (v) => opcoes?.escolaridades.find((e) => e.valor === v)?.label || v || '—'
  const fmt = (k, v) => (Array.isArray(v) ? (v.length ? v.join(', ') : '—') : k === 'escolaridade' ? esc(v) : v || '—')
  const executar = async () => {
    setOcupado(true); setErro('')
    try { setRes(await api.post('/recrutamento/revisar', ids ? { ids } : { escopo })) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const r = res?.resumo
  return (
    <Modal titulo={ids ? 'Revisar currículo' : 'Revisar currículos do banco'} onFechar={onFechar} largura={900}
      rodape={<><button className="btn sec" onClick={onFechar}>{res ? 'Concluir' : 'Cancelar'}</button>
        {!res && <button className="btn" onClick={executar} disabled={ocupado}>{ocupado ? 'Revisando… isso pode levar alguns minutos' : 'Iniciar revisão'}</button>}</>}>
      {!res ? <>
        <p style={{ margin: 0 }}>O sistema relê cada PDF do início ao fim e refaz a <b>análise completa</b>: nome próprio, contato, cidade, escolaridade, experiências, cursos, idiomas, habilidades, áreas e setores sugeridos. Depois <b>atualiza os dados da triagem e recalcula a aderência</b> de todas as candidaturas.</p>
        {!ids && <div className="chips">
          <button type="button" className={'chip ' + (escopo === 'importados' ? 'on' : '')} onClick={() => setEscopo('importados')}>Só os importados de PDF (recomendado)</button>
          <button type="button" className={'chip ' + (escopo === 'todos' ? 'on' : '')} onClick={() => setEscopo('todos')}>Todos os currículos em PDF</button>
        </div>}
        <Alerta tipo="info">Nos perfis <b>importados</b>, os dados da triagem são substituídos pelo resultado da nova análise. Nos perfis <b>cadastrados pelo próprio candidato</b>, o que ele digitou é mantido: só a leitura do PDF é renovada (ela também conta na triagem).</Alerta>
        <Alerta>{erro}</Alerta>
      </> : <>
        <div className="kpis" style={{ marginBottom: 0 }}>
          <div className="kpi"><small>Revisados</small><b>{r.total}</b></div>
          <div className="kpi"><small>Atualizados</small><b>{r.atualizado}</b><span className="small muted">{r.sem_mudanca} já estavam corretos</span></div>
          <div className="kpi"><small>Nomes corrigidos</small><b>{r.nomes_corrigidos}</b><span className="small muted">{r.areas_alteradas} com áreas alteradas</span></div>
          <div className="kpi"><small>Sem texto (escaneados)</small><b>{r.sem_texto}</b><span className="small muted">revisar manualmente</span></div>
        </div>
        {r.ia && <Alerta tipo="ok">A leitura com IA também foi agendada e vai refinar os perfis nos próximos minutos.</Alerta>}
        {res.itens.length > 0 ? (
          <div className="tabela-wrap" style={{ maxHeight: 420, overflowY: 'auto' }}>
            <table className="tabela"><thead><tr><th>Candidato</th><th>O que mudou</th><th /></tr></thead>
              <tbody>{res.itens.map((i) => (
                <tr key={i.id}>
                  <td><b>{i.nome || `#${i.id}`}</b>{!i.importado && i.status === 'atualizado' && <div className="small muted">cadastrado pelo candidato</div>}</td>
                  <td className="small">
                    {i.status === 'sem_texto' && <span className="tag amarelo">PDF sem texto — revisar manualmente</span>}
                    {i.status === 'erro' && <span className="tag laranja">Erro ao ler o arquivo</span>}
                    {i.status === 'arquivo_ausente' && <span className="tag laranja">Arquivo não encontrado</span>}
                    {Object.entries(i.mudancas || {}).map(([k, m]) => (
                      <div key={k}><b>{CAMPOS_MUDANCA[k]}:</b> <span className="muted" style={{ textDecoration: 'line-through' }}>{fmt(k, m.antes)}</span> → {fmt(k, m.depois)}</div>))}
                  </td>
                  <td>{onAbrir && <button className="btn ghost sm" onClick={() => onAbrir(i.id)}>Abrir</button>}</td>
                </tr>))}</tbody></table>
          </div>) : <Vazio>Nenhuma alteração: os dados da triagem já estavam de acordo com os currículos.</Vazio>}
      </>}
    </Modal>
  )
}

// ------------------------------------------------------------------ análise automática do PDF
export function AnaliseCV({ analise, titulo = 'Análise completa do currículo (PDF)' }) {
  const { opcoes } = useAuth()
  if (!analise) return null
  const esc = opcoes?.escolaridades.find((e) => e.valor === analise.escolaridade)?.label
  const lista = (itens) => <ul className="lista-analise">{itens.map((i) => <li key={i}>{i}</li>)}</ul>
  return (
    <div className="analise">
      <div className="row" style={{ marginBottom: 10 }}>
        <span className="marca-ia" aria-hidden="true" />
        <b>{titulo}</b><span className="spacer" />
        <span className={'tag ' + (analise.metodo === 'ia' ? 'teal' : '')}>{analise.metodo === 'ia' ? 'Análise com IA' : 'Análise automática'}</span>
      </div>
      {!analise.tem_texto ? <Alerta tipo="aviso">{analise.aviso}</Alerta> : (<>
        {analise.resumo_ia && <p style={{ margin: '0 0 12px' }}>{analise.resumo_ia}</p>}
        <dl className="dl">
          {analise.nome && <><dt>Nome identificado</dt><dd>{analise.nome}</dd></>}
          {analise.setores_sugeridos?.length > 0 && <><dt>Setores sugeridos</dt><dd><div className="tags">{analise.setores_sugeridos.map((a) => <span key={a} className="tag amarelo">{a}</span>)}</div></dd></>}
          {analise.areas?.length > 0 && <><dt>Áreas identificadas</dt><dd><div className="tags">{analise.areas.map((a) => <span key={a} className="tag teal">{a}</span>)}</div></dd></>}
          {analise.objetivo && <><dt>Objetivo</dt><dd>{analise.objetivo}</dd></>}
          {esc && <><dt>Escolaridade</dt><dd>{esc}</dd></>}
          {analise.anos_experiencia > 0 && <><dt>Experiência estimada</dt><dd>≈ {String(analise.anos_experiencia).replace('.', ',')} ano(s)</dd></>}
          {analise.experiencias?.length > 0 && <><dt>Experiências</dt><dd>{lista(analise.experiencias)}</dd></>}
          {analise.cursos?.length > 0 && <><dt>Cursos</dt><dd>{lista(analise.cursos)}</dd></>}
          {analise.idiomas?.length > 0 && <><dt>Idiomas</dt><dd>{analise.idiomas.join(', ')}</dd></>}
          {analise.pontos_fortes?.length > 0 && <><dt>Pontos fortes</dt><dd>{lista(analise.pontos_fortes)}</dd></>}
          {analise.cidade && <><dt>Cidade citada</dt><dd>{analise.cidade}</dd></>}
          {analise.cnh && <><dt>CNH</dt><dd>Mencionada no currículo</dd></>}
          {analise.habilidades?.length > 0 && <><dt>Habilidades</dt><dd><div className="tags">{analise.habilidades.map((h) => <span key={h} className="tag">{h}</span>)}</div></dd></>}
        </dl>
      </>)}
    </div>
  )
}

// ------------------------------------------------------------------ importação de PDFs recebidos por e-mail
const STATUS_IMPORT = { ignorado: ['Ignorado', ''], criado: ['Novo no banco', 'teal'], atualizado: ['Atualizado', 'amarelo'], ja_cadastrado: ['Já tinha cadastro', 'navy'], erro: ['Erro', 'laranja'], enviando: ['Analisando…', ''] }

export function ImportarPDFs() {
  const { opcoes, usuario } = useAuth()
  const toast = useToast()
  const [revisar, setRevisar] = useState(false)
  const { dados: vagas } = useDados(() => api.get('/recrutamento/vagas?status=aberta'))
  const [area, setArea] = useState('')
  const [vaga, setVaga] = useState('')
  const [itens, setItens] = useState([])
  const [arrastando, setArrastando] = useState(false)
  const [aberto, setAberto] = useState(null)
  const [ocupado, setOcupado] = useState(false)

  const enviarForm = async (url, file) => {
    const fd = new FormData()
    fd.append('arquivo', file)
    if (area) fd.append('area_id', area)
    if (vaga) fd.append('vaga_id', vaga)
    const r = await fetch(url, { method: 'POST', body: fd, headers: { 'X-Requested-With': 'talentos' }, credentials: 'same-origin' })
    const d = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(d.erro || 'Falha no envio')
    return d
  }

  const processarZip = async (zips) => {
    for (const z of zips) {
      const id = Date.now() + Math.random()
      setItens((it) => [{ id, arquivo: z.name, status: 'enviando' }, ...it])
      try {
        const d = await enviarForm('/api/recrutamento/importar-zip', z)
        const r = d.resumo
        setItens((it) => [...d.itens.map((x, i) => ({ ...x, id: `${id}-${i}`, arquivo: `${z.name} › ${x.arquivo}` })), ...it.filter((x) => x.id !== id)])
        toast(`${z.name}: ${r.criado} novo(s), ${r.atualizado} atualizado(s), ${r.ja_cadastrado} já cadastrado(s), ${r.ignorado + r.erro} ignorado(s)/com erro.`)
      } catch (e) {
        setItens((it) => it.map((x) => (x.id === id ? { ...x, status: 'erro', erro: e.message } : x)))
      }
    }
  }

  const processar = async (files) => {
    const lista = [...files]
    const zips = lista.filter((f) => f.name.toLowerCase().endsWith('.zip'))
    const pdfs = lista.filter((f) => /\.(pdf|docx|doc|odt|rtf)$/i.test(f.name) || f.type === 'application/pdf')
    if (!pdfs.length && !zips.length) return toast('Envie arquivos PDF, Word (.docx/.doc) ou ZIP.', 'erro')
    setOcupado(true)
    if (zips.length) await processarZip(zips)
    const base = Date.now()
    const novos = pdfs.map((f, i) => ({ id: base + i, arquivo: f.name, status: 'enviando' }))
    setItens((it) => [...novos, ...it])
    for (let i = 0; i < pdfs.length; i++) {
      let res
      try { res = await enviarForm('/api/recrutamento/importar', pdfs[i]) }
      catch (e) { res = { status: 'erro', erro: e.message } }
      setItens((it) => it.map((x) => (x.id === novos[i].id ? { ...x, ...res, arquivo: novos[i].arquivo } : x)))
    }
    setOcupado(false)
  }

  return (
    <>
      <div className="cabecalho"><h1>Importar currículos (PDF ou Word)</h1><span className="spacer" />
        {usuario.role === 'admin' && <button className="btn ghost sm" onClick={() => setRevisar(true)}>Revisar currículos do banco</button>}</div>
      {revisar && <RevisarCurriculos onFechar={() => setRevisar(false)} />}
      <p className="muted" style={{ maxWidth: 760 }}>Arraste os currículos que chegam pelo e-mail — <b>PDF</b> ou <b>Word (.docx, .doc)</b>, soltos ou compactados em um arquivo <b>.zip</b> (pode ter pastas dentro). Arquivos Word são <b>convertidos em PDF automaticamente</b>. O sistema lê cada arquivo, identifica nome, contato, cidade, escolaridade, áreas, habilidades e tempo de experiência, e coloca o perfil no banco de talentos já pronto para a triagem. Se a pessoa se cadastrar depois com o mesmo e-mail, ela assume o perfil.</p>
      <div className="cartao" style={{ marginBottom: 18 }}>
        <div className="grid-2" style={{ marginBottom: 16 }}>
          <Campo label="Área (opcional)" ajuda="Adicionada a todos os PDFs deste envio, além das detectadas."><select className="input" value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">Detectar automaticamente</option>{opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}</select></Campo>
          <Campo label="Vincular a uma vaga (opcional)" ajuda="Cria a candidatura e calcula a aderência."><select className="input" value={vaga} onChange={(e) => setVaga(e.target.value)}>
            <option value="">Só banco de talentos</option>{vagas?.map((v) => <option key={v.id} value={v.id}>{v.titulo}{v.loja_nome ? ` · ${v.loja_nome}` : ''}</option>)}</select></Campo>
        </div>
        <label className={'soltar ' + (arrastando ? 'on' : '')}
          onDragOver={(e) => { e.preventDefault(); setArrastando(true) }} onDragLeave={() => setArrastando(false)}
          onDrop={(e) => { e.preventDefault(); setArrastando(false); processar(e.dataTransfer.files) }}>
          <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#007879" strokeWidth="1.6"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12" /></svg>
          <b>{ocupado ? 'Analisando os arquivos… (um .zip grande pode levar alguns minutos)' : 'Arraste PDFs, arquivos Word ou um .zip aqui, ou clique para selecionar'}</b>
          <span className="small muted">Vários arquivos de uma vez · PDF ou Word até 5 MB · ZIP até 100 MB / 300 currículos</span>
          <input type="file" accept=".pdf,.docx,.doc,.odt,.rtf,application/pdf,application/zip,.zip" multiple hidden onChange={(e) => { processar(e.target.files); e.target.value = '' }} />
        </label>
      </div>
      {itens.length > 0 && (
        <div className="cartao tabela-wrap">
          <table className="tabela">
            <thead><tr><th>Arquivo</th><th>Resultado</th><th>Nome identificado</th><th>Contato</th><th>Áreas</th><th>Escolaridade</th>{vaga && <th>Aderência</th>}</tr></thead>
            <tbody>{itens.map((x) => (
              <tr key={x.id} className={x.candidato_id ? 'clicavel' : ''} onClick={() => x.candidato_id && setAberto(x.candidato_id)}>
                <td className="small">{x.arquivo}{x.convertido_de && <div><span className="tag">Word → PDF</span></div>}</td>
                <td><span className={'tag ' + (STATUS_IMPORT[x.status]?.[1] || '')}>{STATUS_IMPORT[x.status]?.[0] || x.status}</span>
                  {x.erro && <div className="small" style={{ color: 'var(--erro)' }}>{x.erro}</div>}
                  {x.analise && !x.analise.tem_texto && <div className="small" style={{ color: 'var(--ocre)' }}>PDF escaneado: revisar</div>}</td>
                <td><b>{x.nome}</b></td>
                <td className="small">{x.email}<br />{x.telefone}</td>
                <td className="small">{x.areas?.join(', ')}</td>
                <td className="small">{x.escolaridade_label}</td>
                {vaga && <td>{x.score != null && <Score valor={x.score} />}</td>}
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => setAberto(null)} />}
    </>
  )
}

// ------------------------------------------------------------------ disponibilizar currículo para usuários (admin)
export function Disponibilizar({ candidato, onFechar }) {
  const toast = useToast()
  const { dados: usuarios } = useDados(() => api.get('/admin/usuarios'))
  const { dados: atuais, recarregar } = useDados(() => api.get(`/recrutamento/candidatos/${candidato.id}/indicacoes`), [candidato.id])
  const [sel, setSel] = useState([])
  const [busca, setBusca] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [notificar, setNotificar] = useState(true)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const equipe = (usuarios || []).filter((u) => u.ativo && u.role !== 'admin')
    .filter((u) => !busca || `${u.nome} ${u.email} ${u.loja_nome}`.toLowerCase().includes(busca.toLowerCase()))
  const comAcesso = new Set((atuais || []).map((a) => a.para_user_id))
  const alterna = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  const enviar = async () => {
    setErro(''); setOcupado(true)
    try {
      const r = await api.post(`/recrutamento/candidatos/${candidato.id}/indicacoes`, { user_ids: sel, mensagem, notificar })
      toast(`Currículo disponibilizado para ${r.usuarios.join(', ')}.`); setSel([]); setMensagem(''); recarregar()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const grupo = (tipo, titulo) => {
    const lista = equipe.filter((u) => u.role === tipo)
    if (!lista.length) return null
    return (<div><div className="rotulo" style={{ margin: '4px 0 8px' }}>{titulo}</div>
      <div className="lista-usuarios">{lista.map((u) => (
        <label key={u.id} className={'item-usuario ' + (sel.includes(u.id) ? 'on' : '')}>
          <input type="checkbox" checked={sel.includes(u.id)} onChange={() => alterna(u.id)} />
          <span><b>{u.nome}</b><span className="small muted"> · {u.loja_nome}</span>
            {comAcesso.has(u.id) && <span className="tag teal" style={{ marginLeft: 6 }}>já tem acesso</span>}</span>
        </label>))}</div></div>)
  }
  return (
    <Modal titulo={`Disponibilizar currículo — ${candidato.nome}`} onFechar={onFechar} largura={640}
      rodape={<><button className="btn sec" onClick={onFechar}>Fechar</button>
        <button className="btn" disabled={!sel.length || ocupado} onClick={enviar}>{ocupado ? 'Enviando…' : `Disponibilizar${sel.length ? ` (${sel.length})` : ''}`}</button></>}>
      <p className="muted" style={{ margin: 0 }}>O usuário passa a ver este perfil e o PDF em <b>Indicados para mim</b>, mesmo fora das áreas que ele normalmente consulta. O acesso fica registrado na auditoria.</p>
      <input className="input" placeholder="Buscar usuário, loja ou setor…" value={busca} onChange={(e) => setBusca(e.target.value)} />
      {!usuarios ? <Carregando /> : equipe.length === 0 ? <Vazio>Nenhum lojista ou usuário de setor cadastrado.</Vazio> : <>
        {grupo('interno', 'Setores internos')}
        {grupo('lojista', 'Lojistas')}
      </>}
      <Campo label="Recado (opcional)"><textarea className="input" style={{ minHeight: 70 }} placeholder="Ex.: Perfil bom para a vaga de caixa do fim de semana." value={mensagem} onChange={(e) => setMensagem(e.target.value)} /></Campo>
      <label className="check"><input type="checkbox" checked={notificar} onChange={(e) => setNotificar(e.target.checked)} />Avisar por e-mail</label>
      <Alerta>{erro}</Alerta>
      {atuais?.length > 0 && <div>
        <div className="rotulo" style={{ marginBottom: 6 }}>Quem já tem acesso</div>
        <table className="tabela"><tbody>{atuais.map((a) => (
          <tr key={a.id}><td><b>{a.nome}</b><div className="small muted">{a.loja_nome} · por {a.por || '—'} em {dataBR(a.created_at)}</div></td>
            <td className="small">{a.visto_em ? `Visto em ${dataBR(a.visto_em)}` : 'Ainda não viu'}</td>
            <td><button className="btn ghost sm" onClick={async () => { await api.del(`/recrutamento/indicacoes/${a.id}`); toast('Acesso removido.'); recarregar() }}>Remover acesso</button></td></tr>))}</tbody></table>
      </div>}
    </Modal>
  )
}

// ------------------------------------------------------------------ indicados para mim (lojista / setor)
export function Indicados({ query }) {
  const { recarregar: recarregarUsuario } = useAuth()
  const { dados, carregando, recarregar } = useDados(() => api.get('/recrutamento/indicados'))
  const [aberto, setAberto] = useState(query.get('candidato') ? Number(query.get('candidato')) : null)
  if (carregando && !dados) return <Carregando />
  return (
    <>
      <div className="cabecalho"><h1>Indicados para mim</h1></div>
      <p className="muted">Currículos que a administração do shopping disponibilizou para você.</p>
      {dados.length === 0 ? <Vazio>Nenhum currículo indicado para você ainda.</Vazio> : (
        <div className="cartao tabela-wrap"><table className="tabela">
          <thead><tr><th>Candidato</th><th>Áreas</th><th>Recado</th><th>Indicado por</th><th>Data</th></tr></thead>
          <tbody>{dados.map((c) => (
            <tr key={c.indicacao_id} className="clicavel" onClick={() => setAberto(c.id)}>
              <td><b>{c.nome}</b>{!c.visto_em && <span className="tag laranja" style={{ marginLeft: 6 }}>novo</span>}<div className="small muted">{c.cidade}{c.tem_cv ? ' · PDF' : ''}</div></td>
              <td className="small">{c.areas.join(', ')}</td>
              <td className="small" style={{ maxWidth: 280 }}>{c.mensagem}</td>
              <td className="small">{c.por}</td>
              <td className="small">{dataBR(c.indicado_em)}</td>
            </tr>))}</tbody></table></div>)}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => { setAberto(null); recarregar(); recarregarUsuario() }} />}
    </>
  )
}

// ------------------------------------------------------------------ alcance da vaga (quantas pessoas viram)
const ORIGEM_NOME = { whatsapp: 'WhatsApp', instagram: 'Instagram', facebook: 'Facebook', linkedin: 'LinkedIn', telegram: 'Telegram',
  link: 'Link copiado', google: 'Google', email: 'E-mail', site: 'Navegando no site', direto: 'Acesso direto', outro: 'Outros sites' }

export function AlcanceVaga({ id }) {
  const { dados: d } = useDados(() => api.get(`/recrutamento/vagas/${id}/visualizacoes`), [id])
  if (!d) return null
  const maxO = Math.max(1, ...d.por_origem.map((o) => o.pessoas))
  const dias = []
  for (let i = 13; i >= 0; i--) {
    const dt = new Date(Date.now() - i * 86400000).toISOString().slice(0, 10)
    dias.push({ dia: dt, pessoas: d.por_dia.find((x) => x.dia === dt)?.pessoas || 0 })
  }
  const maxD = Math.max(1, ...dias.map((x) => x.pessoas))
  return (
    <div className="cartao" style={{ marginBottom: 18 }}>
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Alcance da vaga</h2></div>
      <div className="alcance">
        <div className="alcance-num"><b>{d.pessoas}</b><small>pessoas viram</small></div>
        <div className="alcance-num"><b>{d.candidaturas}</b><small>se candidataram</small></div>
        <div className="alcance-num"><b>{String(d.conversao).replace('.', ',')}%</b><small>conversão</small></div>
        <div className="alcance-dias" title="Pessoas por dia (últimos 14 dias)">
          {dias.map((x) => <i key={x.dia} style={{ height: `${Math.max(4, (x.pessoas / maxD) * 100)}%`, opacity: x.pessoas ? 1 : 0.25 }} title={`${x.dia.split('-').reverse().slice(0, 2).join('/')}: ${x.pessoas}`} />)}
          <small>últimos 14 dias</small>
        </div>
      </div>
      {d.por_origem.length > 0 ? <div className="barras" style={{ marginTop: 16 }}>{d.por_origem.map((o) => (
        <div key={o.origem} className="barra-linha"><span>{ORIGEM_NOME[o.origem] || o.origem}</span>
          <span className="trilho"><i style={{ width: `${(o.pessoas / maxO) * 100}%` }} /></span><b>{o.pessoas}</b></div>))}</div>
        : <p className="small muted" style={{ margin: '12px 0 0' }}>Ninguém abriu a vaga ainda. Use o botão <b>Compartilhar</b> para divulgar: cada rede é identificada aqui.</p>}
      <p className="small muted" style={{ margin: '12px 0 0' }}>Cada pessoa conta uma vez por dia. Acessos da equipe logada e de robôs não entram na conta.</p>
    </div>
  )
}

// ------------------------------------------------------------------ limpeza: avaliar e apagar o que não é currículo
const CLASSE = { nao_curriculo: ['Não é currículo', 'laranja'], incerto: ['Incerto', 'amarelo'], sem_texto: ['Sem texto (escaneado)', ''] }

export function LimparNaoCurriculos({ onFechar, onAbrir }) {
  const toast = useToast()
  const [res, setRes] = useState(null)
  const [sel, setSel] = useState([])
  const [etapa, setEtapa] = useState('inicio') // inicio | lista | confirmar | fim
  const [ocupado, setOcupado] = useState(false)
  const [apagados, setApagados] = useState(0)
  const avaliar = async () => {
    setOcupado(true)
    try {
      const r = await api.post('/recrutamento/limpeza/avaliar')
      setRes(r); setSel(r.itens.filter((i) => i.classe === 'nao_curriculo').map((i) => i.id)); setEtapa('lista')
    } finally { setOcupado(false) }
  }
  const apagar = async () => {
    setOcupado(true)
    try { const r = await api.post('/recrutamento/limpeza/apagar', { ids: sel }); setApagados(r.apagados); setEtapa('fim'); toast(`${r.apagados} registro(s) apagado(s).`) }
    finally { setOcupado(false) }
  }
  const alterna = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  return (
    <Modal titulo="Limpar o que não é currículo" onFechar={onFechar} largura={940} rodape={<>
      <button className="btn sec" onClick={onFechar}>{etapa === 'fim' ? 'Concluir' : 'Cancelar'}</button>
      {etapa === 'inicio' && <button className="btn" disabled={ocupado} onClick={avaliar}>{ocupado ? 'Avaliando…' : 'Avaliar arquivos'}</button>}
      {etapa === 'lista' && <button className="btn perigo" disabled={!sel.length} onClick={() => setEtapa('confirmar')}>Apagar {sel.length} selecionado(s)</button>}
      {etapa === 'confirmar' && <><button className="btn sec" onClick={() => setEtapa('lista')}>Voltar</button>
        <button className="btn perigo" disabled={ocupado} onClick={apagar}>{ocupado ? 'Apagando…' : `Sim, apagar ${sel.length} definitivamente`}</button></>}
    </>}>
      {etapa === 'inicio' && <>
        <p style={{ margin: 0 }}>O sistema lê todos os PDFs <b>importados</b> (pela tela de importação, ZIP ou busca no e-mail) e identifica o que <b>não é currículo</b>: boletos, notas fiscais, comprovantes, contratos, certificados, relatórios etc. Primeiro você vê a lista com o motivo de cada um; nada é apagado sem a sua confirmação.</p>
        <Alerta tipo="info">Contas criadas pelos próprios candidatos nunca entram nesta limpeza.</Alerta>
      </>}
      {etapa === 'lista' && res && <>
        <p style={{ margin: 0 }}><b>{res.curriculos_ok}</b> arquivo(s) reconhecido(s) como currículo e mantido(s). <b>{res.itens.length}</b> para sua decisão — os marcados como <b>não é currículo</b> já vêm selecionados; os <b>incertos</b> e <b>escaneados</b> ficam desmarcados para você conferir.</p>
        {res.itens.length === 0 ? <Vazio>Tudo certo: todos os arquivos importados parecem currículos.</Vazio> : (
          <div className="tabela-wrap" style={{ maxHeight: 440, overflowY: 'auto' }}>
            <table className="tabela"><thead><tr><th style={{ width: 36 }}>
              <input type="checkbox" aria-label="Selecionar todos" checked={sel.length === res.itens.length} onChange={(e) => setSel(e.target.checked ? res.itens.map((i) => i.id) : [])} /></th>
              <th>Arquivo</th><th>Avaliação</th><th>Trecho do conteúdo</th><th /></tr></thead>
              <tbody>{res.itens.map((i) => (
                <tr key={i.id}>
                  <td><input type="checkbox" checked={sel.includes(i.id)} onChange={() => alterna(i.id)} aria-label={`Selecionar ${i.arquivo}`} /></td>
                  <td><b className="small">{i.arquivo}</b><div className="small muted">{i.nome}{i.candidaturas ? ` · ${i.candidaturas} candidatura(s)` : ''}</div></td>
                  <td><span className={'tag ' + CLASSE[i.classe][1]}>{CLASSE[i.classe][0]}</span><div className="small muted" style={{ marginTop: 4 }}>{i.motivos.join(' · ')}</div></td>
                  <td className="small muted" style={{ maxWidth: 300 }}>{i.trecho || '—'}</td>
                  <td>{onAbrir && <a className="small" href={`/api/recrutamento/candidatos/${i.id}/cv`} target="_blank" rel="noreferrer">Ver PDF</a>}</td>
                </tr>))}</tbody></table>
          </div>)}
      </>}
      {etapa === 'confirmar' && <Alerta>Você vai apagar <b>definitivamente</b> {sel.length} registro(s) e os PDFs correspondentes. Essa ação não pode ser desfeita.</Alerta>}
      {etapa === 'fim' && <Alerta tipo="ok">{apagados} registro(s) que não eram currículos foram apagados. A ação ficou registrada na auditoria.</Alerta>}
    </Modal>
  )
}


// ------------------------------------------------------------------ entrevistas
const MODALIDADE = { presencial: 'Presencial', video: 'Vídeo', telefone: 'Telefone' }
const COR_ENTREVISTA = { agendada: 'navy', confirmada: 'verde', remarcar: 'laranja', realizada: 'teal', cancelada: '' }

export function dataHoraLocal(inicio) {
  if (!inicio) return ''
  const [d, h] = inicio.split('T')
  const [a, m, dia] = d.split('-')
  return `${dia}/${m}/${a} ${h.slice(0, 5)}`
}

export function EntrevistaResumo({ e }) {
  return <span className="small" style={{ textAlign: 'left' }}>📅 {dataHoraLocal(e.inicio)}<br />
    <span className={'tag ' + (COR_ENTREVISTA[e.status] || '')}>{e.status_label}</span></span>
}

function AgendarEntrevista({ candidatura: c, onFechar, onSalvo }) {
  const e = c.entrevista
  const amanha = new Date(Date.now() + 86400000).toISOString().slice(0, 10)
  const [f, setF] = useState(e ? { data: e.inicio.slice(0, 10), hora: e.inicio.slice(11, 16), duracao_min: e.duracao_min, modalidade: e.modalidade, local: e.local || '', observacao: e.observacao || '' }
    : { data: amanha, hora: '10:00', duracao_min: 30, modalidade: 'presencial', local: '', observacao: '' })
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const set = (k) => (ev) => setF({ ...f, [k]: ev.target.value })
  const corpo = () => ({ inicio: `${f.data}T${f.hora}`, duracao_min: f.duracao_min, modalidade: f.modalidade, local: f.local, observacao: f.observacao })
  const executar = async (fn, msg) => {
    setErro(''); setOcupado(true)
    try { const r = await fn(); onSalvo(r.avisado ? `${msg} ${c.nome.split(' ')[0]} recebeu o convite por e-mail.` : msg) }
    catch (ex) { setErro(ex.message) } finally { setOcupado(false) }
  }
  const ativa = e && !['cancelada', 'realizada'].includes(e.status)
  return (
    <Modal titulo={`${ativa ? 'Entrevista' : 'Agendar entrevista'} — ${c.nome}`} onFechar={onFechar} largura={620} rodape={<>
      {ativa && <button className="btn ghost" disabled={ocupado} onClick={() => executar(() => api.put(`/recrutamento/entrevistas/${e.id}`, { acao: 'realizada' }), 'Entrevista marcada como realizada.')}>Marcar como realizada</button>}
      {ativa && <button className="btn perigo" disabled={ocupado} onClick={() => executar(() => api.put(`/recrutamento/entrevistas/${e.id}`, { acao: 'cancelar' }), 'Entrevista cancelada.')}>Cancelar entrevista</button>}
      <span className="spacer" />
      <button className="btn sec" onClick={onFechar}>Fechar</button>
      <button className="btn" disabled={ocupado} onClick={() => executar(() => (ativa ? api.put(`/recrutamento/entrevistas/${e.id}`, { acao: 'remarcar', ...corpo() }) : api.post(`/recrutamento/candidaturas/${c.candidatura_id}/entrevistas`, corpo())), ativa ? 'Entrevista remarcada.' : 'Entrevista agendada.')}>
        {ocupado ? 'Salvando…' : ativa ? 'Remarcar e avisar' : 'Agendar e enviar convite'}</button>
    </>}>
      {e && <Alerta tipo={e.status === 'remarcar' ? 'aviso' : 'info'}>Situação: <b>{e.status_label}</b> · {dataHoraLocal(e.inicio)}{e.resposta && <div style={{ marginTop: 6 }}>Mensagem do candidato: “{e.resposta}”</div>}</Alerta>}
      <div className="grid-3" style={{ marginTop: 12 }}>
        <Campo label="Data"><input className="input" type="date" value={f.data} onChange={set('data')} /></Campo>
        <Campo label="Horário"><input className="input" type="time" value={f.hora} onChange={set('hora')} /></Campo>
        <Campo label="Duração"><select className="input" value={f.duracao_min} onChange={set('duracao_min')}>{[15, 20, 30, 45, 60, 90].map((m) => <option key={m} value={m}>{m} min</option>)}</select></Campo>
        <Campo label="Formato"><select className="input" value={f.modalidade} onChange={set('modalidade')}>{Object.entries(MODALIDADE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Campo>
        <Campo label={f.modalidade === 'video' ? 'Link da chamada' : f.modalidade === 'telefone' ? 'Quem liga / número' : 'Local'} className="span-2">
          <input className="input" placeholder={f.modalidade === 'presencial' ? 'Ex.: Loja X, piso L1 — procurar a gerente Maria' : ''} value={f.local} onChange={set('local')} /></Campo>
        <Campo label="Orientações ao candidato (opcional)" className="span-3"><textarea className="input" placeholder="Ex.: levar documento com foto e carteira de trabalho" value={f.observacao} onChange={set('observacao')} /></Campo>
      </div>
      <p className="small muted" style={{ margin: 0 }}>O candidato recebe um e-mail com o convite para a agenda do celular (.ics) e pode confirmar ou pedir outro horário pelo portal. Horário de Carpina.</p>
      <Alerta>{erro}</Alerta>
    </Modal>
  )
}

// ------------------------------------------------------------------ anotações e marcadores do perfil
function AnotacoesPerfil({ c, id, onMudou }) {
  const toast = useToast()
  const [texto, setTexto] = useState('')
  const [novoMarcador, setNovoMarcador] = useState('')
  const salvarMarcadores = async (lista) => { const r = await api.put(`/recrutamento/candidatos/${id}/marcadores`, { marcadores: lista }); onMudou({ marcadores: r.marcadores }) }
  return (
    <div className="cartao" style={{ background: '#f8fafb', marginBottom: 0 }}>
      <h3 style={{ marginTop: 0 }}>Marcadores</h3>
      <div className="tags">
        {c.marcadores.map((m) => <span key={m} className="tag teal">{m} <button className="link-btn" aria-label={`Remover ${m}`} onClick={() => salvarMarcadores(c.marcadores.filter((x) => x !== m))}>×</button></span>)}
        <form className="row" style={{ gap: 6 }} onSubmit={(e) => { e.preventDefault(); if (novoMarcador.trim()) { salvarMarcadores([...c.marcadores, novoMarcador.trim()]); setNovoMarcador('') } }}>
          <input className="input" style={{ padding: '4px 8px', width: 170 }} placeholder="Novo marcador…" maxLength={40} value={novoMarcador} onChange={(e) => setNovoMarcador(e.target.value)} />
          <button className="btn sec sm">Adicionar</button></form>
      </div>
      <h3>Anotações internas</h3>
      <form onSubmit={async (e) => { e.preventDefault(); if (!texto.trim()) return; const r = await api.post(`/recrutamento/candidatos/${id}/notas`, { texto }); onMudou({ notas: r }); setTexto(''); toast('Anotação salva.') }}>
        <textarea className="input" style={{ minHeight: 60 }} maxLength={2000} placeholder="Ex.: ótima entrevista, disponível a partir de janeiro…" value={texto} onChange={(e) => setTexto(e.target.value)} />
        <div className="row" style={{ marginTop: 6 }}><span className="small muted">Visível só para a equipe da sua loja/setor e para a administração. O candidato não vê.</span><span className="spacer" /><button className="btn sm" disabled={!texto.trim()}>Salvar anotação</button></div>
      </form>
      {c.notas.map((n) => <div key={n.id} style={{ borderTop: '1px solid var(--borda)', padding: '8px 0' }}>
        <div className="small muted">{n.autor_nome} · {dataBR(n.created_at)}{n.minha && <> · <button className="link-btn" onClick={async () => onMudou({ notas: await api.del(`/recrutamento/notas/${n.id}`) })}>apagar</button></>}</div>
        <div className="texto-longo">{n.texto}</div></div>)}
    </div>
  )
}

// ------------------------------------------------------------------ preferência do resumo diário (equipe)
export function ResumoPreferencia() {
  const { usuario, setUsuario } = useAuth()
  const toast = useToast()
  return (
    <div className="cartao">
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-amarelo)' }} /><h2>Resumo diário por e-mail</h2></div>
      <label className="check"><input type="checkbox" checked={!!usuario.receber_resumo}
        onChange={async (e) => { const r = await api.put('/auth/preferencias', { receber_resumo: e.target.checked }); setUsuario({ ...usuario, ...r }); toast('Preferência salva.') }} />
        <span>Receber todo dia, às 8h, um resumo com as <b>novas candidaturas</b>, <b>respostas a entrevistas</b> e <b>currículos indicados</b> para mim (só quando houver novidade).</span></label>
    </div>
  )
}


// ------------------------------------------------------------------ currículos do banco que combinam com a vaga
function SugestoesBanco({ vaga, onMudou }) {
  const toast = useToast()
  const { dados, carregando, recarregar } = useDados(() => api.get(`/recrutamento/vagas/${vaga.id}/sugestoes`), [vaga.id])
  const [aberto, setAberto] = useState(null)
  const [ocupado, setOcupado] = useState(null)
  const ref = useRef(null)
  useEffect(() => { if (dados && location.hash === '#sugestoes') ref.current?.scrollIntoView({ behavior: 'smooth' }) }, [dados])
  if (vaga.status === 'encerrada') return null
  const agir = async (c, acao) => {
    setOcupado(c.id + acao)
    try { const r = await api.post(`/recrutamento/vagas/${vaga.id}/sugestoes/${c.id}/${acao}`); toast(r.mensagem); recarregar(); if (acao === 'adicionar') onMudou() }
    catch (e) { toast(e.message, 'erro') } finally { setOcupado(null) }
  }
  return (
    <div className="cartao" id="sugestoes" ref={ref} style={{ marginTop: 22 }}>
      <div className="cartao-titulo"><span className="marca" style={{ background: 'var(--g-verde)' }} />
        <h2>Currículos do banco que combinam{dados?.itens?.length ? <span className="tag teal" style={{ marginLeft: 8 }}>{dados.itens.length}</span> : null}</h2></div>
      {carregando && !dados ? <Carregando /> : !dados.tem_area ? <Vazio>Defina a <b>área</b> da vaga (em Editar vaga) para o sistema sugerir currículos do banco.</Vazio>
        : dados.itens.length === 0 ? <Vazio>Nenhum currículo do banco com interesse ou experiência em {dados.area} além de quem já se candidatou.</Vazio> : <>
        <p className="small muted" style={{ marginTop: 0 }}>Pessoas do banco de talentos com interesse ou experiência em <b>{dados.area}</b> (declarada ou identificada no currículo), ordenadas pela triagem. <b>Convidar</b> envia um e-mail com o link da vaga; <b>Adicionar</b> coloca a pessoa direto na lista de candidatos.</p>
        <div className="tabela-wrap"><table className="tabela">
          <thead><tr><th>Nota</th><th>Pessoa</th><th className="col-sec">Escolaridade</th><th>CV</th><th /></tr></thead>
          <tbody>{dados.itens.map((c) => <tr key={c.id} className="clicavel" onClick={() => setAberto(c.id)}>
            <td><Score valor={c.score} motivos={c.motivos} /></td>
            <td><b>{c.nome}</b>{c.importado && <span className="tag amarelo" style={{ marginLeft: 6 }}>PDF</span>}
              <div className="small muted">{[c.cidade, c.bairro].filter(Boolean).join(' · ')}{c.convidado_em ? ` · convidado(a) em ${dataBR(c.convidado_em)}` : ''}</div></td>
            <td className="col-sec">{c.escolaridade_label}</td>
            <td>{c.tem_cv ? <a href={`/api/recrutamento/candidatos/${c.id}/cv`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>PDF</a> : '—'}</td>
            <td onClick={(e) => e.stopPropagation()}><div className="row" style={{ justifyContent: 'flex-end', flexWrap: 'nowrap' }}>
              {c.pode_convidar && !c.convidado_em && <button className="btn sec sm" disabled={!!ocupado} onClick={() => agir(c, 'convidar')}>Convidar</button>}
              <button className="btn sm" disabled={!!ocupado} onClick={() => agir(c, 'adicionar')}>Adicionar</button></div></td>
          </tr>)}</tbody></table></div></>}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => setAberto(null)} onAlterado={recarregar} />}
    </div>
  )
}
