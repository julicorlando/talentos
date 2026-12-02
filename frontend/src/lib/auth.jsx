import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api } from './api'

const Ctx = createContext(null)

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(undefined) // undefined = carregando
  const [opcoes, setOpcoes] = useState(null)
  const recarregar = useCallback(async () => {
    try { const r = await api.get('/auth/eu'); setUsuario(r.usuario) } catch { setUsuario(null) }
  }, [])
  useEffect(() => {
    recarregar()
    api.get('/publico/opcoes').then(setOpcoes).catch(() => {})
    const on = () => setUsuario((u) => (u ? { ...u, trocar_senha: true } : u))
    window.addEventListener('trocar-senha', on)
    return () => window.removeEventListener('trocar-senha', on)
  }, [recarregar])
  const sair = async () => { await api.post('/auth/sair').catch(() => {}); setUsuario(null); window.location.href = '/' }
  return <Ctx.Provider value={{ usuario, setUsuario, recarregar, sair, opcoes }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)

export const destinoInicial = (u) => (u?.role === 'admin' ? '/admin' : u?.role === 'lojista' ? '/painel/vagas' : u?.role === 'interno' ? '/interno/banco' : '/candidato')
