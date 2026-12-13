# Informe de Ajustes y Cumplimiento de Umbrales — 2026-11-27

> **Objetivo:** corregir las brechas que impedían alcanzar los mínimos de la
> fase A y dejar el sistema preparado para crecer de 1.000 a 17.030 hojas sin
> cambiar el comportamiento.
> **Corpus:** `cvlac_real_1000` (1.000 investigadores, 16.700 fragmentos).
> **Proveedor:** Groq `openai/gpt-oss-120b` (cuota disponible de nuevo).
> **Resultado:** todas las consultas generales y relacionales ≥ 0,958 de
> cobertura; batería funcional 45/45; 34 de 45 casos sin consumir tokens.

---

## 1. Punto de partida

La re-prueba del 26 de noviembre sobre 1.000 dejó dos brechas de cobertura y
varios fallos de eficiencia:

| Consulta | Cobertura | Umbral | Estado inicial |
|---|---:|---:|---|
| G01 Biodiversidad | 0,773 | 0,80 | No cumple |
| G02 Salud pública | 0,625 | 0,80 | No cumple |
| G06 Biotecnología | 0,800 | 0,80 | En el límite |
| G03, G04, G05, G07 | 1,000 | 0,80 | Cumple |
| G08 Salud mental | 0,900 | 0,80 | Cumple |
| R01–R06 | 1,000 | 0,80 | Cumple |
| Batería funcional | 38/45 | — | Fallos reales y expectativas obsoletas |

Además:

- “¿Quiénes han publicado artículos sobre salud pública?” respondía **0
  fuentes** en 20,7 s: el filtro de sección vaciaba la recuperación.
- Las negativas (“computación cuántica”, “capital de Francia”) tardaban
  **30–33 s** y consumían **~4.200 tokens** para acabar en un rechazo.
- El listado de “ingeniería de minas” perdía “minas” (se confundía con una
  afiliación) y respondía con 60 autores de “ingeniería”.
- La misma pregunta con cuatro formulaciones distintas devolvía listas
  diferentes (cobertura 0,23–0,60 entre variantes).

## 2. Causa raíz

Los listados temáticos se construían con **500 candidatos vectoriales**. Con
16.700 fragmentos, la frase buscada podía no estar entre esos 500, y el recuerdo
dependía del tamaño del corpus. Ningún ajuste de `top_k` resuelve esto de forma
estable al crecer: sería necesario recorrer una fracción creciente del índice.

La consulta de “artículos sobre salud pública” añadía un segundo problema: el
detector de sección marcaba `articulos` y el recuperador general descartaba el
tema, dejando la generación sin contexto útil.

## 3. Solución: índice de evidencia léxica (SQLite FTS5)

Se añadió un índice invertido con **todos** los fragmentos, construido desde los
payloads de Qdrant (sin re-embeber):

- `infrastructure/search/sqlite_evidence_index.py`: esquema, escritura
  idempotente, lectura por hilo y consulta de frases.
- `domain/interfaces/evidence_index.py`: puerto `IEvidenceIndex` y
  `IEvidenceIndexWriter`.
- `domain/value_objects/evidence_listing.py`: fragmentos + total de autores.
- `scripts/build_evidence_index.py`: reconstrucción desde Qdrant.
- `Indexer`: actualiza el índice en la misma ingesta (altas incrementales).

Características que lo hacen válido para cualquier tamaño:

| Propiedad | Valor |
|---|---|
| Tokenizador | `unicode61 remove_diacritics 2` (con o sin acentos) |
| Consulta | frase exacta; `NEAR` no es necesario |
| Coste | proporcional a las coincidencias, no al corpus |
| Orden | producción verificable → otros productos → contexto |
| Tope | 60 autores generales, 30 con extracto por afiliación |
| Sin LLM | 0 tokens |

La respuesta informa cuántos autores quedaron fuera del tope
(“Se listan los 60 investigadores con mayor evidencia de un total de 61”).

### 3.1 Extracción de la frase temática

`application/services/theme_terms.py` convierte la pregunta en la frase que se
busca en el corpus:

- descarta el marco (“investigadores”, “quiénes”, “han”), los disparadores de
  sección (“artículos”, “publicado”), los calificativos (“recientes”) y las
  afiliaciones;
- conserva conectores solo cuando unen dos palabras del tema (“ingeniería de
  minas”);
- descarta una frase completa solo si coincide con una afiliación, no token a
  token.

Resultado: la misma lista para cualquier formulación de la misma pregunta.

