import { useState } from 'react'
import { useAuth, type Role } from '../auth/AuthContext'

export default function Login() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState<Role>('elder')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (mode === 'login') await login(phone, password)
      else await register({ phone, password, display_name: name, role })
    } catch (err: any) {
      setError(err.message || '操作失败，请重试')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <h1>ElderBuddy</h1>
      <p className="hint" style={{ textAlign: 'center' }}>记得住、能跟进、家人放心的智能伙伴</p>
      <div className="card">
        <div className="tabs">
          <button className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>登录</button>
          <button className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>注册</button>
        </div>
        <form onSubmit={submit}>
          <label>手机号</label>
          <input value={phone} onChange={e => setPhone(e.target.value)} placeholder="请输入手机号" required />
          <label>密码</label>
          <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="至少 6 位" required />
          {mode === 'register' && (
            <>
              <label>您的称呼</label>
              <input value={name} onChange={e => setName(e.target.value)} placeholder="如：王奶奶" required />
              <label>身份</label>
              <select value={role} onChange={e => setRole(e.target.value as Role)}>
                <option value="elder">我是老人</option>
                <option value="family">我是家属</option>
              </select>
            </>
          )}
          {error && <div className="error">{error}</div>}
          <button className="btn" type="submit" disabled={busy} style={{ width: '100%', marginTop: 20 }}>
            {busy ? '请稍候…' : mode === 'login' ? '登录' : '注册并登录'}
          </button>
        </form>
      </div>
    </div>
  )
}
