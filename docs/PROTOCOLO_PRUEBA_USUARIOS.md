# Protocolo de prueba con usuarios — RAG CvLAC

> **Objetivo:** validar la usabilidad y utilidad del sistema con usuarios reales
> y recopilar la evidencia de los MUST `V-U01`–`V-U05` del
> `docs/PLAN_VALIDACION.md` (éxito de tarea, SUS, satisfacción, verificación de
> fuentes y confianza).
> **Versión del sistema:** muestra CvLAC de 1.000 investigadores
> (`cvlac_real_1000`), etiqueta “Muestra CvLAC · 1000 investigadores”.
> **Duración por sesión:** 30–40 minutos.

---

## 1. Participantes

| Aspecto | Definición |
|---|---|
| Tamaño | 20 participantes (mínimo 15 si hay cancelaciones) |
| Perfil | Investigadores, gestores de investigación o estudiantes de posgrado familiarizados con CvLAC |
| Diversidad | Al menos 6 perfiles no técnicos y 6 técnicos; mezcla de áreas |
| Reclutamiento | Invitación directa y correo institucional |
| Incentivo | El definido por el proyecto (no condiciona la participación) |
| Exclusión | Haber participado en el desarrollo o en pruebas internas |

## 2. Consentimiento y privacidad

Antes de empezar, el participante firma (o acepta verbalmente con registro) un
consentimiento que cubre:

- propósito de la prueba y carácter voluntario;
- datos recogidos: identificador anónimo (`P01`…`P20`), tareas, tiempos,
  respuestas de cuestionarios y observaciones;
- **no** se recogen datos personales sensibles ni se graba sin permiso;
- las consultas se registran sin asociarlas a la identidad;
- posibilidad de retirarse en cualquier momento sin consecuencia;
- uso exclusivo para el informe del proyecto.

Los datos se guardan en `docs/plantillas/sesiones.csv` y
`docs/plantillas/sus.csv` con el identificador anónimo, nunca con el nombre.

## 3. Entorno y preparación

1. Levantar el stack: `docker compose up -d` (Qdrant, backend y frontend).
2. Verificar `http://localhost:8081/health` → `{"status":"ok"}`.
3. Comprobar que el frontend muestra la etiqueta “1000 investigadores”.
4. Abrir una conversación nueva por tarea (`Nueva consulta`) para evitar que el
   historial influya, salvo en la tarea de seguimiento.
5. Tener a mano la hoja de observación y el cronómetro.
6. Silenciar notificaciones y no intervenir salvo bloqueo técnico.

> Si el proveedor del LLM agota la cuota durante la sesión, las consultas
> deterministas (listados, conteos, enlaces, negativas) siguen funcionando. Se
> anota la incidencia y se repite la tarea en otra franja.

## 4. Tareas

Cada tarea se lee tal cual, sin explicar dónde hacer clic. El moderador solo
responde “¿qué esperarías encontrar?” si el participante se bloquea más de 60 s.

| # | Tarea | Consulta sugerida | Criterio de éxito | HU |
|---|---|---|---|---|
| T1 | Consulta puntual | “¿Cuál es la formación académica de Elena Stashenko?” | Menciona doctorado y química | HU-04 |
| T2 | Consulta temática | “¿Qué investigadores trabajan en salud pública?” | Lista ≥ 5 investigadores con enlace | HU-05 |
| T3 | Consulta relacional | “¿Qué investigadores de Boyacá han trabajado en educación?” | Lista acotada a Boyacá | HU-05 |
| T4 | Comparación | “¿Quién tiene más artículos publicados, Elena Stashenko u Olena Klimenko Klimenko?” | Cifras 314 y 126, conclusión correcta | HU-06 |
| T5 | Conteo | “¿Cuántos libros ha publicado Olga Lucia Bejarano Bejarano?” | Responde 11 | HU-06 |
| T6 | Afiliación | “¿Quiénes integran el grupo GAIA?” | Lista de integrantes con enlaces | HU-05 |
| T7 | Enlace a la fuente | “Dame el enlace de la hoja de vida de Elena Stashenko.” | Enlace CvLAC correcto | HU-03 |
| T8 | Negativa | “¿Qué investigadores trabajan en computación cuántica?” | Rechazo claro, sin inventar | HU-04-5 |
| T9 | Seguimiento | “¿Cuántos artículos tiene Elena Stashenko?” y luego “¿Y Olena Klimenko?” | Segunda respuesta con 126 | HU-07 |
| T10 | Verificación de cita | Abrir la fuente citada en T2 o T5 | La fuente respalda la afirmación | HU-10 |

**Contramedida de orden:** alternar el orden de T2–T6 entre participantes para
evitar sesgo de aprendizaje.

## 5. Instrumentos

### 5.1 SUS (después de todas las tareas)

