import { useEffect, useState } from 'react'
import { get, post, patch, del } from '../api/client'
import VoiceInput from '../components/VoiceInput'
import { useAuth } from '../auth/AuthContext'

interface Reminder {
  id: string
  title: string
  remind_at: string
  status: string
  repeat_rule: string
  note: string | null
}
interface Memory { id: string; content: string; category: string; created_at: string }
interface ChatMsg { role: 'user' | 'assistant'; content: string; engine?: string }

export default function ElderHome() {
  const { user, logout } = useAuth()
  const [tab, setTab] = useState<'chat' | 'reminders' | 'memories'>('chat')

  return (
    <div className="app-shell">
      <div className="topbar">
        <h1>您好，{user?.display_name}</h1>
        <button className="btn small secondary" onClick={logout}>退出</button>
      </div>
      <div className="tabs">
        <button className={tab === 'chat' ? 'active' : ''} onClick={() => setTab('chat')}>💬 说说话</button>
        <button className={tab === 'reminders' ? 'active' : ''} onClick={() => setTab('reminders')}>⏰ 我的提醒</button>
        <button className={tab === 'memories' ? 'active' : ''} onClick={() => setTab('memories')}>🧠 记了什么</button>
      </div>
      {tab === 'chat' && <ChatTab />}
      {tab === 'reminders' && <RemindersTab />}
      {tab === 'memories' && <MemoriesTab />}
    </div>
  )
}

function ChatTab() {
  const [text, setText] = useState('')
  const [messages, setMessages] = useState<ChatMsg[]>([
    { role: 'assistant', content: '您好！想说什么就直接说或按话筒，比如「明天下午三点提醒我买药」。' },
  ])
  const [sessionId, setSessionId] = useState<string | undefined>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [engine, setEngine] = useState<string>('')

  async function send() {
    if (!text.trim() || busy) return
    setBusy(true)
    setError('')
    const userText = text
    setText('')
    setMessages(m => [...m, { role: 'user', content: userText }])
    try {
      const res = await post<{ reply: string; session_id: string; engine?: string }>('/chat', { text: userText, session_id: sessionId })
      setSessionId(res.session_id)
      if (res.engine) setEngine(res.engine)
      setMessages(m => [...m, { role: 'assistant', content: res.reply, engine: res.engine }])
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
        <h2 style={{ margin: 0 }}>跟小伴说说话</h2>
        <span className="engine-badge">
          {engine === 'llm' ? 'AI 大模型' : engine === 'local' ? '本地智能模式' : '智能助手'}
        </span>
      </div>
      <div>
        {messages.map((m, i) => (
          <div key={i} className={`chat-bubble ${m.role}`}>{m.content}</div>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
      <div style={{ marginTop: 20 }}>
        <VoiceInput value={text} onChange={setText} />
        <button className="btn" onClick={send} disabled={busy} style={{ marginTop: 10 }}>
          {busy ? '小伴在想…' : '发送'}
        </button>
      </div>
    </div>
  )
}

function RemindersTab() {
  const [items, setItems] = useState<Reminder[]>([])
  const [title, setTitle] = useState('')
  const [when, setWhen] = useState('')
  const [error, setError] = useState('')

  async function load() {
    try { setItems(await get<Reminder[]>('/reminders')) } catch (e: any) { setError(e.message) }
  }
  useEffect(() => { load() }, [])

  async function add() {
    if (!title.trim() || !when) { setError('请填写事项和时间'); return }
    try {
      await post('/reminders', { title, remind_at: new Date(when).toISOString(), repeat_rule: 'none' })
      setTitle(''); setWhen(''); setError(''); await load()
    } catch (e: any) { setError(e.message) }
  }

  async function toggle(r: Reminder) {
    const next = r.status === 'done' ? 'confirmed' : 'done'
    await patch(`/reminders/${r.id}`, { status: next }); await load()
  }

  async function remove(id: string) {
    await del(`/reminders/${id}`); await load()
  }

  const fmt = (s: string) => new Date(s).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

  return (
    <div className="card">
      <h2>我的提醒</h2>
      <label>要提醒我做什么</label>
      <input value={title} onChange={e => setTitle(e.target.value)} placeholder="例如：买药" />
      <label>什么时候</label>
      <input type="datetime-local" value={when} onChange={e => setWhen(e.target.value)} />
      <button className="btn" onClick={add} style={{ marginTop: 16 }}>+ 添加提醒</button>
      {error && <div className="error">{error}</div>}
      <div style={{ marginTop: 20 }}>
        {items.length === 0 && <p className="hint">还没有提醒，可以在上面添加，或直接对小伴说。</p>}
        {items.map(r => (
          <div className="list-item" key={r.id}>
            <div>
              <div className="title">{r.title}</div>
              <div className="meta">{fmt(r.remind_at)} · <span className={`tag ${r.status}`}>{r.status === 'done' ? '已完成' : '待提醒'}</span></div>
            </div>
            <div>
              <button className="btn small secondary" onClick={() => toggle(r)}>{r.status === 'done' ? '恢复' : '完成'}</button>
              <button className="btn small danger" onClick={() => remove(r.id)}>删除</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function MemoriesTab() {
  const [items, setItems] = useState<Memory[]>([])
  const [content, setContent] = useState('')
  const [category, setCategory] = useState('general')
  const [error, setError] = useState('')

  async function load() { try { setItems(await get<Memory[]>('/memories')) } catch (e: any) { setError(e.message) } }
  useEffect(() => { load() }, [])

  async function add() {
    if (!content.trim()) { setError('请先写点内容'); return }
    await post('/memories', { content, category }); setContent(''); setError(''); await load()
  }
  async function remove(id: string) { await del(`/memories/${id}`); await load() }

  return (
    <div className="card">
      <h2>小伴记住了什么</h2>
      <p className="hint">您记的事只有您能看到；您可以随时删除，也可以授权给家人查看。</p>
      <label>记一件事</label>
      <input value={content} onChange={e => setContent(e.target.value)} placeholder="例如：我喜欢早上喝豆浆" />
      <label>类别</label>
      <select value={category} onChange={e => setCategory(e.target.value)}>
        <option value="general">日常</option>
        <option value="health">健康</option>
        <option value="preference">喜好</option>
      </select>
      <button className="btn" onClick={add} style={{ marginTop: 16 }}>+ 记下来</button>
      {error && <div className="error">{error}</div>}
      <div style={{ marginTop: 20 }}>
        {items.map(m => (
          <div className="list-item" key={m.id}>
            <div>{m.content} <span className="tag">{m.category}</span></div>
            <button className="btn small danger" onClick={() => remove(m.id)}>删除</button>
          </div>
        ))}
      </div>
    </div>
  )
}
