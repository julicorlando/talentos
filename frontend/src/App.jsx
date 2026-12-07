import { useEffect } from 'react'
import { Header, Rodape } from './components/Layout'
import { Carregando } from './components/ui'
import { destinoInicial, useAuth } from './lib/auth'
import { casar, navegar, useRota } from './lib/router'
import AreaAdmin from './pages/admin/Admin'
import AreaCandidato from './pages/candidato/Candidato'
import AreaInterno from './pages/interno/Interno'
import AreaLojista from './pages/lojista/Lojista'
import { Cadastro, CadastroLoja, Entrar, Recuperar, TrocarSenhaObrigatoria } from './pages/public/Auth'
import Home, { Vagas } from './pages/public/Home'
import Aviso from './pages/public/Aviso'
import Dados from './pages/public/Dados'
import Privacidade from './pages/public/Privacidade'
import Vaga from './pages/public/Vaga'

function Redirecionar({ para }) {
  useEffect(() => { navegar(para, { replace: true }) }, [para])
  return <Carregando />
}

function Protegida({ role, children }) {
  const { usuario } = useAuth()
  const { path } = useRota()
  if (usuario === undefined) return <Carregando />
  if (!usuario) return <Redirecionar para={`/entrar?proximo=${encodeURIComponent(path)}`} />
  if (usuario.trocar_senha) return <TrocarSenhaObrigatoria />
  if (usuario.role !== role) return <Redirecionar para={destinoInicial(usuario)} />
  return children
}

function SoVisitante({ children }) {
  const { usuario } = useAuth()
  if (usuario === undefined) return <Carregando />
  if (usuario) return <Redirecionar para={destinoInicial(usuario)} />
  return children
}

export default function App() {
  const { path } = useRota()
  let pagina, rodape = true
  let m
  if (path === '/') pagina = <Home />
  else if (path === '/vagas') pagina = <Vagas />
  else if ((m = casar('/vagas/:id', path))) pagina = <Vaga id={m.id} />
  else if (path === '/privacidade') pagina = <Privacidade />
  else if (path === '/aviso') pagina = <Aviso />
  else if (path === '/dados') pagina = <Dados />
  else if (path === '/cadastro-loja') { pagina = <CadastroLoja />; rodape = false }
  else if (path === '/entrar') { pagina = <SoVisitante><Entrar /></SoVisitante>; rodape = false }
  else if (path === '/cadastro') { pagina = <SoVisitante><Cadastro /></SoVisitante>; rodape = false }
  else if (path === '/recuperar') { pagina = <Recuperar />; rodape = false }
  else if (casar('/candidato/*', path)) { pagina = <Protegida role="candidato"><AreaCandidato /></Protegida>; rodape = false }
  else if (casar('/painel/*', path)) { pagina = <Protegida role="lojista"><AreaLojista /></Protegida>; rodape = false }
  else if (casar('/interno/*', path)) { pagina = <Protegida role="interno"><AreaInterno /></Protegida>; rodape = false }
  else if (casar('/admin/*', path)) { pagina = <Protegida role="admin"><AreaAdmin /></Protegida>; rodape = false }
  else pagina = <div className="container secao center"><h1>Página não encontrada</h1><p><a href="/">Voltar ao início</a></p></div>
  return (
    <>
      <Header />
      {pagina}
      {rodape && <Rodape />}
    </>
  )
}