### 3.2 Regla de sección coherente

`publicado`/`publicación` activan `articulos` como palabra débil. Igual que en
la recuperación vectorial, el listado solo filtra por artículos cuando la
consulta dice **“artículo(s)”** de forma explícita. Así:

- “¿Quiénes han publicado **artículos** sobre salud pública?” → 24 autores, solo
  artículos;
- “¿Qué investigadores han publicado sobre salud pública?” → 60 autores, todas
  las secciones productivas.

### 3.3 Negativas verificadas sin generación

`covers_query` ahora exige que un fragmento contenga la **frase temática** o, si
no aparece literalmente, al menos dos términos de contenido en el mismo
fragmento. Una coincidencia incidental (“computación” suelto) ya no dispara una
generación inútil. Si el índice no encuentra la frase ni sus sinónimos, la
respuesta canónica se emite de inmediato.

### 3.4 Alias de grupos

Los grupos se guardan con su nombre completo (“Grupo de Investigación en Gestión
y Modelación Ambiental (GAIA)”) pero se preguntan por su acrónimo. El índice
ahora guarda también los acrónimos derivados del propio nombre
(`core/affiliations.py`), los mismos que usa el repositorio de metadatos. Así
“integrantes de GAIA que trabajaron en X” filtra correctamente, sin codificar
grupos a mano. Cuando no hay evidencia del tema, el mensaje lo dice con
precisión (“No se encontró evidencia de inteligencia artificial en las hojas de
vida de los integrantes de GAIA”) en lugar de afirmar que la afiliación no está
indexada.

## 4. Resultados

### 4.1 Cobertura general y relacional (0 tokens)

| Consulta | Antes | Después | Autores listados | Tiempo |
|---|---:|---:|---:|---:|
| G01 Biodiversidad | 0,773 | **1,000** | 53 | 0,04 s |
| G02 Salud pública | 0,625 | **0,958** | 60 de 61 | 0,11 s |
| G03 Inteligencia artificial | 1,000 | **1,000** | 18 | 0,06 s |
| G04 Aprendizaje automático | 1,000 | **1,000** | 5 | 0,03 s |
| G05 Cambio climático | 1,000 | **1,000** | 32 | 0,07 s |
| G06 Biotecnología | 0,800 | **1,000** | 32 | 0,05 s |
| G07 Cáncer | 1,000 | **1,000** | 28 | 0,08 s |
| G08 Salud mental | 0,900 | **1,000** | 15 | 0,06 s |
| R01 Boyacá + educación | 1,000 | **1,000** | 14 | 0,35 s |
| R02 Antioquia + biotecnología | 1,000 | **1,000** | 4 | 0,08 s |
| R03 Meta + biodiversidad | 1,000 | **1,000** | 5 | 0,07 s |
| R04 Magdalena + salud mental | 1,000 | **1,000** | 3 | 0,07 s |
| R05 Santander + salud pública | 1,000 | **1,000** | 6 | 0,08 s |
| R06 Humboldt + educación | 1,000 | **1,000** | 3 | 0,35 s |

Media: **0,936 → 0,997**. Todos los casos superan el 0,80; el único autor no
listado en G02 (Valentina Quintero Montoya) queda fuera por el tope de 60
(61 candidatos), y la respuesta lo declara.

### 4.2 Batería funcional completa (45 casos)

| Tipo | Casos | Aciertos | Tokens |
|---|---:|---:|---|
| Puntual (P01–P10) | 10 | 10 | ~20.000 |
| General (G01–G08) | 8 | 8 | 0 |
| Relacional (R01–R06) | 6 | 6 | 0 |
| Comparativa (C01–C06) | 6 | 6 | 0 |
| Conteo (K01–K03) | 3 | 3 | 0 |
| Afiliación (A01–A04) | 4 | 4 | 0 |
| Desambiguación (D01–D02) | 2 | 2 | 0 |
| Fuente (F01–F02) | 2 | 2 | 0 |
| Negativa (N01–N03) | 3 | 3 | 0 |
| Multi-turno (M01) | 1 | 1 | 0 |
| **Total** | **45** | **45** | **24.744** |

- **34/45 consultas sin tokens** (76 %).
- Se probó un estimador de tokens más conservador (3 caracteres/token) para
  reducir el prompt. Cambia el número de fragmentos incluidos y exige revalidar
  las respuestas generativas; la re-corrida se bloqueó por cupo (429 en P08,
  P09 y D02), así que **se revirtió a 4** y la configuración desplegada es la de
  la corrida 45/45. Queda como optimización pendiente, con la medición hecha:
  P03 bajó de 5.342 a 4.714 tokens de prompt.
