import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { Alerta, Campo, Carregando, Modal, useDados } from './ui'

// ====================================================================== utilidades
const novoId = () => 'p' + Math.random().toString(36).slice(2, 8)

const SUGESTOES_SIM_NAO = [
  'Pode trabalhar aos domingos e feriados?',
  'Tem disponibilidade para escala 6x1?',
  'Tem experiência na função?',
  'Pode começar imediatamente?',
  'Mora em Carpina ou em cidade vizinha?',
  'Tem disponibilidade para trabalhar à noite (até o fechamento do shopping)?',
]
const SUGESTOES_SITUACIONAIS = [
  'Um cliente diz que recebeu o troco errado. O que você faz?',
  'Um cliente chega irritado reclamando de um produto com defeito. Como você conduz o atendimento?',
  'O produto que o cliente procura acabou. O que você faz?',
  'A loja está cheia e um colega faltou. Como você organiza o seu trabalho?',
  'Você percebe um erro que um colega cometeu. O que faz?',
]

// Escala de 1 a 5 entre dois polos (fit cultural), boa de tocar no celular
export function EscalaFit({ eixos, valor, onChange, legenda }) {
  return (
    <div className="fit-escalas">
      {eixos.map((e) => (
        <fieldset key={e.id} className="fit-eixo">
          <legend><b>{e.nome}</b></legend>
          <div className="fit-polos"><span>{e.min}</span><span>{e.max}</span></div>
          <div className="fit-pontos" role="radiogroup" aria-label={`${e.nome}: de ${e.min} a ${e.max}`}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" role="radio" aria-checked={valor?.[e.id] === n} aria-label={`${n} de 5`}
                className={'fit-ponto ' + (valor?.[e.id] === n ? 'on' : '')} onClick={() => onChange({ ...(valor || {}), [e.id]: n })}>{n}</button>
            ))}
          </div>
        </fieldset>
      ))}
      {legenda && <p className="small muted" style={{ margin: 0 }}>{legenda}</p>}
    </div>
  )
}

const fitCompleto = (eixos, v) => eixos.every((e) => v?.[e.id] >= 1 && v?.[e.id] <= 5)

