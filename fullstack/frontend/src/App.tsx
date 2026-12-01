import { useAuth } from './auth/AuthContext'
import Login from './pages/Login'
import ElderHome from './pages/ElderHome'
import FamilyHome from './pages/FamilyHome'

export default function App() {
  const { user, loading } = useAuth()

  if (loading) {
    return <div className="app-shell"><p className="hint">正在加载…</p></div>
  }
  if (!user) return <Login />

  if (user.role === 'family') return <FamilyHome />
  if (user.role === 'admin') {
    return (
      <div className="app-shell">
        <div className="topbar"><h1>管理端</h1></div>
        <div className="card"><h2>后台管理</h2><p className="hint">用户管理与审计日志功能可扩展。当前请先使用老人端或家属端。</p></div>
      </div>
    )
  }
  return <ElderHome />
}