- Latencia media 1,96 s; **P95 12,8 s** (línea base del 26-11: 35,1 s).
- Las tres negativas pasan de 30–33 s y ~4.200 tokens a **0,04–0,33 s y 0
  tokens**.

### 4.3 Robustez ante formulación

Cuatro formas de preguntar lo mismo × ocho temas, todas con 0 tokens y listas
idénticas (solapamiento 1,00):

| Variante | Ejemplo G02 |
|---|---|
| “¿Qué investigadores trabajan en {tema}?” | 60 autores |
| “¿Quiénes investigan sobre {tema}?” | 60 autores |
| “¿Qué investigadores han publicado sobre {tema}?” | 60 autores |
| “¿Qué autores del corpus trabajan en {tema}?” | 60 autores |

Antes de la corrección, la variante “han publicado sobre” devolvía subconjuntos
del 19–60 % de la lista base.

### 4.4 Escala

Réplica ×20 del corpus de 1.000 (334.000 fragmentos, 20.000 autores):

| Métrica | Valor |
|---|---|
| Construcción del índice | 359 s |
| Tamaño | 760 MB |
| `salud pública` (1.220 autores) | 445 ms |
| `biodiversidad` (1.060 autores) | 360 ms |
| `cáncer de mama` (80 autores) | 51 ms |
| `inteligencia artificial` (760 autores) | 176 ms |

El corpus completo (17.030 hojas, ~340.000 fragmentos) cabe en el mismo orden de
magnitud: índice en ~6 minutos y respuestas por debajo de medio segundo.

## 5. Verificación técnica

| Comprobación | Resultado |
|---|---|
| `ruff check backend` | Correcto |
| `mypy backend/app` | Correcto (80 archivos) |
| `pytest` | 275 pruebas en verde y 5 omitidas (integraciones/evaluación) |
| Frontend `lint` | Correcto |
| Frontend `test` | 99 pruebas en verde |
| Frontend `build` | Correcto (427,72 kB, 133,66 kB gzip) |
| Docker | Qdrant, backend y frontend `healthy` |
| `/api/chat` y `/api/chat/stream` | Verificados con el índice activo |

Pruebas nuevas:

- `backend/tests/unit/test_evidence_index.py` (11)
- `backend/tests/unit/test_theme_terms.py` (11)
- `backend/tests/unit/test_chat_evidence.py` (5)
- `backend/tests/unit/test_affiliation_aliases.py` (4)
- `backend/tests/unit/test_groq_adapter.py`: espera fija ante 429 por minuto (1)

## 6. Correcciones de expectativas (no son regresiones)

Al pasar de 500 a 1.000 cambian los valores absolutos que dependen del tamaño
de la muestra:

| Caso | Antes (500) | Ahora (1.000) |
|---|---|---|
| A01 CUIDAR | 8 | **14** |
| A02 Antioquia | 28 | **57** |
| A03 GAIA | 7 | **14** |
| A04 INNOVACION ESREY | 6 | **10** |
| D01 “Ana Maria” | 3 homónimos | **4 homónimos** |

N03 (“ingeniería de minas”) se reclasificó: la muestra de 1.000 incluye una hoja
con ese título de formación. La consulta deja de ser una negativa válida y se
sustituyó por “astrobiología”, que sigue verificada como ausente.

## 7. Límites y siguientes pasos

1. **qrels formal sobre 1.000:** las listas de referencia siguen ancladas a la
   base de 500. El índice permite generarlas de forma exhaustiva; falta la
   anotación humana y el κ ≥ 0,70.
2. **Tope de listado:** 60 autores es una decisión de producto. Si el qrels
   espera exhaustividad, debe subirse el tope o paginarse la respuesta.
3. **Conjunto de aceptación B:** 150–200 hojas independientes para la evidencia
   de aceptación; no existe todavía.
4. **RAGAS y usuarios:** pendientes de cuota y de participantes.
5. **Coste de las consultas puntuales:** 10 casos consumen ~20.000 tokens
   (~2.000 por consulta). Bajar `DEFAULT_CONTEXT_CHUNKS` o recortar extractos
   permitiría más validaciones por día sin tocar la calidad.
6. **Reconstrucción del índice:** tras indexar un lote nuevo conviene ejecutar
   `scripts/build_evidence_index.py` una vez; la ingesta ya lo actualiza, pero
   una reconstrucción garantiza que no queden fragmentos fuera.

