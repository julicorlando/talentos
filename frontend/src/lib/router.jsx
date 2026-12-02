import { createContext, useContext, useEffect, useState } from 'react'

const Ctx = createContext({ path: '/', query: new URLSearchParams() })

export function navegar(to, { replace = false } = {}) {
  if (replace) window.history.replaceState({}, '', to)
  else window.history.pushState({}, '', to)
  window.dispatchEvent(new Event('rota'))
  window.scrollTo({ top: 0 })
}

export function RouterProvider({ children }) {
  const ler = () => ({ path: window.location.pathname, query: new URLSearchParams(window.location.search) })
  const [loc, setLoc] = useState(ler)
  useEffect(() => {
    const on = () => setLoc(ler())
    window.addEventListener('popstate', on)
    window.addEventListener('rota', on)
    return () => { window.removeEventListener('popstate', on); window.removeEventListener('rota', on) }
  }, [])
  return <Ctx.Provider value={loc}>{children}</Ctx.Provider>
}

export const useRota = () => useContext(Ctx)

export function casar(padrao, path) {
  const a = padrao.split('/').filter(Boolean), b = path.split('/').filter(Boolean)
  if (padrao.endsWith('/*')) { if (b.length < a.length - 1) return null } else if (a.length !== b.length) return null
  const params = {}
  for (let i = 0; i < a.length; i++) {
    if (a[i] === '*') return params
    if (a[i].startsWith(':')) params[a[i].slice(1)] = decodeURIComponent(b[i])
    else if (a[i] !== b[i]) return null
  }
  return params
}

export function Link({ to, children, className, exato, ...rest }) {
  const { path } = useRota()
  const ativo = to === path || (!exato && to !== '/' && path.startsWith(to + '/'))
  return (
    <a href={to} className={[className, ativo ? 'ativo' : ''].filter(Boolean).join(' ')} {...rest}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
        e.preventDefault(); rest.onClick?.(e); navegar(to)
      }}>{children}</a>
  )
}