// ====================================================================== cadastro da vaga (recrutador)
export function EtapasVaga({ f, setF }) {
  const { dados: modelos } = useDados(() => api.get('/recrutamento/etapas/modelos'))
  const perguntas = f.perguntas || []
  const simNao = perguntas.filter((p) => p.tipo === 'sim_nao')
  const abertas = perguntas.filter((p) => p.tipo === 'aberta')
  const setPerguntas = (lista) => setF({ ...f, perguntas: lista })
  const add = (tipo, texto = '') => setPerguntas([...perguntas, { id: novoId(), tipo, texto, obrigatoria: false }])
  const muda = (id, campo, valor) => setPerguntas(perguntas.map((p) => (p.id === id ? { ...p, [campo]: valor } : p)))
  const tira = (id) => setPerguntas(perguntas.filter((p) => p.id !== id))
  const teste = f.teste
  const setTeste = (t) => setF({ ...f, teste: t })
  const [nova, setNova] = useState(null)
  if (!modelos) return <Carregando />
  const qtd = [simNao.length && `${simNao.length} pergunta(s)`, f.fit_perfil && 'fit cultural', abertas.length && `${abertas.length} situacional(is)`,
    teste && `teste de ${teste.questoes.length} questões`].filter(Boolean)

  return (
    <div className="span-2 etapas-vaga">
      <h3 style={{ margin: '8px 0 2px' }}>Etapas da candidatura <span className="muted small" style={{ fontWeight: 400 }}>(opcionais)</span></h3>
      <p className="small muted" style={{ marginTop: 0 }}>O candidato responde na hora de se candidatar, em poucos minutos pelo celular. Nada reprova automaticamente: os resultados ordenam e sinalizam os candidatos para você. {qtd.length > 0 && <b>Nesta vaga: {qtd.join(' · ')}.</b>}</p>

      <details className="etapa" open={simNao.length > 0}>
        <summary><b>1. Perguntas eliminatórias</b> <span className="muted small">— sim ou não</span>{simNao.length > 0 && <span className="tag teal">{simNao.length}</span>}</summary>
        {simNao.map((p) => <div key={p.id} className="etapa-linha">
          <input className="input" value={p.texto} maxLength={300} placeholder="Ex.: Pode trabalhar aos domingos?" onChange={(e) => muda(p.id, 'texto', e.target.value)} aria-label="Pergunta" />
          <label className="check" title="O candidato precisa responder Sim; quem responde Não fica sinalizado e vai para o fim da lista">
            <input type="checkbox" checked={!!p.obrigatoria} onChange={(e) => muda(p.id, 'obrigatoria', e.target.checked)} />Obrigatória</label>
          <button type="button" className="btn ghost sm" onClick={() => tira(p.id)} aria-label="Remover pergunta">Remover</button></div>)}
        <div className="chips" style={{ marginTop: 8 }}>
          {SUGESTOES_SIM_NAO.filter((s) => !perguntas.some((p) => p.texto === s)).map((s) => <button key={s} type="button" className="chip" onClick={() => add('sim_nao', s)}>+ {s}</button>)}
          <button type="button" className="chip" onClick={() => add('sim_nao')}>+ Escrever outra</button></div>
        <p className="small muted">Marque como <b>obrigatória</b> quando “Não” impede o trabalho. As outras contam pontos. Não são aceitas perguntas sobre estado civil, filhos, gravidez, religião, idade, saúde, aparência, política ou crédito.</p>
      </details>

      <details className="etapa" open={!!f.fit_perfil}>
        <summary><b>2. Fit cultural</b> <span className="muted small">— como é o dia a dia da vaga</span>{f.fit_perfil && <span className="tag teal">ligado</span>}</summary>
        <label className="check" style={{ margin: '8px 0' }}><input type="checkbox" checked={!!f.fit_perfil}
          onChange={(e) => setF({ ...f, fit_perfil: e.target.checked ? Object.fromEntries(modelos.eixos_fit.map((x) => [x.id, 3])) : null })} />
          Comparar o ambiente desta vaga com o jeito de trabalhar de cada candidato</label>
        {f.fit_perfil && <EscalaFit eixos={modelos.eixos_fit} valor={f.fit_perfil} onChange={(v) => setF({ ...f, fit_perfil: v })}
          legenda="Marque como a vaga é de verdade. O candidato responde as mesmas escalas (sem ver as suas) e o sistema mostra a % de compatibilidade." />}
      </details>

      <details className="etapa" open={abertas.length > 0}>
        <summary><b>3. Perguntas situacionais</b> <span className="muted small">— resposta escrita, até 3</span>{abertas.length > 0 && <span className="tag teal">{abertas.length}</span>}</summary>
        {abertas.map((p) => <div key={p.id} className="etapa-linha">
          <input className="input" value={p.texto} maxLength={300} onChange={(e) => muda(p.id, 'texto', e.target.value)} aria-label="Pergunta situacional" />
          <button type="button" className="btn ghost sm" onClick={() => tira(p.id)}>Remover</button></div>)}
        {abertas.length < 3 && <div className="chips" style={{ marginTop: 8 }}>
          {SUGESTOES_SITUACIONAIS.filter((s) => !perguntas.some((p) => p.texto === s)).map((s) => <button key={s} type="button" className="chip" onClick={() => add('aberta', s)}>+ {s}</button>)}
          <button type="button" className="chip" onClick={() => add('aberta')}>+ Escrever outra</button></div>}
        <p className="small muted">Você lê as respostas no perfil de cada candidato. Com a IA ligada, o sistema também faz um resumo e destaca as melhores respostas.</p>
      </details>

      <details className="etapa" open={!!teste}>
        <summary><b>4. Teste rápido de conhecimento</b> <span className="muted small">— múltipla escolha com nota</span>{teste && <span className="tag teal">{teste.questoes.length} questões</span>}</summary>
        <div className="grid-2" style={{ marginTop: 8 }}>
          <Campo label="Modelo pronto"><select className="input" value="" onChange={(e) => {
            const m = modelos.testes.find((x) => x.id === e.target.value)
            if (m) setTeste({ titulo: m.titulo, tempo_min: m.tempo_min, questoes: m.questoes.map((q, i) => ({ ...q, id: `q${i + 1}` })) })
          }}><option value="">{teste ? 'Trocar por outro modelo…' : 'Escolher um modelo…'}</option>
            {modelos.testes.map((m) => <option key={m.id} value={m.id}>{m.titulo} ({m.questoes.length} questões)</option>)}</select></Campo>
          {teste && <Campo label="Tempo para responder"><select className="input" value={teste.tempo_min} onChange={(e) => setTeste({ ...teste, tempo_min: Number(e.target.value) })}>
            <option value={0}>Sem limite</option>{[5, 8, 10, 15, 20].map((m) => <option key={m} value={m}>{m} minutos</option>)}</select></Campo>}
        </div>
        {!teste && <button type="button" className="btn sec sm" onClick={() => setTeste({ titulo: 'Teste da vaga', tempo_min: 10, questoes: [] }) || setNova({ texto: '', opcoes: ['', '', '', ''], correta: 0 })}>Criar um teste do zero</button>}
        {teste && <>
          <ol className="teste-lista">{teste.questoes.map((q, i) => <li key={i}>
            <div className="row" style={{ alignItems: 'flex-start' }}><span style={{ flex: 1 }}>{q.texto}<div className="small muted">✔ {q.opcoes[q.correta]}</div></span>
              <button type="button" className="btn ghost sm" onClick={() => setTeste({ ...teste, questoes: teste.questoes.filter((_, j) => j !== i) })}>Remover</button></div></li>)}</ol>
          {nova ? <div className="cartao" style={{ background: '#f8fafb' }}>
            <Campo label="Pergunta"><input className="input" value={nova.texto} onChange={(e) => setNova({ ...nova, texto: e.target.value })} /></Campo>
            {nova.opcoes.map((o, i) => <label key={i} className="check" style={{ marginTop: 6 }}>
              <input type="radio" name="correta" checked={nova.correta === i} onChange={() => setNova({ ...nova, correta: i })} aria-label={`Alternativa ${i + 1} é a correta`} />
              <input className="input" placeholder={`Alternativa ${i + 1}${i > 1 ? ' (opcional)' : ''}`} value={o} onChange={(e) => setNova({ ...nova, opcoes: nova.opcoes.map((x, j) => (j === i ? e.target.value : x)) })} /></label>)}
            <p className="small muted">Marque a bolinha da alternativa correta.</p>
            <div className="row"><button type="button" className="btn sm" disabled={!nova.texto.trim() || nova.opcoes.filter((o) => o.trim()).length < 2 || !nova.opcoes[nova.correta]?.trim()}
              onClick={() => {
                const opcoes = nova.opcoes.map((o) => o.trim())
                const correta = opcoes.slice(0, nova.correta).filter(Boolean).length
                setTeste({ ...teste, questoes: [...teste.questoes, { texto: nova.texto.trim(), opcoes: opcoes.filter(Boolean), correta }] }); setNova(null)
              }}>Adicionar questão</button><button type="button" className="btn ghost sm" onClick={() => setNova(null)}>Cancelar</button></div>
          </div> : <div className="row"><button type="button" className="btn sec sm" onClick={() => setNova({ texto: '', opcoes: ['', '', '', ''], correta: 0 })}>+ Adicionar questão própria</button>
            <button type="button" className="btn ghost sm" onClick={() => setTeste(null)}>Remover teste</button></div>}
        </>}
        <p className="small muted">A nota (0 a 100) aparece na lista de candidatos. O candidato não vê o gabarito. Mantenha curto: de 5 a 10 questões.</p>
      </details>
    </div>
  )
}