## 8. Dónde está cada cosa

- Índice: `backend/app/infrastructure/search/sqlite_evidence_index.py`
- Extracción de frases: `backend/app/application/services/theme_terms.py`
- Orquestación: `backend/app/application/use_cases/chat_use_case.py`
- Cortocircuito: `backend/app/application/services/retrieval_service.py`
- Construcción: `scripts/build_evidence_index.py`
- Configuración: `EVIDENCE_INDEX_PATH` (opcional) en `.env.example`
- Datos: `data/processed/evidence_cvlac_real_1000.sqlite`
- Resultados crudos: `data/processed/validation_20261126_batch2.json`,
  `data/processed/validation_20261126_final.json`

---

## 9. Actualización 2026-11-28

### 9.1 Segunda clave de Groq con relevo automático

Se añadió `GROQ_API_KEY2`. El adaptador de Groq mantiene un anillo de claves:

- si una clave agota su **cupo diario** (`tokens per day`), se bloquea según la
  pista del proveedor ("try again in Xm Ys", entre 1 y 60 minutos) y la misma
  petición se reintenta con la siguiente clave, sin consumir intentos;
- al liberarse el bloqueo se vuelve a la clave principal;
- un 429 **por minuto** no cambia de clave: se reintenta con espera fija;
- si todas las claves están agotadas, la API responde 429 con `Retry-After`
  calculado con el tiempo restante del bloqueo más corto;
- el relevo es transparente para el usuario y no altera la respuesta.

Las dos claves pertenecen a **organizaciones distintas** (verificado con el
identificador que devuelve el proveedor en el 429), así que sus cupos son
independientes: 200.000 tokens/día y 8.000/minuto por clave.

`GROQ_KEY_STRATEGY` elige cómo usarlas:

- `failover` (por defecto): la principal hasta agotarla.
- `balance` (activo en este repositorio): reparte las peticiones entre las
  disponibles y suma los límites por minuto.

Pruebas nuevas en `tests/unit/test_groq_failover.py` (8): relevo, reutilización
de la alternativa, regreso a la principal al vencer el bloqueo, todas agotadas,
429 por minuto sin relevo, lectura de la pista, reparto round-robin y paso de la
clave por la fábrica.

### 9.2 Validación en ventana estable (cupo renovado)

La corrida funcional completa se repitió espaciando 25 s las consultas
generativas para no agotar el cupo por minuto:

| Métrica | Resultado |
|---|---|
| Casos | **45/45** |
| Consultas con 0 tokens | **34/45** |
| Tokens totales | **25.068** |
| Latencia media | 0,62 s |
| Latencia P95 (no streaming) | **2,58 s** (máx. 4,97 s) |
| TTFT P95 (streaming) | **1,02 s** (media 0,85 s) |
| Latencia total P95 (streaming) | **4,64 s** (máx. 4,64 s) |

Con esto se cumple V-P01 (TTFT P95 ≤ 2,5 s), V-P02 (P95 ≤ 10 s) y también los
SHOULD (≤ 1,5 s y ≤ 8 s). Los picos de 12–40 s observados el 27-11 eran
encolamiento del proveedor por ráfagas, no latencia del sistema.

Casos que habían quedado pendientes: **P08, P09 y D02 pasan**. P08 mostró
variación de redacción entre muestras (a 0,5 de temperatura a veces omite una
de las titulaciones); la corrida formal lo dio por bueno y la variación queda
como punto a cuantificar en V-O04.

### 9.3 Concurrencia (V-P04)

Cinco usuarios simultáneos, tres tandas de cinco consultas:

| Bloque | Estrategia | P50 | P95 | Errores |
|---|---|---:|---:|---:|
| Deterministas | balance | 0,08–0,39 s | 0,49–0,54 s | 0 |
| Generativas | failover | 5,71 s | 25,67 s | 0 |
| Generativas | balance | 4,28 s | **11,62 s** | 0 |

Con `balance` se cumple V-P04 (≤ 15 s y ≤ 2 % de error). Con `failover` la
segunda clave queda ociosa durante la ráfaga y el cupo por minuto de una sola
clave obliga a esperar. El total de consultas por día no cambia: es la suma de
los cupos de ambas claves.

### 9.4 Estado de los MUST de rendimiento

