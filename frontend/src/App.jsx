import React, { useEffect, useRef, useState } from 'react'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const EJEMPLOS = [
  'Desglosa el tiempo de ciclo del último turno',
  '¿Qué disponibilidad tienen las palas del turno actual?',
  'Compara utilización y pérdidas entre los últimos turnos',
  '¿Cuál es el cuello de botella ahora?',
]

function Logo() {
  return (
    <div className="logo">
      <svg width="40" height="30" viewBox="0 0 40 30" aria-label="Antofagasta Minerals">
        <polygon points="0,30 10,8 20,30" fill="#3FA9B4" />
        <polygon points="11,30 20,2 29,30" fill="#E2611E" />
        <polygon points="20,30 30,9 40,30" fill="#0E7C8B" />
      </svg>
      <div className="wordmark">
        <div className="a">ANTOFAGASTA</div>
        <div className="m">MINERALS</div>
      </div>
    </div>
  )
}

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
        body: JSON.stringify({ pregunta }),
      })
      const d = await r.json()
      setMsgs(m => [...m, { role: 'bot', text: d.respuesta, traza: d.traza, especialista: d.especialista_nombre }])
    } catch {
      setMsgs(m => [...m, { role: 'bot', text: 'No pude contactar al backend. ¿Está corriendo en ' + API + '?', err: true }])
    } finally { setBusy(false) }
  }

  return (
    <div className="app">
      <div className="top">
        <Logo />
        <div className="subtitle">Asistente de despacho</div>
        <div className="clock">{ahora ? `ahora ${ahora}` : '—'}</div>
      </div>

      <div className="chat">
        {msgs.length === 0 && (
          <div className="hint">Pregunta por utilización y disponibilidad, tiempos de ciclo (carga, descarga, viaje, aculatamiento, colas), comparación entre turnos o cuellos de botella. Un equipo de agentes especialistas resuelve cada tema. Cada respuesta muestra su fuente.</div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.role}${m.err ? ' err' : ''}`}>
            {m.role === 'bot' && m.especialista && <div className="tag">◆ {m.especialista}</div>}
            {m.text}
            {m.role === 'bot' && <Trace traza={m.traza} />}
          </div>
        ))}
        {busy && <div className="msg bot thinking">consultando…</div>}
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