// ====================================================================== candidatura em passos (candidato)
function Relogio({ segundos, onFim }) {
  const [s, setS] = useState(segundos)
  const fim = useRef(onFim)
  fim.current = onFim
  useEffect(() => {
    if (s == null) return undefined
    if (s <= 0) { fim.current(); return undefined }
    const t = setTimeout(() => setS(s - 1), 1000)
    return () => clearTimeout(t)
  }, [s])
  if (s == null) return null
  return <span className={'tag ' + (s < 60 ? 'laranja' : 'navy')} role="timer" aria-live="off">⏱ {Math.floor(s / 60)}:{String(s % 60).padStart(2, '0')}</span>
}

export function FluxoCandidatura({ vaga, fitAtual, onFechar, onEnviar }) {
  const et = vaga.etapas
  const simNao = (vaga.perguntas || []).filter((p) => p.tipo === 'sim_nao')
  const abertas = (vaga.perguntas || []).filter((p) => p.tipo === 'aberta')
  const passos = [simNao.length && 'perguntas', abertas.length && 'situacionais', et.fit && 'fit', et.teste && 'teste', 'revisar'].filter(Boolean)
  const [i, setI] = useState(0)
  const [respostas, setRespostas] = useState({})
  const [fit, setFit] = useState(fitAtual || null)
  const { dados: eixos } = useDados(() => (et.fit ? api.get('/candidato/fit/eixos') : Promise.resolve([])))
  const [teste, setTeste] = useState(null)
  const [tResp, setTResp] = useState({})
  const [esgotado, setEsgotado] = useState(false)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const passo = passos[i]
  const r = (id, v) => setRespostas({ ...respostas, [id]: v })

  const podeAvancar = {
    perguntas: simNao.every((p) => respostas[p.id]),
    situacionais: abertas.every((p) => (respostas[p.id] || '').trim().length >= 5),
    fit: eixos && fitCompleto(eixos, fit),
    teste: !!teste,
    revisar: true,
  }[passo]

  const iniciarTeste = async () => {
    setErro(''); setOcupado(true)
    try { setTeste(await api.post(`/candidato/vagas/${vaga.id}/teste`)) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const enviar = async () => {
    setErro(''); setOcupado(true)
    try { await onEnviar({ respostas, fit: et.fit ? fit : undefined, teste_respostas: et.teste ? tResp : undefined }) }
    catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const titulos = { perguntas: 'Perguntas rápidas', situacionais: 'Como você agiria?', fit: 'Como você prefere trabalhar', teste: et.teste?.titulo || 'Teste rápido', revisar: 'Tudo certo!' }

  return (
    <Modal titulo={`Candidatura — ${vaga.titulo}`} onFechar={onFechar} largura={680} rodape={<>
      {i > 0 && passo !== 'teste' && <button className="btn sec" onClick={() => setI(i - 1)}>Voltar</button>}
      <span className="spacer" />
      {passo === 'revisar' ? <button className="btn" disabled={ocupado} onClick={enviar}>{ocupado ? 'Enviando…' : 'Enviar candidatura'}</button>
        : <button className="btn" disabled={!podeAvancar} onClick={() => setI(i + 1)}>{passo === 'teste' ? 'Concluir teste' : 'Continuar'}</button>}
    </>}>
      <div className="row" style={{ marginBottom: 10 }}>
        <span className="small muted">Passo {i + 1} de {passos.length}</span>
        <div className="passos-barra" aria-hidden="true">{passos.map((p, j) => <i key={p} className={j <= i ? 'on' : ''} />)}</div>
      </div>
      <h3 style={{ marginTop: 0 }}>{titulos[passo]}</h3>

      {passo === 'perguntas' && simNao.map((p) => <fieldset key={p.id} className="pergunta">
        <legend>{p.texto}{p.obrigatoria && <span className="small muted"> (importante para esta vaga)</span>}</legend>
        <div className="row">{[['sim', 'Sim'], ['nao', 'Não']].map(([v, l]) => <button key={v} type="button" aria-pressed={respostas[p.id] === v}
          className={'btn ' + (respostas[p.id] === v ? '' : 'sec')} onClick={() => r(p.id, v)}>{l}</button>)}</div></fieldset>)}

      {passo === 'situacionais' && <>
        <p className="small muted" style={{ marginTop: 0 }}>Não existe resposta certa decorada: escreva com suas palavras o que você faria.</p>
        {abertas.map((p) => <Campo key={p.id} label={p.texto}><textarea className="input" maxLength={1500} value={respostas[p.id] || ''} onChange={(e) => r(p.id, e.target.value)} /></Campo>)}
      </>}

      {passo === 'fit' && (!eixos ? <Carregando /> : <>
        <p className="small muted" style={{ marginTop: 0 }}>Escolha de 1 a 5 o que combina mais com você. Fica salvo no seu perfil para as próximas vagas.</p>
        <EscalaFit eixos={eixos} valor={fit} onChange={setFit} />
      </>)}

      {passo === 'teste' && (!teste ? <div>
        <p>São <b>{et.teste.questoes} questões</b> de múltipla escolha{et.teste.tempo_min ? <> e você terá <b>{et.teste.tempo_min} minutos</b>. O tempo começa quando você clicar em começar e não para se você sair da página</> : null}.</p>
        <button className="btn" disabled={ocupado} onClick={iniciarTeste}>Começar o teste</button>
      </div> : <>
        <div className="row" style={{ marginBottom: 8 }}><span className="small muted">{Object.keys(tResp).length} de {teste.questoes.length} respondidas</span><span className="spacer" />
          <Relogio segundos={teste.segundos_restantes} onFim={() => setEsgotado(true)} /></div>
        {esgotado && <Alerta tipo="aviso">O tempo acabou. Clique em “Concluir teste” para seguir; vale o que você já marcou.</Alerta>}
        {teste.questoes.map((q, n) => <fieldset key={q.id} className="pergunta" disabled={esgotado}>
          <legend>{n + 1}. {q.texto}</legend>
          {q.opcoes.map((o, k) => <label key={k} className={'opcao ' + (tResp[q.id] === k ? 'on' : '')}>
            <input type="radio" name={q.id} checked={tResp[q.id] === k} onChange={() => setTResp({ ...tResp, [q.id]: k })} />{o}</label>)}
        </fieldset>)}
      </>)}

      {passo === 'revisar' && <p>Agora é só enviar. Você acompanha cada etapa do processo em <b>Minhas candidaturas</b>, e as lojas podem ver seu perfil no banco de talentos.</p>}
      <Alerta>{erro}</Alerta>
    </Modal>
  )
}

// ====================================================================== resultado (recrutador)
export function SelosEtapas({ e }) {
  if (!e) return null
  return <div className="tags" style={{ marginTop: 4 }}>
    {e.atende_obrigatorias === false && <span className="tag laranja" title={'Respondeu “Não” para: ' + e.nao_atende.join(' · ')}>⚠ não atende obrigatória</span>}
    {e.atende_obrigatorias === true && <span className="tag verde">✔ obrigatórias</span>}
    {e.fit_pct != null && <span className="tag teal" title="Compatibilidade com o ambiente da vaga">fit {e.fit_pct}%</span>}
    {e.teste_nota != null && <span className={'tag ' + (e.teste_nota >= 70 ? 'verde' : e.teste_nota >= 50 ? 'amarelo' : 'laranja')}>teste {e.teste_nota}</span>}
    {e.ia_destaque && <span className="tag navy" title="A IA destacou as respostas situacionais">★ respostas</span>}
  </div>
}

export function ResultadoEtapas({ e }) {
  if (!e || (!e.perguntas?.length && !e.fit_detalhes?.length && !e.teste_detalhe)) return null
  const simNao = (e.perguntas || []).filter((p) => p.tipo === 'sim_nao')
  const abertas = (e.perguntas || []).filter((p) => p.tipo === 'aberta')
  return (
    <details className="resultado-etapas">
      <summary className="small"><b>Respostas da candidatura</b> · nota geral {e.nota_geral}</summary>
      {simNao.length > 0 && <table className="tabela" style={{ marginTop: 6 }}><tbody>{simNao.map((p) => <tr key={p.id}>
        <td className="small">{p.texto}{p.obrigatoria && <span className="muted"> (obrigatória)</span>}</td>
        <td>{p.resposta === 'sim' ? <span className="tag verde">Sim</span> : p.resposta === 'nao' ? <span className={'tag ' + (p.obrigatoria ? 'laranja' : '')}>Não</span> : '—'}</td></tr>)}</tbody></table>}
      {abertas.length > 0 && <div style={{ marginTop: 10 }}>
        {e.ia_resumo && <Alerta tipo="info"><b>Resumo da IA:</b> {e.ia_resumo}</Alerta>}
        {abertas.map((p) => <div key={p.id} style={{ marginTop: 8 }}><div className="small"><b>{p.texto}</b>{p.ia && <span className="tag teal" style={{ marginLeft: 6 }}>IA: {p.ia.nota}/5</span>}</div>
          <div className="texto-longo" style={{ background: '#f8fafb', padding: '6px 10px', borderRadius: 4 }}>{p.resposta || '—'}</div>
          {p.ia?.comentario && <div className="small muted">{p.ia.comentario}</div>}</div>)}
      </div>}
      {e.fit_detalhes?.length > 0 && <div style={{ marginTop: 10 }}><div className="small"><b>Fit cultural: {e.fit_pct}%</b></div>
        <table className="tabela"><tbody>{e.fit_detalhes.map((d) => <tr key={d.eixo}><td className="small">{d.eixo}</td>
          <td className="small">vaga {d.vaga} · candidato {d.candidato}</td><td>{d.ok ? <span className="tag verde">combina</span> : <span className="tag amarelo">diferente</span>}</td></tr>)}</tbody></table>
        <p className="small muted" style={{ margin: 0 }}>Escala de 1 ({e.fit_detalhes[0].min.toLowerCase()}…) a 5. Use como ponto de conversa na entrevista, não como critério único.</p></div>}
      {e.teste_detalhe && <div style={{ marginTop: 10 }}><div className="small"><b>Teste: {e.teste_nota}/100</b> — {e.teste_detalhe.acertos} de {e.teste_detalhe.total} acertos · {String(e.teste_detalhe.minutos).replace('.', ',')} min
        {e.teste_detalhe.fora_do_tempo && <span className="tag laranja" style={{ marginLeft: 6 }}>passou do tempo</span>}</div>
        <ol className="small" style={{ paddingLeft: 18, margin: '4px 0' }}>{e.teste_detalhe.questoes.map((q) => <li key={q.id}>{q.ok ? '✔' : '✘'} {q.texto}
          {!q.ok && <div className="muted">Marcou: {q.resposta || 'sem resposta'} · Correta: {q.correta}</div>}</li>)}</ol></div>}
    </details>
  )
}