Escala 1 (totalmente en desacuerdo) a 5 (totalmente de acuerdo). Ítems
alternos en positivo y negativo; el puntaje se normaliza a 0–100.

1. Creo que me gustaría usar este sistema con frecuencia.
2. Encontré el sistema innecesariamente complejo.
3. Pensé que el sistema era fácil de usar.
4. Creo que necesitaría apoyo técnico para poder usar este sistema.
5. Encontré las distintas funciones del sistema bien integradas.
6. Pensé que había demasiada inconsistencia en el sistema.
7. Imagino que la mayoría de la gente aprendería a usar este sistema muy rápido.
8. Encontré el sistema muy engorroso de usar.
9. Me sentí muy seguro al usar el sistema.
10. Necesité aprender muchas cosas antes de poder empezar a usar el sistema.

Cálculo: ítems impares → `respuesta − 1`; pares → `5 − respuesta`; suma × 2,5.

### 5.2 SEQ (después de cada tarea)

“¿Qué tan fácil fue completar esta tarea?” — 1 (muy difícil) a 7 (muy fácil).

### 5.3 Confianza y satisfacción (al final)

- Confianza en las respuestas: 1–5 (favorable = 4–5).
- Facilidad general: favorable / neutral / desfavorable.
- Aspecto y legibilidad: favorable / neutral / desfavorable.
- ¿Abrirías y verificarías la fuente citada? sí / no / a veces.
- Comentario abierto (2–3 líneas).

## 6. Registro de datos

Una fila por tarea y participante en `docs/plantillas/sesiones.csv`:

```
sesion_id,participante_id,perfil,fecha,tarea_id,orden,inicio,fin,exito,errores,seq,observaciones
```

Una fila por participante en `docs/plantillas/sus.csv`:

```
participante_id,fecha,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10,sus_total,confianza,facilidad,aspecto,verifica_fuente,comentario
```

Reglas de registro:

- `exito` = 1 si cumple el criterio de la tarea sin ayuda; 0 si no.
- `errores` = número de intentos fallidos o malinterpretaciones.
- `seq` = 1–7.
- `observaciones` = cita textual breve (sin datos personales).

## 7. Guion del moderador

1. Bienvenida y consentimiento (3 min).
2. Explicar que se evalúa el sistema, no a la persona.
3. Pedir “pensar en voz alta”.
4. Leer cada tarea y cronometrar desde que termina de leerla.
5. No ayudar; si hay bloqueo técnico, anotar y resolver.
6. Aplicar SEQ tras cada tarea.
7. Aplicar SUS y preguntas finales.
8. Agradecer y cerrar.

## 8. Métricas y umbrales

| Métrica | Cálculo | Umbral |
|---|---|---|
| Éxito de tarea (`V-U01`) | tareas con éxito / total | ≥ 85 % |
| SUS (`V-U02`) | media del puntaje normalizado | ≥ 70 |
| Satisfacción (`V-U03`) | % favorable en facilidad y aspecto | ≥ 75 % |
| Verificación de fuentes (`V-U04`) | % que abre y verifica | ≥ 90 % |
| Confianza (`V-U05`) | % con 4–5/5 | ≥ 75 % |
| SEQ | mediana por tarea | ≥ 5 |
| Tiempo por tarea | mediana y P95 | se reporta |

Se reportan medias, medianas, P50/P95 e **intervalo de confianza del 95 %**.
Con 20 participantes, el error estándar de una proporción cercana a 0,8 es
≈ 0,09; se interpreta con cautela y se acompaña del detalle cualitativo.

## 9. Análisis

1. Descriptivo por tarea y por perfil (técnico / no técnico).
2. Comparación de éxito y SEQ entre perfiles.
3. Codificación temática de los comentarios (máximo 5 categorías).
4. Lista de los 5 problemas más frecuentes con severidad S1–S4.
5. Plan de mejora con responsable y fecha de re-medición.

## 10. Riesgos de la sesión

| Riesgo | Mitigación |
|---|---|
| Cuota del LLM agotada | Consultas deterministas siguen; repetir en otra franja |
| El participante abandona | Sesión de reemplazo; mínimo 15 |
| Sesgo del moderador | Guion fijo y lectura literal de tareas |
| Pérdida de datos | Exportar los CSV al terminar cada sesión |
| Confusión por el historial | Nueva consulta por tarea (salvo T9) |

## 11. Checklist previo a la primera sesión

- [ ] Stack `healthy` y etiqueta del corpus correcta.
- [ ] Consentimiento impreso o digital.
- [ ] `sesiones.csv` y `sus.csv` creados con encabezados.
- [ ] Cronómetro y hoja de observación.
- [ ] Orden de tareas asignado por participante.
- [ ] Copia de seguridad de los datos al cierre de cada jornada.
- [ ] Participantes confirmados y recordatorio enviado.

**Fin del protocolo.**
