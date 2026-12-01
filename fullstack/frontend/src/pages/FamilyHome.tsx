import { useState } from 'react'
import { get } from '../api/client'
import { useAuth } from '../auth/AuthContext'

interface Memory { id: string; content: string; category: string }
interface Reminder { id: string; title: string; remind_at: string; status: string }

export default function FamilyHome() {
  const { user, logout } = useAuth()
  const [elderPhone, setElderPhone] = useState('')
  const [memories, setMemories] = useState<Memory[] | null>(null)
  const [reminders, setReminders] = useState<Reminder[] | null>(null)
  const [error, setError] = useState('')

  async function view() {
    setError(''); setMemories(null); setReminders(null)
    try {
      const m = await get<Memory[]>(`/family/elders/${encodeURIComponent(elderPhone)}/memories`)
      const r = await get<Reminder[]>(`/family/elders/${encodeURIComponent(elderPhone)}/reminders`)
      setMemories(m); setReminders(r)
    } catch (e: any) {
      setError(e.message || '无法查看，请确认老人已授权')
    }
  }

  return (
    <div className="app-shell">
      <div className="topbar">
        <h1>家属端 · {user?.display_name}</h1>
        <button className="btn small secondary" onClick={logout}>退出</button>
      </div>
      <div className="card">
        <h2>查看家人的情况</h2>
        <p className="hint">只有在老人明确授权后，您才能看到对应内容。这是为了保护老人的隐私。</p>
        <label>家人的手机号</label>
        <input value={elderPhone} onChange={e => setElderPhone(e.target.value)} placeholder="输入老人注册时的手机号" />
        <button className="btn" onClick={view} style={{ marginTop: 16 }}>查看</button>
        {error && <div className="error">{error}</div>}
      </div>
      {memories !== null && (
        <div className="card">
          <h2>授权您可以看到的记忆</h2>
          {memories.length === 0 ? <p className="hint">老人还没有授权具体记忆给您。</p> :
            memories.map(m => <div className="list-item" key={m.id}><span>{m.content}</span><span className="tag">{m.category}</span></div>)}
        </div>
      )}
      {reminders !== null && (
        <div className="card">
          <h2>提醒安排</h2>
          {reminders.length === 0 ? <p className="hint">暂无提醒。</p> :
            reminders.map(r => <div className="list-item" key={r.id}>
              <div><div className="title">{r.title}</div><div className="meta">{new Date(r.remind_at).toLocaleString('zh-CN')}</div></div>
              <span className={`tag ${r.status}`}>{r.status === 'done' ? '已完成' : '待办'}</span>
            </div>)}
        </div>
      )}
    </div>
  )
}
