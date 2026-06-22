/*
 * Componente principal de chat. Consume POST {VITE_API_URL}/chat con
 * streaming SSE (ver backend/app/main.py).
 *
 * IMPLEMENTAR:
 *   - Input de texto + lista de mensajes (usuario / asistente).
 *   - Al enviar: POST /chat con {"pregunta": texto}, leer el stream y
 *     renderizar token a token.
 *   - Mostrar, debajo de cada respuesta del asistente, la "evidencia"
 *     cruda que vino del cálculo (cifra, período, n_eventos) en un
 *     formato secundario/colapsable — el Superintendente debe poder
 *     verificar de dónde salió el número sin que estorbe la lectura
 *     principal.
 *   - Selector simple de rol (jefe de turno / superintendente / gerente)
 *     si AGENT_BRIEF.md define que el rol afecta el comportamiento;
 *     si no, omitir.
 *
 * No usar localStorage/sessionStorage. Estado solo en memoria (useState).
 */

export default function ChatAsistente() {
  // TODO: implementar.
  return null;
}
