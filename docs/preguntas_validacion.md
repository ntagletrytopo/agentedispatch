# Preguntas de validación

Esta es la lista contra la que se valida el prototipo (ver AGENT_BRIEF.md
§10, "Definición de hecho"). **Completar con las preguntas reales que
jefe de turno, superintendente y gerente harían, en su lenguaje exacto** —
las de abajo son ejemplos de formato, no la lista final.

Para cada pregunta: anotar la respuesta esperada (cifra aproximada,
calculada independientemente) antes de probar el sistema, para poder
comparar.

## Formato

```
### Pregunta
"..."

### Quién la haría
jefe de turno | superintendente | gerente

### Respuesta esperada (calculada independiente, ej. en notebook)
...

### Función(es) de tools.yaml que debería invocar
...
```

---

### Pregunta
"¿Qué utilización tiene el carguío en las últimas 2 horas?"

### Quién la haría
jefe de turno

### Respuesta esperada
PENDIENTE — calcular manualmente contra df_states.csv antes de probar.

### Función(es) esperada(s)
utilizacion (con eqmttype_filtro resuelto desde ontologia.yaml→carguio)

---

### Pregunta
"¿Qué afectó el envío mina el último turno?"

### Quién la haría
superintendente

### Respuesta esperada
PENDIENTE

### Función(es) esperada(s)
causas_demora y/o ciclo_carguio_transporte

---

<!-- Agregar el resto de las preguntas reales acá, mismo formato. -->