| MUST | Umbral | Medido | Estado |
|---|---|---|---|
| V-P01 TTFT P95 | ≤ 2,5 s | 1,02 s | Cumple |
| V-P02 Latencia total P95 | ≤ 10 s | 4,64 s | Cumple |
| V-P04 Concurrencia (5 usuarios) | ≤ 15 s; ≤ 2 % | 11,62 s; 0 % | Cumple (balance) |
| V-P05 RAM backend / stack | ≤ 2,5 / 6 GB | 0,79 / 1,26 GB | Cumple |
| V-P06 Arranque | ≤ 90 s | ~40 s | Cumple |
| V-P08 Prompt P95 / deterministas | ≤ 6.000 / 0 | ~4.800 / 0 | Cumple |
| V-P07 Ingesta | ≥ 1,5 frag/s | 2,38 (ver §10) | Cumple |

Siguen sin medir V-P03 (tasa de error en operación normal), V-R (qrels y
métricas IR), V-G (RAGAS), V-U (usuarios) y V-O04 (reproducibilidad entre
corridas).

---

## 10. Actualización 2026-12-01

### 10.1 Ingesta: V-P07 corregido

Se midió el cuello de botella con textos reales del corpus (1.129 caracteres de
media) dentro del contenedor:

| Configuración | Fragmentos/s |
|---|---:|
| Lote 32, 4 hilos (valores por defecto) | 1,82 |
| Lote 16, 4 hilos | 1,84 |
| Lote 8, 8 hilos | **2,83** |
| Lote 16, 8 hilos | 2,58 |
| Lote 32, 8 hilos | 2,21 |

Se añadieron `EMBEDDING_BATCH_SIZE` (8) y `EMBEDDING_NUM_THREADS` (8), y el
`Indexer` ahora informa la tasa real al terminar.

Prueba de extremo a extremo con 30 hojas representativas (0,81 M caracteres,
media 27.040, mediana 11.068), indexadas en una colección temporal:

| Métrica | Resultado |
|---|---|
| Fragmentos indexados | 679 |
| Tiempo total | 285,8 s |
| **Tasa** | **2,38 frag/s** (mínimo 1,5) |
| Duplicados | 0 |
| Reindexados | 0 |

La colección temporal se eliminó al terminar. El corpus completo (17.030 hojas,
~340.000 fragmentos) bajaría de ~3 semanas a ~1,6 días en este equipo, y a
minutos con GPU.

### 10.2 Reproducibilidad (V-O04): temperatura 0,2

Se repitieron tres consultas generativas tres veces con temperatura 0,5 y 0,2:

| Caso | Estabilidad de hechos (0,5) | Estabilidad (0,2) | Jaccard (0,5 → 0,2) |
|---|---:|---:|---:|
| P08 formación | 0,67 | **1,00** | 0,88 → **1,00** |
| P03 proyectos | 1,00 | 1,00 | 0,55 → 0,58 |
| P05 formación complementaria | 1,00 | 1,00 | 0,44 → **0,75** |

Con 0,2 todos los hechos esperados aparecen en las tres repeticiones y las
respuestas cortas son idénticas. Se fijó `LLM_TEMPERATURE_GENERATION=0.2`.

### 10.3 Batería final con la configuración definitiva

| Métrica | Resultado |
|---|---|
| Casos | **45/45** |
| Consultas con 0 tokens | **34/45** |
| Tokens totales | 25.221 |
| Latencia media | 0,74 s |
| Latencia P95 | **3,87 s** (máx. 4,62 s) |

### 10.4 Preparación de la prueba con usuarios

Se añadió `docs/PROTOCOLO_PRUEBA_USUARIOS.md`: 20 participantes, consentimiento
y privacidad, 10 tareas con criterio de éxito, SUS, SEQ, confianza, verificación
de fuentes, registro de datos y plan de análisis con los umbrales del
`PLAN_VALIDACION`. Las plantillas de captura están en
`docs/plantillas/sesiones.csv` y `docs/plantillas/sus.csv`.

Con esto quedan cubiertos los MUST de rendimiento medidos (V-P01, P02, P04–P08)
y la operación (V-O01, O03); V-O02 se cumple con la salvedad de las 5 pruebas
omitidas por diseño y V-O04 sigue siendo parcial (estabilidad de hechos, no
diferencia de métricas entre corridas). La aceptación depende de las métricas
con usuarios (V-U), recuperación/generación (V-R, V-G) y del conjunto B.

### 10.5 Ensayo del protocolo con usuarios

Se ejecutaron las 10 tareas del protocolo contra el sistema desplegado antes de
la primera sesión real:

