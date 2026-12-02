import { ICONES, Icone, Painel } from '../../components/Layout'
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
    { to: '/painel/conta', label: 'Minha conta', icone: <Icone d={ICONES.conta} /> },
  ]
  let pagina = <VagasGestao base="/painel" />
  const m = casar('/painel/vagas/:id', path)
  if (m) pagina = <VagaCandidatos id={m.id} base="/painel" />
  else if (path === '/painel/banco') pagina = <BancoTalentos query={query} key={query.toString()} />
  else if (path === '/painel/indicados') pagina = <Indicados query={query} key={query.toString()} />
  else if (path === '/painel/conta') pagina = <><div className="cabecalho"><h1>Minha conta</h1></div><ResumoPreferencia /><TrocarSenha /></>
  return <Painel itens={itens} perfilTipo={`Lojista · ${usuario.loja_nome || ''}`} perfilNome={usuario.nome}>{pagina}</Painel>
}
