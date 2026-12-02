import { useState } from 'react'
import { Alerta, Campo, Carregando, Confirmar, Gaveta, Modal, Score, Status, Vazio, useAtraso, useDados, useToast } from '../../components/ui'
import { api, dataBR, qs } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Link, navegar } from '../../lib/router'

// ------------------------------------------------------------------ formulário de vaga
const VAZIA = { titulo: '', loja_id: '', area_id: '', descricao: '', requisitos: '', beneficios: '', tipo_contrato: 'clt', turno: '',
  salario: '', escolaridade_min: '', palavras_chave: '', quantidade: 1, status: 'aberta', confidencial: false, encerra_em: '' }

export function VagaForm({ vaga, onFechar, onSalvo }) {
  const { opcoes, usuario } = useAuth()
  const admin = usuario.role === 'admin'
  const { dados: lojas } = useDados(() => (admin ? api.get('/admin/lojas') : Promise.resolve([])))
  const [f, setF] = useState(vaga ? { ...VAZIA, ...vaga, loja_id: vaga.loja_id || '', area_id: vaga.area_id || '' } : VAZIA)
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
        {admin && <Campo label="Loja"><select className="input" value={f.loja_id} onChange={set('loja_id')}>
          <option value="">Shopping Carpina (administração)</option>{lojas?.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}</select></Campo>}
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
        <Campo label="Inscrições até (opcional)"><input className="input" type="date" value={(f.encerra_em || '').slice(0, 10)} onChange={set('encerra_em')} /></Campo>
        <Campo label="Situação"><select className="input" value={f.status} onChange={set('status')}>
          <option value="aberta">Aberta</option><option value="pausada">Pausada</option><option value="encerrada">Encerrada</option></select></Campo>
        <Campo label="Descrição" className="span-2"><textarea className="input" value={f.descricao} onChange={set('descricao')} /></Campo>
        <Campo label="Requisitos" className="span-2"><textarea className="input" value={f.requisitos} onChange={set('requisitos')} /></Campo>
        <Campo label="Benefícios" className="span-2"><textarea className="input" style={{ minHeight: 70 }} value={f.beneficios} onChange={set('beneficios')} /></Campo>
        <Campo label="Palavras-chave da triagem" className="span-2" ajuda="Separadas por vírgula. Não aparecem para o candidato; são buscadas nas habilidades, resumo e experiências. Ex.: vendas, atendimento, caixa">
          <input className="input" value={f.palavras_chave} onChange={set('palavras_chave')} /></Campo>
        <label className="check span-2"><input type="checkbox" checked={!!f.confidencial} onChange={set('confidencial')} />Vaga confidencial (oculta o nome da loja no site)</label>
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
  return (
    <>
      <div className="cabecalho">
        <h1>{usuario.role === 'admin' ? 'Vagas' : 'Vagas da loja'}</h1><span className="spacer" />
        <select className="input" style={{ width: 'auto' }} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrar situação">
          <option value="">Todas</option><option value="aberta">Abertas</option><option value="pausada">Pausadas</option><option value="encerrada">Encerradas</option>
        </select>
        {podeEditar && <button className="btn" onClick={() => setEditando('nova')}>+ Nova vaga</button>}
      </div>
      {carregando && !dados ? <Carregando /> : dados.length === 0 ? <Vazio>Nenhuma vaga cadastrada{usuario.role === 'lojista' && !podeEditar ? '. Solicite à administração a publicação das vagas da sua loja.' : '.'}</Vazio> : (
        <div className="cartao tabela-wrap">
          <table className="tabela">
            <thead><tr><th>Vaga</th>{usuario.role === 'admin' && <th>Loja</th>}<th>Área</th><th>Candidatos</th><th>Situação</th><th>Publicada</th><th /></tr></thead>
            <tbody>{dados.map((v) => (
              <tr key={v.id} className="clicavel" onClick={() => navegar(`${base}/vagas/${v.id}`)}>
                <td><b>{v.titulo}</b>{v.confidencial && <span className="tag navy" style={{ marginLeft: 8 }}>confidencial</span>}</td>
                {usuario.role === 'admin' && <td>{v.loja_nome || 'Administração'}</td>}
                <td>{v.area_nome || '—'}</td>
                <td><b>{v.total_candidaturas}</b></td>
                <td><Status valor={v.status} label={{ aberta: 'Aberta', pausada: 'Pausada', encerrada: 'Encerrada' }[v.status]} /></td>
                <td>{dataBR(v.created_at)}</td>
                <td onClick={(e) => e.stopPropagation()}>{podeEditar && <button className="btn ghost sm" onClick={() => setEditando(v)}>Editar</button>}</td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {editando && <VagaForm vaga={editando === 'nova' ? null : editando} onFechar={() => setEditando(null)}
        onSalvo={() => { setEditando(null); toast('Vaga salva.'); recarregar() }} />}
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
  if (carregando && !dados) return <Carregando />
  if (erro) return <Alerta>{erro}</Alerta>
  const { vaga, candidatos } = dados
  const lista = filtro ? candidatos.filter((c) => c.status === filtro) : candidatos
  const podeEditar = usuario.role === 'admin' || usuario.pode_publicar

  const mudarStatus = async (c, status) => {
    const notificar = ['entrevista', 'aprovada', 'reprovada'].includes(status)
    const r = await api.put(`/recrutamento/candidaturas/${c.candidatura_id}`, { status, notificar })
    setDados((d) => ({ ...d, candidatos: d.candidatos.map((x) => (x.candidatura_id === c.candidatura_id ? { ...x, status: r.status, status_label: r.status_label } : x)) }))
    toast(notificar ? 'Situação atualizada e candidato avisado por e-mail.' : 'Situação atualizada.')
  }

  return (
    <>
      <p><Link to={`${base}/vagas`}>← Vagas</Link></p>
      <div className="cabecalho">
        <div><h1>{vaga.titulo}</h1><div className="muted">{vaga.loja_nome || 'Administração'} · {vaga.area_nome || 'Sem área'} · <Status valor={vaga.status} label={vaga.status} /></div></div>
        <span className="spacer" />
        <Link to={`${base}/banco?vaga_id=${vaga.id}`} className="btn sec">Buscar no banco de talentos</Link>
        {podeEditar && <button className="btn" onClick={() => setEditando(true)}>Editar vaga</button>}
      </div>
      <div className="row" style={{ marginBottom: 14 }}>
        <div className="chips">
          <button className={'chip ' + (!filtro ? 'on' : '')} onClick={() => setFiltro('')}>Todos ({candidatos.length})</button>
          {opcoes?.status_candidatura.map((s) => {
            const n = candidatos.filter((c) => c.status === s.valor).length
            return n ? <button key={s.valor} className={'chip ' + (filtro === s.valor ? 'on' : '')} onClick={() => setFiltro(s.valor)}>{s.label} ({n})</button> : null
          })}
        </div>
      </div>
      <Alerta tipo="info">Os candidatos estão ordenados pela <b>aderência</b> calculada na triagem automática (área, palavras-chave, escolaridade, turno, localização e disponibilidade). Passe o mouse sobre a nota para ver os critérios atendidos.</Alerta>
      {lista.length === 0 ? <div style={{ marginTop: 16 }}><Vazio>Nenhuma candidatura {filtro ? 'nesta situação' : 'ainda'}.</Vazio></div> : (
        <div className="cartao tabela-wrap" style={{ marginTop: 16 }}>
          <table className="tabela">
            <thead><tr><th>Aderência</th><th>Candidato</th><th>Cidade</th><th>Escolaridade</th><th>CV</th><th>Situação</th></tr></thead>
            <tbody>{lista.map((c) => (
              <tr key={c.candidatura_id} className="clicavel" onClick={() => setAberto(c.id)}>
                <td><Score valor={c.score} motivos={c.motivos} /></td>
                <td><b>{c.nome}</b><div className="small muted">{c.motivos.slice(0, 2).join(' · ')}</div></td>
                <td>{c.cidade}</td>
                <td>{c.escolaridade_label}</td>
                <td>{c.tem_cv ? <a href={`/api/recrutamento/candidatos/${c.id}/cv`} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>PDF</a> : '—'}</td>
                <td onClick={(e) => e.stopPropagation()}>
                  <select className="input" style={{ padding: '6px 8px', minWidth: 150 }} value={c.status} onChange={(e) => mudarStatus(c, e.target.value)} aria-label="Situação">
                    {opcoes?.status_candidatura.map((s) => <option key={s.valor} value={s.valor}>{s.label}</option>)}
                  </select>
                </td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {aberto && <CandidatoGaveta id={aberto} onFechar={() => { setAberto(null); recarregar() }} />}
      {editando && <VagaForm vaga={vaga} onFechar={() => setEditando(false)} onSalvo={() => { setEditando(false); recarregar() }} />}
    </>
  )
}

// ------------------------------------------------------------------ perfil do candidato
export function CandidatoGaveta({ id, onFechar, onAlterado }) {
  const { usuario } = useAuth()
  const toast = useToast()
  const { dados: c, carregando, erro } = useDados(() => api.get(`/recrutamento/candidatos/${id}`), [id])
  const [excluir, setExcluir] = useState(false)
  const wpp = c?.telefone ? 'https://wa.me/55' + c.telefone.replace(/\D/g, '').replace(/^55/, '') : null
  return (
    <Gaveta titulo={c?.nome || 'Candidato'} subtitulo={c ? `${c.cidade || ''}${c.bairro ? ' · ' + c.bairro : ''}` : ''} onFechar={onFechar}
      acoes={c && <>
        {c.tem_cv && <a className="btn amarelo sm" href={`/api/recrutamento/candidatos/${id}/cv`} target="_blank" rel="noreferrer">Abrir currículo (PDF)</a>}
        {c.email && <a className="btn sm" href={`mailto:${c.email}`}>E-mail</a>}
        {wpp && c.whatsapp && <a className="btn sm" href={wpp} target="_blank" rel="noreferrer">WhatsApp</a>}
      </>}>
      {carregando ? <Carregando /> : erro ? <Alerta>{erro}</Alerta> : (
        <>
          <div className="tags">
            {c.areas.map((a) => <span key={a} className="tag teal">{a}</span>)}
            {c.disponibilidade_imediata && <span className="tag amarelo">Disponibilidade imediata</span>}
            {c.primeiro_emprego && <span className="tag verde">Primeiro emprego</span>}
            {c.pcd && <span className="tag navy">PcD</span>}
            {!c.no_banco && <span className="tag laranja">Fora do banco de talentos</span>}
          </div>
          <dl className="dl">
            <dt>E-mail</dt><dd>{c.email}</dd>
            <dt>Telefone</dt><dd>{c.telefone}{c.whatsapp ? ' (WhatsApp)' : ''}</dd>
            <dt>Escolaridade</dt><dd>{c.escolaridade_label}{c.curso ? ` — ${c.curso}` : ''}</dd>
            <dt>Turnos</dt><dd>{c.turnos_lista.join(', ') || '—'}</dd>
            {c.pretensao_salarial && <><dt>Pretensão</dt><dd>{c.pretensao_salarial}</dd></>}
            {c.linkedin && <><dt>LinkedIn / portfólio</dt><dd><a href={c.linkedin.startsWith('http') ? c.linkedin : 'https://' + c.linkedin} target="_blank" rel="noreferrer">{c.linkedin}</a></dd></>}
            <dt>Atualizado em</dt><dd>{dataBR(c.updated_at)}</dd>
          </dl>
          {c.resumo && <div><h3>Resumo</h3><p className="texto-longo">{c.resumo}</p></div>}
          {c.experiencias && <div><h3>Experiências</h3><p className="texto-longo">{c.experiencias}</p></div>}
          {c.habilidades && <div><h3>Habilidades</h3><div className="tags">{c.habilidades.split(',').filter((h) => h.trim()).map((h) => <span key={h} className="tag">{h.trim()}</span>)}</div></div>}
          {c.candidaturas?.length > 0 && <div><h3>Candidaturas{usuario.role === 'lojista' ? ' na sua loja' : ''}</h3>
            <table className="tabela"><tbody>{c.candidaturas.map((x) => <tr key={x.id}><td>{x.titulo}<div className="small muted">{x.loja_nome}</div></td><td>{dataBR(x.created_at)}</td><td><Status valor={x.status} label={x.status_label} /></td></tr>)}</tbody></table></div>}
          {usuario.role === 'admin' && (
            <div className="row" style={{ borderTop: '1px solid var(--borda)', paddingTop: 16 }}>
              <span className="small muted">Administração:</span>
              <button className="btn sec sm" onClick={async () => { await api.put(`/admin/candidatos/${id}`, { ativo: !c.ativo }); toast(c.ativo ? 'Candidato desativado.' : 'Candidato reativado.'); onAlterado?.(); onFechar() }}>{c.ativo ? 'Desativar acesso' : 'Reativar acesso'}</button>
              <button className="btn perigo sm" onClick={() => setExcluir(true)}>Excluir cadastro</button>
            </div>)}
          <p className="small muted">Seu acesso a este perfil foi registrado na auditoria (LGPD).</p>
        </>
      )}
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
    primeiro_emprego: false, pcd: false, com_cv: false, vaga_id: query.get('vaga_id') || '', somente_banco: admin ? '0' : '1' })
  const [pagina, setPagina] = useState(1)
  const [aberto, setAberto] = useState(null)
  const fAtrasado = useAtraso(f)
  const { dados: vagas } = useDados(() => api.get('/recrutamento/vagas?status=aberta'))
  const { dados, carregando, erro, recarregar } = useDados(() => api.get('/recrutamento/banco' + qs({ ...fAtrasado, pagina })), [fAtrasado, pagina])
  const set = (k) => (e) => { setPagina(1); setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }

  if (!admin && !usuario.ver_banco) return <><div className="cabecalho"><h1>Banco de talentos</h1></div><Alerta tipo="aviso">Seu usuário ainda não tem acesso ao banco de talentos. Solicite a liberação à administração do shopping.</Alerta></>
  const totalPag = dados ? Math.max(1, Math.ceil(dados.total / dados.por_pagina)) : 1
  return (
    <>
      <div className="cabecalho"><h1>{admin ? 'Candidatos e banco de talentos' : 'Banco de talentos'}</h1><span className="spacer" />
        <a className="btn sec" href={'/api/recrutamento/banco.csv' + qs(f)}>Exportar CSV</a></div>
      <div className="cartao" style={{ marginBottom: 18 }}>
        <div className="grid-3">
          <Campo label="Busca livre" className="span-2"><input className="input" placeholder="Habilidade, experiência, curso, nome…" value={f.q} onChange={set('q')} /></Campo>
          <Campo label="Comparar com a vaga (triagem)"><select className="input" value={f.vaga_id} onChange={set('vaga_id')}>
            <option value="">— nenhuma —</option>{vagas?.map((v) => <option key={v.id} value={v.id}>{v.titulo}{admin && v.loja_nome ? ` · ${v.loja_nome}` : ''}</option>)}</select></Campo>
          <Campo label="Área"><select className="input" value={f.area} onChange={set('area')}><option value="">Todas permitidas</option>{opcoes?.areas.map((a) => <option key={a.id} value={a.id}>{a.nome}</option>)}</select></Campo>
          <Campo label="Escolaridade mínima"><select className="input" value={f.escolaridade} onChange={set('escolaridade')}><option value="">Qualquer</option>{opcoes?.escolaridades.map((a) => <option key={a.valor} value={a.valor}>{a.label}</option>)}</select></Campo>
          <Campo label="Turno"><select className="input" value={f.turno} onChange={set('turno')}><option value="">Qualquer</option>{opcoes?.turnos.map((a) => <option key={a.valor} value={a.valor}>{a.label}</option>)}</select></Campo>
          <Campo label="Cidade"><input className="input" value={f.cidade} onChange={set('cidade')} /></Campo>
          <div className="span-2" style={{ display: 'flex', gap: 18, flexWrap: 'wrap', alignItems: 'flex-end', paddingBottom: 8 }}>
            <label className="check"><input type="checkbox" checked={f.disponibilidade_imediata} onChange={set('disponibilidade_imediata')} />Disponível já</label>
            <label className="check"><input type="checkbox" checked={f.primeiro_emprego} onChange={set('primeiro_emprego')} />Primeiro emprego</label>
            <label className="check"><input type="checkbox" checked={f.pcd} onChange={set('pcd')} />PcD</label>
            <label className="check"><input type="checkbox" checked={f.com_cv} onChange={set('com_cv')} />Com currículo PDF</label>
            {admin && <label className="check"><input type="checkbox" checked={f.somente_banco === '1'} onChange={(e) => setF({ ...f, somente_banco: e.target.checked ? '1' : '0' })} />Só quem está no banco</label>}
          </div>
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
                    <td><b>{c.nome}</b><div className="small muted">{c.cidade}{c.bairro ? ` · ${c.bairro}` : ''}</div></td>
                    <td className="small">{c.areas.join(', ')}</td>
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
    </>
  )
}