| Tarea | Resultado | Tokens | Fuentes |
|---|---|---:|---:|
| T1 formación académica | OK | 650 | 1 |
| T2 tema (salud pública) | OK | 0 | 60 |
| T3 relacional (Boyacá + educación) | OK | 0 | 14 |
| T4 comparación de artículos | OK | 0 | 2 |
| T5 conteo de libros | OK | 0 | 1 |
| T6 integrantes de GAIA | OK | 0 | 14 |
| T7 enlace CvLAC | OK | 0 | 1 |
| T8 negativa (computación cuántica) | OK | 0 | 0 |
| T9 multi-turno | OK | 0 | — |
| T10 verificación de cita | OK (28/28 fuentes válidas) | 0 | 28 |

Nueve de las diez tareas se resuelven sin consumir tokens. La sesión completa
de un participante cuesta del orden de 1.000–2.000 tokens, así que 20 sesiones
caben holgadamente en el cupo diario.

---

## 11. Correcciones de la auditoría (2026-12-01)

### 11.1 Defectos corregidos

| Defecto | Corrección |
|---|---|
| Contexto de generación en un singleton: dos peticiones concurrentes podían intercambiar sus fuentes (S1) | `GenerationService` ya no guarda estado; `generate` devuelve `GenerationResult` y `generate_stream` un `GenerationStream` con su propio contexto. El puerto del LLM devuelve `LLMResponse`/`LLMStream` con el consumo de esa llamada. |
| Consumo de tokens compartido entre peticiones | Se eliminó `_last_usage` de Groq y Gemini; el `usage` viaja en el resultado de cada llamada. |
| Selección de clave compartida en Groq | Cada reintento captura su cliente en una variable local; el bloqueo por cupo se atribuye a la clave que realmente falló. |
| `enforce_verified_counts` aceptaba subcadenas (31 dentro de 314; 1 dentro de 11) | Comprobación con límites de número (`(?<!\\d)31(?!\\d)`). |
| Los resúmenes no pasaban por la verificación de cifras | Se parsean las líneas de `summary_facts` y se corrige el resumen con los totales oficiales. |
| Un fallo del LLM a mitad del streaming dejaba el SSE sin evento final | Se captura la excepción y se emite `done` con `sufficient=false`; la respuesta insuficiente se canonicaliza. |
| Sin límites de entrada ni de sesiones | `message` 1–2.000 caracteres, `session_id` ≤ 64 con caracteres seguros, tope de 500 sesiones con expulsión LRU. |
| Defaults distintos de la configuración validada | Temperatura 0,2, 8 hilos de embeddings, `balance`; compose y `.env.example` apuntan a la muestra de 1.000. |
| Índice de evidencia con conexiones persistentes y sin recarga | Conexión de solo lectura por consulta (ve una reconstrucción sin reiniciar) y el `Indexer` no falla si el volumen es de solo lectura. |
| Índice de 42 MB no ignorado por Git | `data/processed/*.sqlite` y sus archivos WAL/SHM añadidos a `.gitignore`. |

### 11.2 Verificación

| Comprobación | Resultado |
|---|---|
| `pytest` | **275 passed, 5 skipped** |
| `ruff` / `mypy` | Sin errores |
| Cobertura `domain`+`application` | 91 % |
| Concurrencia real (2 consultas generativas simultáneas) | Cada respuesta devolvió las fuentes de su propio investigador (Elena/Olena) |
| Límites de entrada | Mensaje vacío, mensaje de 2.001 caracteres y `session_id` con `<script>` → 422 |
| Rutas deterministas | Conteo de 11 libros, listado de 60 investigadores, negativa y enlace siguen en 0 tokens |

### 11.3 Lo que sigue pendiente

Corregir estos defectos no sustituye la evidencia de aceptación: siguen
pendientes el conjunto B (150–200 hojas), los qrels con κ ≥ 0,70, RAGAS, las
métricas IR sobre el corpus real, la prueba con usuarios y el commit/tag del
estado validado. La batería funcional y las herramientas de comprobación ya
están en el repositorio: `scripts/validate_functional.py`,
`scripts/check_links.py`, `scripts/load_test.py` y el flujo de CI en
`.github/workflows/ci.yml`. El `M01` del JSON histórico era un marcador sin
respuestas; la nueva batería guarda las dos respuestas del multi-turno y sus
métricas. Hasta que se ejecute la aceptación sobre B, el
veredicto de `PLAN_VALIDACION` §11.3 sigue siendo **no aprobado para entrega**,
aunque el sistema ya es apto para iniciar las sesiones con usuarios.

---

**Fin del informe.**

