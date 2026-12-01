import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, clearTokens, getAccessToken, setTokens } from '../api/client'

export type Role = 'elder' | 'family' | 'admin'

export interface User {
  id: string
  phone: string
  display_name: string
  role: Role
}

interface AuthState {
  user: User | null
  loading: boolean
  login: (phone: string, password: string) => Promise<void>
  register: (data: { phone: string; password: string; display_name: string; role: Role }) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!getAccessToken()) {
      setLoading(false)
      return
    }
    api<User>('/auth/me')
      .then(setUser)
      .catch(() => clearTokens())
      .finally(() => setLoading(false))
  }, [])

  async function login(phone: string, password: string) {
    const data = await api<{ access_token: string; refresh_token: string }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ phone, password }),
    })
    setTokens(data.access_token, data.refresh_token)
    const me = await api<User>('/auth/me')
    setUser(me)
  }

  async function register(info: { phone: string; password: string; display_name: string; role: Role }) {
    await api('/auth/register', { method: 'POST', body: JSON.stringify(info) })
    await login(info.phone, info.password)
  }

  async function logout() {
    const refresh = localStorage.getItem('refresh_token')
    try {
      if (refresh) await api('/auth/logout', { method: 'POST', body: JSON.stringify({ refresh_token: refresh }) })
    } catch {
      // 退出时忽略网络错误
    }
    clearTokens()
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
