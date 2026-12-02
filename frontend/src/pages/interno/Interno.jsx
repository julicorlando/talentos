import { ICONES, Icone, Painel } from '../../components/Layout'
import { useAuth } from '../../lib/auth'
import { casar, useRota } from '../../lib/router'
import { TrocarSenha } from '../candidato/Candidato'
import { BancoTalentos, Indicados, ResumoPreferencia, ImportarPDFs, VagaCandidatos, VagasGestao } from '../recrutamento/Recrutamento'

// Setores internos do shopping (Comercial, Marketing, Administrativo, Estacionamento…)
export default function AreaInterno() {
  const { usuario } = useAuth()
  const { path, query } = useRota()
  const itens = [
    { to: '/interno/banco', label: 'Banco de talentos', icone: <Icone d={ICONES.banco} /> },
    { to: '/interno/indicados', label: <>Indicados para mim{usuario.indicados_novos > 0 && <span className="contador">{usuario.indicados_novos}</span>}</>, icone: <Icone d={ICONES.estrela} /> },
    { to: '/interno/importar', label: 'Importar PDFs', icone: <Icone d={ICONES.upload} /> },
    { to: '/interno/vagas', label: 'Vagas do setor', icone: <Icone d={ICONES.vagas} /> },
    { to: '/interno/conta', label: 'Minha conta', icone: <Icone d={ICONES.conta} /> },
  ]
  let pagina = <BancoTalentos query={query} key={query.toString()} />
  const m = casar('/interno/vagas/:id', path)
  if (m) pagina = <VagaCandidatos id={m.id} base="/interno" />
  else if (path === '/interno/vagas') pagina = <VagasGestao base="/interno" />
  else if (path === '/interno/importar') pagina = <ImportarPDFs />
  else if (path === '/interno/indicados') pagina = <Indicados query={query} key={query.toString()} />
  else if (path === '/interno/conta') pagina = <><div className="cabecalho"><h1>Minha conta</h1></div><ResumoPreferencia /><TrocarSenha /></>
  return <Painel itens={itens} perfilTipo={`Setor · ${usuario.loja_nome || ''}`} perfilNome={usuario.nome}>{pagina}</Painel>
}
