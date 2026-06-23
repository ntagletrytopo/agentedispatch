import React, { useEffect, useRef, useState } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const ROLES = [
  { id: 'jefe_turno', label: 'Jefe de turno' },
  { id: 'superintendente', label: 'Superintendente' },
  { id: 'gerente', label: 'Gerente' },
]

const EJEMPLOS = [
  '¿Qué utilización tiene el carguío las últimas 2 horas?',
  '¿Qué afectó el envío mina el último turno?',
  'Compara el envío mina entre G1 y G2 hoy',
  '¿Cuál es la disponibilidad de palas del turno actual?',
]

function Trace({ traza }) {
  if (!traza?.length) return null
  return (
    <details className="src">
      <summary>Fuente · {traza.length} consulta{traza.length > 1 ? 's' : ''}</summary>
      <div className="trace">
        {traza.map((t, i) => (
          <div key={i}>
            <span className="tool">{t.herramienta}</span>({JSON.stringify(t.args)})
            <pre>{JSON.stringify(t.resultado, null, 1)}</pre>
          </div>
        ))}
      </div>
    </details>
  )
}

export default function App() {
  const [rol, setRol] = useState('superintendente')
  const [ahora, setAhora] = useState('')
  const [msgs, setMsgs] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef(null)

  useEffect(() => {
    fetch(`${API}/health`).then(r => r.json()).then(d => setAhora(d.ahora)).catch(() => {})
  }, [])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, busy])

  async function enviar(texto) {
    const pregunta = (texto ?? input).trim()
    if (!pregunta || busy) return
    setInput('')
    setMsgs(m => [...m, { role: 'user', text: pregunta }])
    setBusy(true)
    try {
      const r = await fetch(`${API}/chat`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pregunta, rol }),
      })
      const d = await r.json()
      setMsgs(m => [...m, { role: 'bot', text: d.respuesta, traza: d.traza }])
    } catch {
      setMsgs(m => [...m, { role: 'bot', text: 'No pude contactar al backend. ¿Está corriendo en ' + API + '?', err: true }])
    } finally { setBusy(false) }
  }

  return (
    <div className="app">
      <div className="top">
        <div className="brand">Despacho <span className="dot">·</span> Asistente</div>
        <div className="clock">{ahora ? `ahora ${ahora}` : '—'}</div>
        <div className="roles">
          {ROLES.map(r => (
            <button key={r.id} className={rol === r.id ? 'on' : ''} onClick={() => setRol(r.id)}>
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <div className="chat">
        {msgs.length === 0 && (
          <div className="hint">Pregunta por utilización, disponibilidad, envío mina, colas, tiempos de ciclo… o pide un diagnóstico de turno. Cada respuesta muestra su fuente.</div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.role}${m.err ? ' err' : ''}`}>
            {m.text}
            {m.role === 'bot' && <Trace traza={m.traza} />}
          </div>
        ))}
        {busy && <div className="msg bot">consultando…</div>}
        <div ref={end} />
      </div>

      <div className="bar">
        <div className="chips">
          {EJEMPLOS.map((e, i) => <button key={i} onClick={() => enviar(e)}>{e}</button>)}
        </div>
        <div className="row">
          <input
            value={input}
            placeholder="Escribe tu pregunta…"
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && enviar()}
          />
          <button onClick={() => enviar()} disabled={busy}>Enviar</button>
        </div>
      </div>
    </div>
  )
}
