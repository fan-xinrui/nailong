import { useEffect, useRef, useState } from 'react'

interface Props {
  value: string
  onChange: (text: string) => void
  placeholder?: string
}

export default function VoiceInput({ value, onChange, placeholder }: Props) {
  const [listening, setListening] = useState(false)
  const [supported, setSupported] = useState(false)
  const recRef = useRef<any>(null)

  useEffect(() => {
    const w = window as any
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition
    if (SR) {
      setSupported(true)
      const rec = new SR()
      rec.lang = 'zh-CN'
      rec.interimResults = false
      rec.onresult = (e: any) => {
        const text = e.results[0][0].transcript
        onChange(value ? `${value}${text}` : text)
      }
      rec.onend = () => setListening(false)
      rec.onerror = () => setListening(false)
      recRef.current = rec
    }
  }, [value, onChange])

  function toggle() {
    if (!recRef.current) return
    if (listening) recRef.current.stop()
    else {
      try { recRef.current.start(); setListening(true) } catch { setListening(false) }
    }
  }

  return (
    <div>
      <textarea
        value={value}
        onChange={e => onChange(e.target.value)}
        placeholder={placeholder || '在这里说话或打字…'}
        rows={4}
      />
      {supported && (
        <button className={`btn small ${listening ? 'danger' : 'secondary'}`} onClick={toggle} style={{ marginTop: 10 }}>
          {listening ? '● 正在听…点击停止' : '🎤 点击说话'}
        </button>
      )}
    </div>
  )
}
