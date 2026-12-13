# Plan de Validación y Métricas del Producto Final

> **Versión:** 2.0 | **Fecha:** 2026-11-25 | **Estado:** plan de aceptación para el producto final
> **Reemplaza:** versión 1.0 (2026-10-18), centrada en el corpus sintético de 50 investigadores.
> **Corpus de referencia actual:** muestra real de 500 hojas CvLAC (`cvlac_real_500`, 8.577 fragmentos).
> **Alcance:** validación técnica, de rendimiento, funcional y con usuarios del sistema RAG CvLAC.
>
> Este documento define **cómo** se verificará el cumplimiento y **qué** se medirá. No contiene los resultados definitivos: estos se registrarán en `INFORME_RESULTADOS.md`, con las tablas, intervalos de confianza y evidencias que aquí se especifican.

---

## Contenido

0. Resumen ejecutivo
1. Objetivo y alcance
2. Marco de referencia y fundamento
3. Dimensiones y modelo de calidad
4. Corpus y conjuntos de evaluación
5. Conjunto de consultas y verdad de referencia
6. Métricas
7. Verdad de referencia (*ground truth*)
8. Matriz de cumplimiento por historia de usuario
9. Instrumentación y herramientas
10. Protocolo experimental
11. Criterios de éxito y umbrales mínimos
12. Resultados esperados y su lectura
13. Riesgos, limitaciones y validez
14. Entregables, roles y cronograma
15. Referencias
16. Apéndices

---

## 0. Resumen ejecutivo

El producto se considerará **apto para entrega** cuando supere seis compuertas de calidad, evaluadas por separado y con evidencia reproducible:

| Compuerta | Pregunta que responde | Evidencia principal |
|---|---|---|
| **G1. Recuperación** | ¿Encuentra los fragmentos y autores correctos? | `nDCG@10`, `Recall@10`, `MRR@10`, `Precision@5`, recall de autores |
| **G2. Generación** | ¿Responde con fidelidad, pertinencia y corrección? | `Faithfulness`, `Answer Relevancy`, `Answer Correctness`, hechos clave |
| **G3. Comportamiento funcional** | ¿Cumple las reglas del producto? | rechazo negativo, conteos, afiliaciones, nombres, citas, enlaces |
| **G4. Rendimiento y recursos** | ¿Es rápido y sostenible en el hardware objetivo? | TTFT, latencia P50/P95, concurrencia, CPU, RAM, tokens |
| **G5. Experiencia de usuario** | ¿Los investigadores pueden usarlo y confiar en él? | éxito de tarea, SUS, satisfacción, verificación de fuentes |
| **G6. Operabilidad y reproducibilidad** | ¿Se puede desplegar, repetir y mantener? | Docker, pruebas, lint, tipado, versiones fijadas |

**Regla de corte:** todas las compuertas MUST de §11.1 deben cumplirse, no debe quedar ningún defecto de severidad S1 o S2 (§11.4), y la evaluación debe haberse hecho sobre el conjunto de aceptación independiente, no sobre el conjunto usado para ajustar el sistema.

**Mensaje central:** la validación no se limita a una cifra de calidad. Se exige que el sistema sea **correcto**, **trazable**, **eficiente**, **usable** y **reproducible**. Un resultado excelente en `Faithfulness` no compensa enlaces rotos, conteos incorrectos o una latencia inaceptable.

---

## 1. Objetivo y alcance

### 1.1 Preguntas de validación

El plan debe permitir responder, con datos y no con impresiones:

1. **¿El sistema responde correctamente** las consultas sobre hojas de vida CvLAC y evita inventar información?
2. **¿Recupera y cita la evidencia adecuada**, de modo que el usuario pueda verificar cada afirmación en la hoja de vida original?
3. **¿Es eficiente** en latencia, consumo de recursos y tokens, incluso con el corpus real y consultas concurrentes?
4. **¿Cumple los criterios de aceptación de las diez historias de usuario** (HU-01 a HU-10)?
5. **¿Los investigadores objetivo pueden usarlo**, completar sus tareas y confiar en los resultados?

### 1.2 Alcance por fases

| Fase | Corpus | Propósito | ¿Sirve para el corte final? |
|---|---|---|---|
| **A. Desarrollo y regresión** | Muestra real de 500 (`cvlac_real_500`) | Iterar, detectar regresiones y ajustar el sistema | No: es el conjunto con el que se ajusta |
| **B. Aceptación** | Muestra independiente de 150–200 hojas (+ suplemento de homónimos), nunca usada para ajustar (`cvlac_acceptance`) | Medir el comportamiento final sin sesgo de ajuste | **Sí** |
| **C. Escala** | Corpus completo (17.030 hojas, `cvlac_researchers`) o subconjunto estratificado de 2.000 si el índice completo no está disponible | Verificar que el sistema soporta el volumen real | **Sí, para la compuerta de escala** |

La muestra de 500 es suficiente para trabajar y para la regresión actual, pero **no es aceptable como única evidencia de aceptación**: el sistema se ha ajustado con ella. Por eso el corte final exige un conjunto independiente. Si por restricciones de tiempo no se puede indexar el corpus completo, se documentará como limitación y se usará el subconjunto de 2.000 con una prueba de escala explícita.

### 1.3 Incluido y excluido

| Incluido | Excluido |
|---|---|
| Evaluación automática de recuperación y generación | Comparación controlada contra el buscador nativo de CvLAC (no hay acceso programático ni condiciones justas) |
| Métricas de latencia, concurrencia, CPU, RAM, tokens e indexación | Auditoría legal o de protección de datos personales |
| Cumplimiento funcional de HU-02 a HU-10 | Certificación de accesibilidad WCAG completa |
| Validación con usuarios de HU-01, HU-07 y HU-10 | Estudio longitudinal de adopción en producción |
| Operabilidad del stack Docker y reproducibilidad | SLA comercial o soporte 24/7 |

La comparación contra el buscador tradicional se sustituye por una **línea base documentada** (tiempo de búsqueda manual en la prueba con usuarios) y por la comparación con el estado del arte en métricas RAG. Si en el futuro se consigue acceso al buscador de CvLAC, se añadirá como *baseline* sin cambiar los umbrales.

### 1.4 Principios rectores

1. **Medición multidimensional:** recuperación, generación, comportamiento, rendimiento y experiencia se miden por separado.
2. **Verdad de referencia explícita:** sin *ground truth* no se puede medir corrección; solo fidelidad.
3. **Reproducibilidad:** corpus, índice, modelo, configuración y código congelados y versionados.
4. **No circularidad:** el LLM puede ser juez complementario, nunca la única fuente de verdad.
5. **Trazabilidad:** cada afirmación de la respuesta debe poder rastrearse a una fuente CvLAC.
6. **Transparencia de resultados:** se reportan intervalos de confianza, casos fallidos y limitaciones, no solo promedios.
7. **Corte por compuertas:** un promedio alto no oculta un defecto crítico.

---

## 2. Marco de referencia y fundamento

### 2.1 Métricas de generación: RAGAS

Se adopta el marco **RAGAS** (Es et al., 2023) por ser el estándar en trabajos comparables y porque separa la calidad de la respuesta de la calidad del contexto:

- `Faithfulness`: proporción de afirmaciones de la respuesta que se derivan del contexto recuperado.
- `Answer Relevancy`: grado en que la respuesta atiende la pregunta original.
- `Context Precision`: proporción de fragmentos recuperados que son útiles.
- `Context Recall`: cobertura del contexto frente a la respuesta de referencia.
- `Answer Correctness`: exactitud factual y semántica frente a la referencia.
- `Answer Similarity`: similitud semántica con la respuesta de referencia.

En este proyecto el juez se implementa con el propio proveedor LLM (`backend/evaluation/judge.py`) y se valida contra anotación humana. **No se usa RAGAS como dependencia** para mantener el *stack* reproducible y evitar una caja negra adicional; se replica su lógica y se documenta la equivalencia.

### 2.2 Métricas de recuperación: recuperación de información clásica

Se adoptan las métricas de Manning et al. (2008) y la referencia de MTEB (Muennighoff et al., 2023) para la categoría *Retrieval*:

- `Precision@K`, `Recall@K`, `MRR@K`, `nDCG@K`.
- `K = 5` y `K = 10`; **`K = 10` es el valor principal**, por comparabilidad con MTEB y porque el sistema envía hasta 15 fragmentos al modelo.
- Para consultas abiertas (“¿quién trabaja en X?”), el conjunto de fragmentos relevantes es enorme; la recuperación se mide también **a nivel de autor** (`Author Recall@10`, `Author Precision@10`).
- En esas consultas el sistema responde con un listado determinista desde el índice de evidencia léxica (frase exacta sobre todo el corpus, sin LLM). El listado se ordena por fuerza de la evidencia (producción verificable primero) y tiene un tope de 60 autores (30 con extracto en afiliación + tema). La cobertura se mide sobre la lista devuelta; si el qrels exige exhaustividad, el tope debe subirse o paginarse, y la respuesta ya declara cuántos autores quedaron fuera.

### 2.3 Rendimiento y experiencia: límites perceptivos y usabilidad

- **Nielsen (1993):** 0,1 s para respuesta inmediata; 1 s para mantener el flujo; 10 s como límite de tolerancia. Se usan 2,5 s para TTFT P95 y 10 s para latencia total P95.
- **ISO 9241-11:** eficacia, eficiencia y satisfacción en el uso.
- **SUS (Brooke, 1996):** cuestionario de 10 ítems, escala 0–100; 68 es la referencia de la industria y 70 el mínimo de este proyecto.
- **SEQ (Single Ease Question):** 1–7 para medir la facilidad percibida por tarea.

### 2.4 Trabajos de referencia

| Trabajo | Aporte que se adopta | Diferencia con este proyecto |
|---|---|---|
| **Comyn Rodríguez (2025)**, *Sistema Multiagente basado en RAG para Asistencia en el Manejo de la Diabetes* (UPM) | Uso de RAGAS con *ground truth*; métricas de fidelidad, relevancia, contexto y corrección; discusión honesta de limitaciones | No mide latencia ni recursos; el dominio es médico y el corpus es de 36 PDF; aquí se añaden rendimiento, usuarios y corpus real CvLAC |
| **Sánchez Maya (2026)**, *Sistema RAG para la gestión de documentos en Fintic* (UNAD) | Métricas prácticas de precisión de recuperación, coherencia, relevancia contextual, tiempo de respuesta, throughput, reducción del tiempo de búsqueda y tiempo de indexación; pruebas con usuarios | No usa un *ground truth* formal ni intervalos de confianza; aquí se formalizan las métricas, se añade anotación humana y se separan desarrollo/aceptación |

### 2.5 Decisiones metodológicas

| Decisión | Justificación |
|---|---|
| Métricas automáticas + anotación humana | Evita depender de un único juez y permite defender la validez |
| `nDCG@10` como métrica principal de recuperación | Referencia MTEB y sensible al orden, no solo a la presencia |
| Evaluación por tipo de consulta | Un promedio global puede ocultar fallos en comparativas o negativas |
| Reporte de P50 y P95, no solo media | La media oculta la cola que percibe el usuario |
| Evaluación en conjunto independiente | Evita sobreajuste al conjunto de desarrollo |
| Medición separada del proveedor LLM | La latencia externa no debe confundirse con la del sistema |
| No usar BLEU/ROUGE como métrica principal | Castigan paráfrasis correctas y no miden fidelidad factual |
| No usar solo LLM como juez | Sesgo de autopreferencia; se complementa con humanos |

---

## 3. Dimensiones y modelo de calidad

| Dimensión | Pregunta | Métricas principales | Sección |
|---|---|---|---|
| **D1. Recuperación** | ¿Encuentra la evidencia correcta? | `Precision@K`, `Recall@K`, `MRR@K`, `nDCG@K`, `Author Recall@K`, context precision/recall | 6.1 |
| **D2. Generación** | ¿La respuesta es fiel, pertinente y correcta? | `Faithfulness`, `Answer Relevancy`, `Answer Correctness`, `Answer Similarity`, hechos clave | 6.2 |
| **D3. Rendimiento y recursos** | ¿Cuánto tarda y cuánto consume? | TTFT, latencia P50/P95, throughput, error rate, CPU, RAM, tokens, indexación | 6.3 |
| **D4. Comportamiento funcional** | ¿Cumple las reglas del producto? | rechazo, conteos, afiliaciones, nombres, citas, enlaces, multi-turno, resumen, acrónimos | 6.4 |
| **D5. Experiencia de usuario** | ¿Es usable y confiable para el investigador? | éxito de tarea, tiempo, SEQ, SUS, satisfacción, verificación de fuentes | 6.5 |
| **D6. Operabilidad** | ¿Se despliega y reproduce? | salud Docker, pruebas, cobertura, lint, tipado, versiones, seguridad | 6.6 |

**Correspondencia con ISO/IEC 25010:** D1–D2 cubren adecuación funcional y exactitud; D3, eficiencia de desempeño; D4, fiabilidad y adecuación funcional; D5, usabilidad; D6, mantenibilidad, portabilidad y seguridad. No se pretende certificar la norma, sino usar su vocabulario para que las métricas sean comparables y defendibles.

---

## 4. Corpus y conjuntos de evaluación

### 4.1 Corpus actual de referencia (500)

La muestra se generó con `scripts/sample_corpus.py` de forma estratificada, no por las primeras filas. Propiedades verificadas:

| Propiedad | Valor |
|---|---|
| Investigadores | 500 |
| `cod_rh` únicos | 500 |
| Filas de metadatos (`real_sample_500_metadata.csv`) | 522 (500 nombres; un nombre puede tener varias afiliaciones) |
| Departamentos | 26 |
| Grupos de investigación | 252 |
| Investigadores con más de un departamento | 11 |
| Investigadores con más de un grupo | 22 |
| Nombres que aparecen en más de una fila (misma persona, varios grupos/departamentos) | 22 (máximo 2 filas) |
| Homónimos operativos (nombre normalizado, distinto `cod_rh`) | 0 en la muestra; 10 en todo el corpus (6 exactos) |
| Perfiles pobres (≤ 3 de los 21 campos de contenido no vacíos, sin contar identificación ni URL) | 192 (38,4 %) |
| Caracteres totales | ≈ 9,8 M (incluye URL); ≈ 9,76 M de contenido |
| Media / mediana por hoja | 19.620 / 6.416 caracteres |
| Mínimo / máximo | 121 / 799.621 caracteres |
| Fragmentos indexados | 8.577 |
| Tiempo de indexación | 4.330 s (~72 min, ~2 fragmentos/s en CPU) |
| Colección | `cvlac_real_500` |

Cobertura de secciones (hojas con contenido): identificación 100 %, formación académica 82 %, experiencia profesional 72 %, eventos 61 %, proyectos 54 %, artículos 48 %, formación complementaria 44 %, trabajos dirigidos 39 %, libros 20 %, capítulos 26 %, etc. Esta heterogeneidad es deliberada y debe reflejarse en el conjunto de casos: no se evaluará solo con perfiles ricos.

> **Muestra ampliada (2026-11-26).** Para la fase A se amplió el corpus a
> **1.000 hojas** (`cvlac_real_1000`, 16.700 fragmentos): se conservaron las 500
> anteriores y se añadieron 500 estratificadas. La muestra nueva tiene 26
> departamentos, 315 grupos, 49 multi-afiliación y 369 perfiles pobres. Las
> consultas de este plan siguen ancladas a la base de 500 para no invalidar la
> línea base; los conteos de afiliación se recalculan sobre el corpus vigente.

### 4.2 Conjunto de desarrollo (A)

- **Corpus:** 500 hojas actuales, colección `cvlac_real_500`.
- **Uso:** iteración, depuración, pruebas de regresión y ajuste de umbrales de recuperación.
- **Casos:** 60 casos (§5), con foco en los tipos que se están corrigiendo.
- **Regla:** los resultados de A **no** se usan como evidencia de aceptación final; sirven para detectar regresiones y para comparar versiones.

### 4.3 Conjunto de aceptación (B)

- **Tamaño:** 200 hojas (mínimo 150) muestreadas del resto del corpus, nunca usadas para ajustar prompts, recuperación ni umbrales; más un suplemento dirigido de hasta 20 hojas con los 10 homónimos operativos.
- **Colección:** `cvlac_acceptance` (nueva, independiente).
- **Estratificación:** departamento, tamaño del grupo, terciles de productividad (caracteres o número de registros), nombres parciales ambiguos, perfiles pobres y multi-afiliación.
- **Suplemento dirigido:** los 10 homónimos operativos del corpus (mismo nombre normalizado, distinto `cod_rh`) se añaden como casos de desambiguación, porque su baja frecuencia haría improbable que aparezcan en una muestra aleatoria de 200.
- **Casos:** los mismos 60 casos, instanciados con investigadores de B; el *ground truth* se anota después de congelar el sistema.
- **Control de fuga:** solo el evaluador principal conoce las consultas de aceptación hasta que el sistema esté congelado; el equipo de desarrollo no las usa para ajustar.
- **Costo:** ~3.400–3.700 fragmentos, ~30–40 min de indexación en CPU; viable.

### 4.4 Conjunto de escala (C)

- **Opción ideal:** corpus completo (17.030 hojas) en `cvlac_researchers`, indexado con GPU o por lotes con checkpoint.
- **Opción de contingencia:** subconjunto estratificado de 2.000 hojas (~34.000 fragmentos) si el corpus completo no está disponible.
- **Uso:** prueba operativa, no anotación exhaustiva:
  - 30 consultas de humo (puntuales, generales, afiliación, negativas).
  - 20 casos de calidad con *ground truth* (subconjunto del conjunto de aceptación).
  - Medición de latencia, CPU, RAM, tamaño del índice, tiempo de arranque y estabilidad.
- **Criterio:** el sistema no debe degradarse funcionalmente por el tamaño; las consultas por departamento/grupo deben seguir resolviéndose desde metadatos y las búsquedas vectoriales deben mantener latencia aceptable.

### 4.5 Representatividad

Para que B sea defendible, se compara su distribución con la del corpus completo (o con la base de metadatos completa si el índice aún no está disponible):

| Variable | Prueba | Criterio |
|---|---|---|
| Departamento | Distribución de frecuencias; distancia de variación total (TVD) | TVD ≤ 0,10 |
| Terciles de productividad | TVD | TVD ≤ 0,10 |
| Tamaño de grupo | Comparación de medianas y cuartiles | Diferencia de medianas ≤ 1 integrante |
| Homónimos operativos | Cobertura dirigida | Incluir los 10 pares del corpus en el suplemento de desambiguación; no se exige que estén todos en B |
| Nombres parciales ambiguos | Presencia mínima | ≥ 10 en B |
| Multi-afiliación | Presencia mínima | ≥ 5 personas con más de un departamento o grupo en B |
| Perfiles pobres | Presencia mínima | ≥ 20 % de B |

Un **nombre parcial ambiguo** es una consulta por nombre y apellido (o fragmento) que coincide con más de un `cod_rh`; no requiere que los nombres completos sean idénticos. Los homónimos exactos son un subconjunto pequeño y se cubren con el suplemento dirigido.

Si TVD > 0,10, se recalcula la muestra o se pondera el análisis por estrato; no se acepta una muestra accidental.

### 4.6 Congelación y versionado

Antes de la corrida de aceptación se congela:

- SHA-256 de `real_sample_500.csv`, `real_sample_500_metadata.csv` y del conjunto B.
- Commit de Git y versión de la imagen Docker.
- Snapshot de Qdrant o nombre/versión de la colección.
- `.env` sin secretos y `docker-compose.yml`.
- Versión del modelo de embeddings y del LLM.
- Umbrales de §11 y versión del *ground truth*.

Cualquier cambio posterior invalida la corrida y obliga a repetir la compuerta afectada.

---

## 5. Conjunto de consultas y verdad de referencia

### 5.1 Composición: 60 casos

Se adopta un **núcleo de 40 casos** (regresión obligatoria) y **20 casos extendidos** (cobertura de HU específicas). Todos se ejecutan sobre A y B; la aceptación se decide con B. El registro operativo de las consultas, sus respuestas de referencia y sus listas candidatas de autores está en `docs/CONJUNTO_CONSULTAS_PRUEBA.md`.

| Tipo | N | Qué mide | Ejemplo |
|---|---:|---|---|
| Puntual | 10 | Identificación del investigador y aspecto solicitado (HU-04) | “¿Cuál es la formación académica de [investigador]?” |
| General | 8 | Búsqueda temática y diferenciación de autores (HU-05) | “¿Qué investigadores trabajan en biodiversidad?” |
| Relacional | 6 | Cruce de dos condiciones (HU-06) | “¿Qué investigadores trabajan en educación y tienen proyectos en salud?” |
| Comparativa | 6 | Comparación de varios investigadores (HU-06) | “¿Quién tiene más artículos, X o Y?” |
| Negativa | 6 | Rechazo correcto (HU-04-5): 2 fuera de dominio + 4 sin cobertura | “¿Qué investigadores trabajan en astrofísica?” |
| Conteo | 4 | Exactitud de cifras deterministas | “¿Cuántos proyectos tiene [investigador]?” |
| Afiliación | 4 | Departamento/grupo, listados y filtros (HU-05) | “¿Quiénes integran el grupo CUIDAR?” |
| Desambiguación | 4 | Homónimos y nombres parciales (HU-09) | “¿Quién es Ana Maria?” |
| Multi-turno | 4 | Contexto conversacional (HU-07) | “¿Y cuáles de esos proyectos son de 2023?” |
| Resumen | 3 | Síntesis sin información ajena (HU-08) | “Resume la trayectoria de [investigador]” |
| Acrónimo | 3 | Equivalencia de denominaciones (HU-09) | “¿Qué investigadores de la UNAL trabajan en...?” |
| Fuente/enlace | 2 | Trazabilidad explícita (HU-03, HU-10) | “Dame el enlace de la hoja de vida de [investigador]” |
| **Total** | **60** | | |

**Distribución por dificultad:** 20 fáciles, 30 medias, 10 difíciles. Los casos difíciles incluyen homónimos, perfiles pobres, consultas comparativas con cifras cercanas, negativas con términos que sí aparecen en otros contextos y multi-turno con correferencia.

### 5.2 Criterios de selección de consultas

1. **Cobertura:** cada HU evaluable tiene al menos dos casos.
2. **Realismo:** las consultas se redactan como las haría un investigador, no como plantillas artificiales.
3. **Variedad léxica:** se incluyen sinónimos, nombres parciales, tildes omitidas y siglas.
4. **No ambigüedad no intencional:** si una consulta es ambigua, la ambigüedad debe ser parte del caso (p. ej., homónimos) y tener comportamiento esperado.
5. **Independencia:** cada caso tiene una respuesta de referencia y un conjunto de fuentes esperadas; no se depende de la respuesta del sistema para definirla.
6. **Equilibrio:** no se seleccionan solo investigadores con perfiles ricos; se incluyen perfiles pobres y secciones vacías.
7. **Negativas verificadas:** se comprueba de forma exhaustiva que el término no tiene cobertura en el corpus; se distingue “fuera de dominio” de “tema del dominio pero ausente”.

### 5.3 Esquema de un caso (JSONL)

```json
{
  "id": "CT01",
  "tipo": "conteo",
  "consulta": "¿Cuántos artículos ha publicado Elena Stashenko?",
  "dificultad": "media",
  "split": "aceptacion",
  "autores_objetivo": ["Elena Stashenko"],
  "cod_rh": ["0000000000"],
  "secciones_esperadas": ["articulos"],
  "autores_relevantes": ["Elena Stashenko"],
  "hechos_clave": ["314 artículos registrados"],
  "respuesta_referencia": "314 artículos.",
  "fuentes_esperadas": ["https://scienti.minciencias.gov.co/cvlac/visualizador/generarCurriculoCv.do?cod_rh=..."],
  "motivo_negativa": null,
  "turnos": [],
  "anotadores": ["A1", "A2"],
  "kappa": 1.0,
  "version_corpus": "real_sample_200@sha256:...",
  "version_qrels": "qrels_v1"
}
```

Campos obligatorios: `id`, `tipo`, `consulta`, `dificultad`, `split`, `autores_relevantes`, `hechos_clave`, `respuesta_referencia`, `version_corpus`. Para negativas, `autores_relevantes = []` y `motivo_negativa` indica `fuera_de_dominio` o `sin_cobertura`. Para multi-turno, `turnos` contiene la secuencia y el comportamiento esperado en cada turno.

### 5.4 Anotación y acuerdo entre jueces

Procedimiento:

1. **Generación de candidatos:** para consultas generales/relacionales, se combinan tres fuentes: búsqueda léxica sobre el CSV completo, búsqueda densa y búsqueda híbrida (top-50 cada una). La unión se presenta a los anotadores.
2. **Etiquetado independiente:** dos anotadores marcan, por autor, `relevante` / `no relevante`, la sección de evidencia y los hechos clave. No ven la respuesta del sistema.
3. **Adjudicación:** un tercero resuelve discrepancias; se registra la decisión y el motivo.
4. **Acuerdo:** se calcula **kappa de Cohen** sobre el 100 % de los casos doble-anotados (≥ 30 % del total, y 100 % de negativas y comparativas). Se exige **κ ≥ 0,70** (acuerdo sustancial). Si es menor, se revisa la rúbrica y se re-anota el 20 %.
5. **Verificación de negativas:** búsqueda exhaustiva de los términos en todo el corpus; si aparece un investigador relevante, la negativa se reclasifica como positiva.
6. **Respuesta de referencia:** se redacta con los hechos clave y la fuente; no se copia la respuesta del sistema.

### 5.5 Verdad de referencia por tipo

| Tipo | Cómo se obtiene la referencia | Verificación |
|---|---|---|
| Puntual | Contenido de la sección en el CSV; hechos atómicos | Humano + contraste con fuente |
| Conteo | `RecordCounter` sobre la hoja completa; validado contra el campo original | 100 % de los conteos revisados |
| General | Lista de autores relevantes por tema, obtenida por candidatos + anotación | Dos anotadores |
| Relacional | Intersección de condiciones; lista de autores que cumplen ambas | Dos anotadores + adjudicación |
| Comparativa | Cálculo determinista del ganador y de las cifras | Revisión humana |
| Negativa | Verificación de ausencia; motivo | Búsqueda exhaustiva |
| Afiliación | Índice inverso del CSV de metadatos | Contraste con `investigadores.csv` |
| Desambiguación | Nombres parciales y homónimos con sus enlaces CvLAC | Revisión humana |
| Multi-turno | Guion con turnos y respuestas esperadas | Revisión humana |
| Resumen | Hechos clave que deben aparecer y hechos que no deben inventarse | Dos anotadores |
| Acrónimo | Denominación completa registrada en el corpus | Revisión humana |
| Fuente/enlace | URL y `cod_rh` correctos | Verificación automática + humana |

### 5.6 Controles de calidad del conjunto

- Sin consultas duplicadas ni paráfrasis casi idénticas.
- Cobertura de todos los tipos y de todas las HU evaluables.
- Al menos 20 % de los casos sobre perfiles pobres y 10 % de los casos con nombres ambiguos (parciales o homónimos).
- Cada caso positivo tiene al menos una fuente esperada y un hecho clave.
- Cada negativa tiene motivo y verificación de ausencia.
- El conjunto B no comparte investigadores con A (salvo que se documente como control).
- Hash y versión del conjunto; cambios posteriores se registran como `qrels_v2`, etc.

---

## 6. Métricas

### 6.1 D1 — Recuperación

**Definición de relevancia.** Un fragmento es relevante si pertenece a un autor del conjunto `A_q` y, cuando el caso define secciones esperadas, su sección coincide. Para consultas abiertas, la relevancia se evalúa a nivel de autor: un autor es relevante si tiene al menos un fragmento que responde a la consulta, según el *ground truth*.

| Métrica | Definición | Fórmula | Uso |
|---|---|---|---|
| `Precision@K` | Proporción de fragmentos relevantes entre los K primeros | `card(rel ∩ topK) / K` | Calidad de la parte alta del ranking |
| `Recall@K` | Proporción de fragmentos relevantes recuperados | `card(rel ∩ topK) / card(rel)` | Cobertura de evidencia |
| `MRR@K` | Inverso de la posición del primer relevante | `(1/card(Q)) Σ 1/rank_i` | Rapidez del primer acierto |
| `nDCG@K` | Ganancia descontada por posición | `DCG@K / IDCG@K`, `DCG = Σ rel_i / log2(i+1)` | Métrica principal, sensible al orden |
| `Author Recall@K` | Cobertura de autores relevantes en el top-K | `card(autores(topK) ∩ A_q) / card(A_q)` | Consultas generales/relacionales |
| `Author Precision@K` | Proporción de autores del top-K que son relevantes | `card(autores(topK) ∩ A_q) / card(autores(topK))` | Evitar ruido de autores |
| `Context Precision` | Proporción de fragmentos del contexto que son útiles | `relevantes en contexto / card(contexto)` | Calidad del contexto enviado al LLM |
| `Context Recall` | Cobertura de la referencia por el contexto | `hechos cubiertos / hechos de la referencia` | Cobertura antes de generar |

**Valores de K.** `K = 5` y `K = 10`; el valor principal es 10. Para comparativas y puntuales se reporta también `Recall@5`, porque el sistema envía hasta 15 fragmentos y un acierto fuera del top-10 rara vez influye.

**Agregación.** Se reporta por tipo de consulta y global. No se promedian tipos con distinto tamaño sin ponderar; se usa macro-promedio por tipo y micro-promedio por caso, y se indica cuál se usa en cada tabla.

### 6.2 D2 — Generación

| Métrica | Qué mide | Cómo se calcula | Requiere referencia |
|---|---|---|---|
| `Faithfulness` | Afirmaciones sustentadas por el contexto | `afirmaciones sustentadas / afirmaciones totales` | No |
| `Tasa de alucinación` | Afirmaciones no sustentadas | `1 − Faithfulness` (a nivel de afirmación) | No |
| `Answer Relevancy` | Pertinencia respecto a la pregunta | Puntaje del juez 0–1, validado contra humanos; alternativa RAGAS con preguntas generadas | No |
| `Answer Correctness` | Exactitud factual y semántica | `0,75 × F1 factual + 0,25 × similitud semántica` (RAGAS) o puntaje del juez validado | Sí |
| `Answer Similarity` | Similitud semántica con la referencia | Coseno entre embeddings de respuesta y referencia | Sí |
| `Exactitud de hechos clave` | Hechos atómicos correctos | `hechos correctos / hechos esperados` | Sí |
| `Coherencia` | Respuesta internamente consistente, organizada y sin contradicciones | Rúbrica 1–5 (dos evaluadores) | No |
| `Fidelidad del resumen` | Afirmaciones del resumen sustentadas | `afirmaciones sustentadas / afirmaciones del resumen` | Sí (para resumen) |

**Juez LLM.** El juez recibe pregunta, contexto con autor y sección, respuesta de referencia y respuesta a evaluar; devuelve JSON con tres puntajes 0–1. Se limita el contexto a 20.000 caracteres y se ignoran formato y marcas de cita. Se valida contra anotación humana en ≥ 30 % de los casos; se reporta correlación de Spearman y el acuerdo absoluto. Si el juez y el humano difieren en más de 0,20 en un caso, se revisa manualmente y se registra.

**Sesgo de autopreferencia.** Si el juez y el generador son el mismo modelo, se reporta la limitación y se usa un segundo modelo como contraste cuando la cuota lo permita. La decisión de aceptación no depende solo del juez: los hechos clave y la revisión humana son la salvaguarda.

**Tasa de alucinación objetivo.** Se reporta `1 − Faithfulness` y, además, el porcentaje de respuestas con al menos una afirmación no sustentada. El segundo es más exigente y se usa para el corte: **≤ 5 % de respuestas con alucinación** (V-F16).

### 6.3 D3 — Rendimiento y recursos

#### 6.3.1 Métricas de latencia

| Métrica | Definición | Unidad | Cómo se mide |
|---|---|---|---|
| Latencia de normalización | Tiempo de normalizar y resolver acrónimos | ms | `StageTimer` |
| Latencia de clasificación | Tiempo del analizador determinista | ms | `StageTimer` |
| Latencia de embedding | Tiempo de embeber la consulta | ms | `StageTimer` |
| Latencia de búsqueda | Tiempo de Qdrant (densa + léxica + filtros) | ms | `StageTimer` |
| Latencia de re-ranking | Tiempo de ordenar y seleccionar | ms | `StageTimer` |
| **TTFT** | Tiempo hasta el primer token de la respuesta | ms | `t_primer_token − t_solicitud` |
| Latencia de generación | Tiempo total del LLM | ms | `t_último_token − t_primer_token` |
| **Latencia extremo a extremo** | Tiempo total percibido | ms | `t_último_token − t_solicitud` |
| Percentiles | P50, P95, P99 | ms | Sobre las repeticiones |
| Throughput | Solicitudes exitosas por segundo | req/s | `éxitos / tiempo_total` |
| Tasa de error | Errores / solicitudes | % | Logs de la API |
| Disponibilidad | Health checks exitosos / totales | % | `/health` cada 30 s |
| Arranque en frío | Tiempo hasta `healthy` y primera consulta | s | `docker compose up` + healthcheck |
| Concurrencia | Usuarios simultáneos sin degradación | usuarios | Prueba de carga |
| Tokens de prompt | Tokens de entrada por consulta | tokens | `usage.prompt_tokens` |
| Tokens de salida | Tokens de salida por consulta | tokens | `usage.completion_tokens` |
| Costo por consulta | Tokens × tarifa del proveedor | USD/consulta | Cálculo con tarifa vigente |
| Resolución determinista | Consultas resueltas sin LLM | % | Conteo de casos con 0 tokens |

**Fórmulas:**

- `Throughput = solicitudes_exitosas / segundos_de_la_prueba`
- `Tasa de error = solicitudes_con_error / solicitudes_totales × 100`
- `Disponibilidad = health_checks_ok / health_checks_totales × 100`
- `Resolución determinista = consultas_con_0_tokens / consultas_totales × 100`

**Separación obligatoria.** Se reporta por separado:

1. **Latencia del sistema** (normalización, clasificación, embedding, búsqueda, re-ranking).
2. **Latencia del proveedor** (cola + generación). Si el proveedor tarda 30 s por saturación, no se debe atribuir al backend, pero sí se reporta porque afecta al usuario.
3. **Latencia total**, que es la suma y la que se compara con el umbral de 10 s.

#### 6.3.2 Métricas de recursos

| Métrica | Definición | Unidad | Herramienta |
|---|---|---|---|
| CPU promedio | Uso de CPU del backend durante la prueba | % de 4 vCPU | `docker stats` + `psutil` |
| CPU pico | Máximo sostenido en una ventana de 5 s | % | `docker stats` |
| RAM del backend | RSS del proceso/contenedor | MB | `docker stats` + `psutil` |
| RAM del stack | Suma de Qdrant + backend + frontend | MB | `docker stats` |
| RAM pico en ingesta | Máximo durante indexación | MB | `ResourceMonitor` |
| Disco del índice | Tamaño de la colección/snapshot | MB/GB | Qdrant / sistema de archivos |
| GPU | Uso de GPU (N/A en CPU) | % | `nvidia-smi` si existe |
| Throughput de ingesta | Fragmentos por segundo | frag/s | `Indexer` |
| Reanudación | Fragmentos reindexados tras reanudar | fragmentos | Checkpoint |
| Duplicados | Puntos duplicados en la colección | puntos | Conteo Qdrant |

**Umbral de recursos:** se define sobre el hardware de referencia (§10.1). En otro hardware, se reporta el valor absoluto y la relación con el límite del contenedor; no se comparan porcentajes sin normalizar.

#### 6.3.3 Prueba de concurrencia

- **Herramienta:** script `scripts/load_test.py` (nuevo) con `httpx`/`asyncio` o k6/Locust.
- **Escenarios:** 1, 5 y 10 usuarios concurrentes; 5 minutos por escenario; mezcla de consultas puntuales, generales y deterministas.
- **Dos modos:**
  - **Backend puro:** LLM simulado o rutas deterministas, para medir la capacidad del sistema sin depender de la cuota.
  - **Extremo a extremo:** LLM real, con pocas solicitudes, para medir la degradación por el proveedor.
- **Métricas:** throughput, P50/P95/P99, tasa de error, CPU, RAM.
- **Criterio:** 5 usuarios concurrentes sin errores funcionales y con P95 ≤ 15 s en el modo extremo a extremo; 10 usuarios sin caída en el modo backend puro.

### 6.4 D4 — Comportamiento funcional

| Métrica | Definición | Fórmula / regla |
|---|---|---|
| Tasa de rechazo negativo | Negativas correctamente rechazadas | `rechazos_correctos / negativas` |
| Tasa de falsa respuesta | Negativas respondidas como si hubiera evidencia | `1 − tasa de rechazo` |
| Exactitud de conteos | Conteos que coinciden con el CSV | `conteos_correctos / conteos_evaluados`; exigencia 100 % |
| Exactitud de afiliaciones | Listados de departamento/grupo idénticos al CSV | `listados_correctos / listados_evaluados`; 100 % |
| Exactitud de desambiguación | Casos con el investigador correcto o lista de candidatos | `casos_correctos / casos_ambiguos`; 100 % de no atribución errónea |
| Diferenciación de investigadores | Respuestas que distinguen correctamente a cada autor | `casos_correctos / casos` |
| Precisión de citas | Citas `[n]` que apuntan a una fuente que sustenta la afirmación | `citas_correctas / citas_totales` |
| Cobertura de citas | Afirmaciones que requieren cita y la tienen | `afirmaciones_citadas / afirmaciones_que_lo_requieren` |
| Alineación de fuentes | `[n]` corresponde a `sources[n−1]` | 100 %; cualquier desalineación es defecto |
| Validez de enlaces | URL responde y `cod_rh` coincide | 100 % |
| Resolución multi-turno | Seguimiento resuelto con el contexto previo | `turnos_correctos / turnos_de_seguimiento` |
| Fidelidad de resumen | Afirmaciones del resumen sustentadas | `sustentadas / totales` |
| Resolución de acrónimos | Acrónimo resuelto a la denominación correcta | `aciertos / casos_con_acrónimo` |
| Equivalencia falsa | Acrónimos tratados como equivalentes sin evidencia | `falsas_equivalencias / casos`; objetivo 0 |
| Señal de suficiencia | `sufficient` coincide con la realidad | `aciertos / casos` |
| Tasa de 0 tokens | Consultas resueltas sin LLM | `consultas_sin_llm / total` |

**Reglas de negocio:**

- Un conteo incorrecto es un defecto **S2** aunque la respuesta sea fluida.
- Un enlace roto o una cita desalineada es **S1/S2** según el impacto (HU-03, HU-10).
- Una negativa respondida con información inventada es **S1**.
- Un listado de afiliación con un integrante de más o de menos es **S2**.

### 6.5 D5 — Experiencia de usuario

| Métrica | Instrumento | Escala | Cómo se calcula |
|---|---|---|---|
| Éxito de tarea | Lista de tareas | Sí / parcial / no | `tareas_completadas / tareas_totales` |
| Tiempo por tarea | Cronómetro | segundos | Mediana y P95 |
| Reducción de tiempo | Tiempo manual declarado vs. tiempo con el sistema | % | `(t_manual − t_sistema) / t_manual × 100` |
| Errores por tarea | Observación | conteo | Media |
| Facilidad percibida | SEQ | 1–7 | Media |
| Usabilidad percibida | SUS | 0–100 | Fórmula estándar |
| Satisfacción | Cuestionario 5 puntos | 1–5 | % favorable (4–5) |
| Utilidad percibida | Cuestionario 5 puntos | 1–5 | % favorable |
| Confianza | Cuestionario 5 puntos | 1–5 | % favorable (4–5) |
| Verificación de fuentes | Tarea específica | Sí / no | `usuarios_que_abren_y_verifican / total` |
| Intención de uso | Cuestionario | 1–5 | % favorable |

**Fórmula SUS:** para cada uno de los 10 ítems, se resta 1 a los impares y se resta el valor a 5 en los pares; se suman y se multiplica por 2,5. Rango 0–100.

**Criterio HU-01-3:** al menos el **75 %** de los participantes debe valorar favorablemente la facilidad de uso y la presentación visual.

### 6.6 D6 — Operabilidad

| Métrica | Criterio | Evidencia |
|---|---|---|
| Servicios saludables | Qdrant, backend y frontend `healthy` | `docker compose ps` |
| `/health` a través de nginx | 200 y `{"status":"ok"}` | `curl`/navegador |
| Pruebas backend | 100 % en verde | `pytest` |
| Cobertura | ≥ 80 % en `domain`/`application` | `coverage` |
| Lint y tipado | `ruff` y `mypy` sin errores | CI local |
| Frontend | `lint`, `build`, `test` en verde | npm |
| Reproducibilidad | Misma configuración → métricas dentro de ±0,05 | Repetición |
| Secretos | `.env` no versionado; claves no en logs | Revisión |
| Arranque limpio | `docker compose up -d` desde cero | Acta de instalación |

---

## 7. Verdad de referencia (*ground truth*)

### 7.1 Principios

1. **Origen explícito:** cada caso tiene una fuente, un hecho clave y una respuesta de referencia; no se infiere de la salida del sistema.
2. **Doble anotación:** ≥ 30 % de los casos, y el 100 % de negativas y comparativas, se anotan por dos personas.
3. **Adjudicación:** un tercero resuelve discrepancias; se registra el motivo.
4. **Acuerdo:** κ de Cohen ≥ 0,70; si no, se revisa la rúbrica.
5. **Versión:** los qrels se congelan y se identifican con un hash; cualquier cambio crea una versión nueva.

### 7.2 Construcción por tipo

- **Puntuales y conteos:** se derivan del CSV y del `RecordCounter`; se revisan manualmente contra el campo original.
- **Generales y relacionales:** candidatos por búsqueda léxica + densa + híbrida; anotación de autores y secciones.
- **Comparativas:** cálculo determinista del ganador; revisión de que las cifras sean las oficiales.
- **Negativas:** búsqueda exhaustiva de los términos; se distingue fuera de dominio de sin cobertura.
- **Afiliación:** índice inverso del CSV; contraste con `investigadores.csv`.
- **Desambiguación:** nombres parciales y los 10 homónimos operativos del corpus, con sus enlaces; comportamiento esperado (resolver si es único, listar candidatos si es ambiguo).
- **Multi-turno:** guion de 3 turnos con correferencia; se evalúa el último turno y la coherencia global.
- **Resumen:** lista de hechos que deben aparecer y de hechos que no deben aparecer.
- **Acrónimos:** denominación completa registrada; se prueba la consulta con sigla y con nombre completo.

### 7.3 Papel del LLM como juez

El juez LLM se usa para `Faithfulness`, `Answer Relevancy` y `Answer Correctness`, y como apoyo para `Context Precision/Recall`. Reglas:

- Se ejecuta sobre las respuestas ya generadas y guardadas, no en la misma llamada, para evitar variabilidad y ahorrar cuota.
- Se valida contra anotación humana en ≥ 30 % de los casos; se reporta correlación y error absoluto medio.
- Se documenta el sesgo de autopreferencia si el juez es el mismo modelo que el generador.
- Si el juez falla o devuelve JSON inválido, el caso se marca como “sin juzgar” y se revisa manualmente; no se imputa 0 ni 1.
- La decisión de aceptación no se basa solo en el juez: los hechos clave y la revisión humana pesan en la compuerta.

### 7.4 Intervalos de confianza y decisión

- **Proporciones:** intervalo de Wilson al 95 %.
- **Medias:** bootstrap con 10.000 remuestreos al 95 %.
- **Comparaciones entre versiones:** diferencia de medias con bootstrap; se reporta el intervalo, no solo el valor p.
- **Regla de corte:** el estimador puntual debe alcanzar el umbral y el límite inferior del IC 95 % no debe caer más de 0,05 por debajo. Para métricas de exactitud (conteos, enlaces, alineación), se exige **cero fallos** en el conjunto de aceptación.

---

## 8. Matriz de cumplimiento por historia de usuario

| HU | Criterio evaluable | Métrica | Método | Umbral mínimo | Fase |
|---|---|---|---|---|---|
| HU-01 | Interfaz simple, campo único, sin instrucciones externas | Éxito de tarea + SUS + % favorable | Prueba con usuarios | 85 % éxito; SUS ≥ 70; 75 % favorable | Usuarios |
| HU-01-3 | Satisfacción con facilidad y aspecto visual | % favorable (4–5/5) | Encuesta | ≥ 75 % | Usuarios |
| HU-02-1/2 | Un solo campo; consultas de atributos diversos | Éxito de tarea en tareas 1–4 | Prueba con usuarios | ≥ 85 % | Usuarios |
| HU-02-3 | Respuesta relacionada con la consulta | `Answer Relevancy` | Juez + humano | ≥ 0,80 | Técnica |
| HU-02-4 | Información registrada en la fuente | `Faithfulness` + hechos clave | Juez + humano | ≥ 0,90 | Técnica |
| HU-03-1/2/3/4 | Enlace completo, correcto y funcional | Validez de enlaces + correspondencia `cod_rh` | Verificación automática + humano | 100 % | Técnica |
| HU-04-1/2 | Identificar al investigador y recuperar lo pedido | `Recall@5` + `Author Recall@10` | Recuperación | ≥ 0,85 / 0,80 | Técnica |
| HU-04-3 | Responder sobre el aspecto solicitado | `Answer Correctness` (puntuales) | Juez + hechos clave | ≥ 0,75 | Técnica |
| HU-04-4 | Respetar restricciones y condiciones | Casos con restricción (sección, año, grupo) | Revisión | ≥ 0,85 | Técnica |
| HU-04-5 | Indicar información insuficiente | Tasa de rechazo negativo | Casos negativos | ≥ 0,90 | Técnica |
| HU-05-1/2 | Consulta general con filtros | `Author Recall@10` + `Precision@5` | Recuperación | ≥ 0,80 / 0,70 | Técnica |
| HU-05-3 | Diferenciar investigadores | Cobertura y diferenciación en respuesta | Revisión estructurada | ≥ 0,90 | Técnica |
| HU-06-1/2/3 | Adaptación a pregunta libre y coherencia | `Answer Correctness` + `Answer Relevancy` por tipo | Juez | ≥ 0,75 / 0,80 | Técnica |
| HU-07-1 | Respuestas organizadas y legibles | Rúbrica 1–5 | Revisión | ≥ 4,0 | Técnica/usuarios |
| HU-07-2/3 | Preguntas de seguimiento correctas | Resolución multi-turno | Casos multi-turno | ≥ 0,85 | Técnica |
| HU-07-4 | Memoria de al menos 5 turnos | Prueba de ventana conversacional | Caso específico | 5 turnos conservados | Técnica |
| HU-08-1/2 | Resumen sin información ajena | Fidelidad de resumen + hechos clave | Juez + humano | ≥ 0,90 | Técnica |
| HU-08-3 | Resumen adaptado a la solicitud | Rúbrica de adecuación | Revisión | ≥ 4,0/5 | Usuarios |
| HU-09-1/2 | Acrónimos y denominaciones equivalentes | Resolución de acrónimos | Casos con sigla | ≥ 0,85 | Técnica |
| HU-09-3 | No generar falsas equivalencias | Tasa de falsas equivalencias | Revisión | 0 | Técnica |
| HU-09-5 | Evaluar con consultas predefinidas | Cobertura del conjunto | Revisión | 100 % de casos previstos | Técnica |
| HU-10-1/2 | Indicar hojas de vida y asociarlas | Precisión/cobertura de citas | Verificación automática | ≥ 0,95 / 0,90 | Técnica |
| HU-10-3 | Acceso al enlace de la fuente | Validez de enlaces | Verificación + usuario | 100 % | Técnica/usuarios |
| HU-10-4 | Fuentes corresponden a la información usada | Alineación `[n]` ↔ `sources` | Verificación automática | 100 % | Técnica |

---

## 9. Instrumentación y herramientas

### 9.1 Lo que ya existe

- `backend/evaluation/metrics.py`: `Precision@K`, `Recall@K`, `MRR@K`, `nDCG@K`, media y percentil.
- `backend/evaluation/timing.py`: `StageTimer` y `ResourceMonitor` (CPU/RAM con `psutil`).
- `backend/evaluation/judge.py`: juez LLM para `faithfulness`, `answer_relevancy`, `answer_correctness`.
- `backend/evaluation/runner.py`: corrida de casos, instrumentación no invasiva y salida CSV.
- `scripts/evaluate.py`: CLI de evaluación.
- `ChatResponse.usage`: tokens de prompt y salida; evento `done` del streaming.
- Qdrant: facetas para autores y filtros nativos por departamento/grupo.
- Docker: stack con healthchecks y volúmenes persistentes.

### 9.2 Brechas de instrumentación y trabajo requerido

| Necesidad | Estado actual | Trabajo requerido |
|---|---|---|
| Casos sobre corpus real | El runner genera el corpus sintético con `build_researchers` | Añadir `--cases <jsonl>`, `--corpus real`, `--metadata`; saltar la generación sintética |
| qrels de autor/sección | `EvalCase` ya tiene `relevant_authors` y `expected_sections` | Extender el esquema con `hechos_clave`, `fuentes_esperadas`, `turnos`, `split` |
| Métricas de contexto | No implementadas | Añadir `Context Precision/Recall` al juez o a un evaluador separado |
| Métricas de citas | Solo `urls_valid` | Añadir parser de `[n]`, precisión/cobertura y alineación con `sources` |
| Verificación de enlaces | Implementado: `scripts/check_links.py` (HTTP + `cod_rh`) | Ejecutarlo sobre el conjunto B completo |
| Concurrencia | Implementado: `scripts/load_test.py` | Ejecutarlo con 5 usuarios en la ventana de aceptación |
| Tokens por caso | No se guardan en el CSV | Añadir columnas `prompt_tokens`, `completion_tokens`, `llm_calls` |
| Repeticiones | Una por caso | Añadir `--repetitions` y guardar cada corrida |
| Análisis estadístico | Cálculo manual | Añadir `scripts/analyze_results.py` (Wilson, bootstrap, kappa) |
| Informe | No hay plantilla | Crear `docs/INFORME_RESULTADOS.md` a partir del apéndice C |

### 9.3 Comandos previstos

```bash
# Evaluación de recuperación (sin LLM, sin cuota)
PYTHONPATH=backend python scripts/evaluate.py \
  --cases data/eval/cases_acceptance.jsonl \
  --collection cvlac_acceptance \
  --metadata data/processed/acceptance_metadata.csv \
  --retrieval-only \
  --output data/eval/runs/acceptance_retrieval.csv

# Evaluación extremo a extremo (genera respuestas y las guarda)
PYTHONPATH=backend python scripts/evaluate.py \
  --cases data/eval/cases_acceptance.jsonl \
  --collection cvlac_acceptance \
  --provider groq --delay 35 \
  --output data/eval/runs/acceptance_answers.csv

# Juez sobre las respuestas guardadas (no vuelve a generar)
PYTHONPATH=backend python scripts/evaluate.py \
  --cases data/eval/cases_acceptance.jsonl \
  --judge-only --input data/eval/runs/acceptance_answers.csv \
  --output data/eval/runs/acceptance_judged.csv

# Enlaces y citas
python scripts/check_links.py --cases data/eval/cases_acceptance.jsonl \
  --answers data/eval/runs/acceptance_answers.csv

# Carga y recursos
python scripts/load_test.py --url http://localhost:8081/api/chat \
  --users 5 --requests 100 --mode deterministic \
  --output data/eval/runs/load_5u.json

# Análisis
python scripts/analyze_results.py \
  --retrieval data/eval/runs/acceptance_retrieval.csv \
  --answers data/eval/runs/acceptance_judged.csv \
  --output data/eval/runs/summary.json
```

### 9.4 Artefactos y trazabilidad

| Artefacto | Contenido | Ubicación |
|---|---|---|
| Casos | JSONL con consultas, qrels y hechos clave | `data/eval/cases_*.jsonl` |
| qrels | Autores/secciones relevantes y versión | `data/eval/qrels_*.json` |
| Respuestas | Respuesta, fuentes, contexto, tokens, tiempos | `data/eval/runs/<fecha>/answers.csv` |
| Juez | Puntajes por caso y validación humana | `data/eval/runs/<fecha>/judged.csv` |
| Recursos | CPU, RAM, latencia, concurrencia | `data/eval/runs/<fecha>/resources.json` |
| Enlaces | Resultado de cada URL y `cod_rh` | `data/eval/runs/<fecha>/links.csv` |
| Resumen | Métricas, IC, conteos, veredicto | `data/eval/runs/<fecha>/summary.json` |
| Informe | Tablas, gráficos y conclusiones | `docs/INFORME_RESULTADOS.md` |

Cada fila de resultado debe incluir: `case_id`, `tipo`, `split`, `query`, `answer`, `sources`, `retrieved_ids`, `metrics`, `prompt_tokens`, `completion_tokens`, `llm_calls`, `ttft_ms`, `total_ms`, `error`, `model`, `commit`, `collection`, `timestamp`.

---

## 10. Protocolo experimental

### 10.1 Entorno y condiciones fijas

| Elemento | Valor de referencia |
|---|---|
| Hardware | Intel Core i5-8265U, 4 núcleos / 8 hilos, 24 GB RAM, SSD; sin GPU |
| Sistema | Windows 11 + Docker Desktop (WSL2) |
| Backend | Python 3.12, FastAPI, CPU |
| Embeddings | `intfloat/multilingual-e5-base`, CPU |
| LLM | Groq, `openai/gpt-oss-120b` (fijado en `.env`) |
| Qdrant | Versión fijada en `docker-compose.yml` |
| Frontend | React 19 + Vite, Node 22 LTS |
| `top_k_retrieval` / `top_k_final` | 20 / 15 |
| `chunk_size` | 1.500 caracteres |
| `max_context_tokens` | 4.000 |
| `max_output_tokens` | 2.200 |
| Temperatura de generación | 0,5 |
| Temperatura de clasificación | 0,0 (no se usa LLM para clasificar) |
| Colección de desarrollo | `cvlac_real_500` |
| Colección de aceptación | `cvlac_acceptance` |
| Fecha y operador | Se registran en cada corrida |

Si cambia cualquiera de estos valores, se registra como una nueva configuración y no se mezclan resultados.

### 10.2 Protocolo técnico

| Fase | Actividad | Salida |
|---|---|---|
| 0. Congelación | Hash del corpus, commit, snapshot, configuración | Acta de congelación |
| 1. Recuperación | Evaluar 60 casos sin LLM; calcular métricas IR y de autor | `retrieval.csv` |
| 2. Generación | Ejecutar 60 casos con LLM; guardar respuestas y tokens | `answers.csv` |
| 3. Juez | Evaluar respuestas guardadas; validar contra humanos | `judged.csv` |
| 4. Rendimiento | TTFT, latencia, concurrencia, CPU/RAM, arranque | `resources.json` |
| 5. Funcional | Enlaces, citas, conteos, afiliaciones, negativas | `functional.csv` |
| 6. Análisis | IC, kappa, comparación con umbrales, veredicto | `summary.json` |

**Orden:** primero recuperación (barata y sin cuota), luego generación, después juez, al final rendimiento y usuarios. Así se detectan problemas de recuperación antes de gastar tokens.

### 10.3 Repeticiones y muestreo

| Medición | Casos | Repeticiones | Justificación |
|---|---:|---:|---|
| Recuperación | 60 | 1 | Determinista salvo el índice |
| Generación | 60 | 1 (20 % × 2) | La temperatura introduce varianza; se estima en un subconjunto |
| Juez | Respuestas guardadas | 1 | Se ejecuta sobre las mismas respuestas |
| Latencia | 20 representativos | 3 | Se reporta P50/P95 |
| Concurrencia | 1, 5, 10 usuarios | 1 por escenario | 5 min cada uno |
| Usuarios | 20 participantes | 1 sesión | Pilot con 3–5 antes |
| Indexación | 1 | 2 (con reanudación) | Verifica idempotencia |

**Calentamiento:** se descartan las primeras 3 consultas para cargar el modelo de embeddings y estabilizar el proveedor. El arranque en frío se mide aparte.

### 10.4 Protocolo de rendimiento

1. **Línea base en reposo:** CPU y RAM del stack sin consultas durante 2 minutos.
2. **Arranque en frío:** `docker compose down` + `up -d`; medir hasta `healthy` y primera consulta.
3. **Latencia individual:** 20 consultas × 3 repeticiones; registrar cada etapa y tokens.
4. **Concurrencia backend:** 1, 5 y 10 usuarios con LLM simulado o rutas deterministas; 5 minutos.
5. **Concurrencia extremo a extremo:** 5 usuarios con LLM real; 20–30 solicitudes; medir degradación.
6. **Recursos:** muestrear `docker stats` cada segundo y `psutil` en el backend; reportar promedio, P95 y pico.
7. **Ingesta:** indexar un lote con checkpoint; interrumpir y reanudar; verificar 0 duplicados.
8. **Repetición:** si el proveedor está inestable, repetir en una ventana estable y reportar ambas.

### 10.5 Protocolo con usuarios

#### Participantes

- **Muestra:** 20 participantes (mínimo 15): 12 investigadores de distintas etapas, 4 gestores de investigación y 4 estudiantes de posgrado que usan CvLAC.
- **Piloto:** 3–5 participantes adicionales para depurar tareas, textos y errores; no se incluyen en el análisis principal.
- **Criterios de inclusión:** haber usado CvLAC al menos una vez en los últimos 12 meses; firmar consentimiento; no pertenecer al equipo del proyecto.
- **Reclutamiento:** invitación institucional; muestra de conveniencia documentada; se reportan edad, rol, experiencia con CvLAC y familiaridad con IA.

#### Sesión (60–70 min)

1. **Bienvenida y consentimiento** (5 min): objetivo, datos, grabación opcional, derecho a retirarse.
2. **Perfil** (5 min): rol, experiencia, expectativas.
3. **Tareas** (30–35 min): 10 tareas, orden aleatorizado, pensamiento en voz alta; el moderador no ayuda salvo para desbloquear.
4. **Cuestionarios** (10 min): SEQ por tarea, SUS, satisfacción, confianza, intención de uso.
5. **Entrevista semiestructurada** (10 min): qué funcionó, qué no, qué cambiaría, confianza en las fuentes.

#### Tareas

| # | Tarea | HU | Métrica |
|---|---|---|---|
| 1 | Buscar la formación académica de un investigador | HU-02, HU-04 | Éxito, tiempo, SEQ |
| 2 | Contar los artículos de un investigador | HU-04 | Exactitud, tiempo |
| 3 | Encontrar investigadores de un tema | HU-05 | Cobertura, tiempo |
| 4 | Comparar dos investigadores | HU-06 | Corrección, tiempo |
| 5 | Pedir una pregunta de seguimiento | HU-07 | Éxito |
| 6 | Pedir un resumen de una hoja | HU-08 | Fidelidad percibida |
| 7 | Consultar un grupo o departamento | HU-05 | Exactitud, 0 tokens |
| 8 | Abrir y verificar la fuente de una respuesta | HU-03, HU-10 | Verificación |
| 9 | Hacer una pregunta sin cobertura | HU-04-5 | Rechazo correcto |
| 10 | Consultar un nombre ambiguo | HU-09 | Candidatos, no atribución errónea |

#### Instrumentos

- **SUS:** 10 ítems, escala 1–5 (apéndice B).
- **Satisfacción:** 8 ítems (facilidad, claridad, rapidez, confianza, fuentes, utilidad, aspecto, recomendación).
- **SEQ:** “¿Qué tan fácil fue completar esta tarea?” 1–7.
- **Entrevista:** guion semiestructurado; análisis temático.
- **Registro:** éxito (sí/parcial/no), tiempo, errores, ayudas del moderador, fuentes abiertas.

#### Ética

- Consentimiento informado por escrito; participación voluntaria; derecho a retirarse sin consecuencias.
- Datos anonimizados; las grabaciones se almacenan cifradas y se eliminan al finalizar el análisis.
- Solo se usan datos públicos de CvLAC; no se solicitan datos personales sensibles.
- Se explica que el sistema es un prototipo y que puede cometer errores.

### 10.6 Análisis

- **Descriptivo:** medias, medianas, P50/P95, proporciones, IC 95 %.
- **Comparaciones:** bootstrap para diferencias; no se usa solo el valor p.
- **Acuerdo:** kappa de Cohen; interpretación de Landis y Koch.
- **Cualitativo:** análisis temático de la entrevista; se reportan categorías y citas anonimizadas.
- **Segmentación:** por tipo de consulta, tipo de usuario y perfil (rico/pobre, homónimo).
- **Sensibilidad:** se repite el análisis excluyendo casos difíciles para ver si el veredicto cambia; se reporta.
- **Reproducibilidad:** scripts y datos crudos versionados; el informe incluye los comandos.

### 10.7 Cuota del proveedor

- **Groq gratuito:** límite por minuto y por día. Un 429 por minuto se reintenta con `Retry-After`; el límite diario (TPD) no se reintenta y se reporta como corrida incompleta.
- **Estrategia:** recuperación sin LLM primero; generación por lotes con `--delay`; juez sobre respuestas guardadas; no repetir generaciones para el juez.
- **Presupuesto:** 60 casos × 1 generación + 20 % de repeticiones + 60 juicios ≈ 132 llamadas; se reparte en 2–3 días si es necesario.
- **Prueba de carga:** usar LLM simulado o rutas deterministas para no consumir cuota; la prueba extremo a extremo se hace con pocas solicitudes.
- **Registro:** tokens y llamadas por caso; si se agota la cuota, se documenta y se completa en la siguiente ventana.

---

## 11. Criterios de éxito y umbrales mínimos

### 11.1 Requisitos mínimos obligatorios (MUST)

Estos son los **requerimientos mínimos que debe alcanzar el producto final**. Un solo MUST incumplido impide el corte, salvo que se documente una excepción aprobada por el director y se compense con una medida equivalente (no se admite compensar un defecto S1/S2).

| ID | Dimensión | Requisito | Métrica | Umbral mínimo | Evidencia |
|---|---|---|---|---|---|
| V-F01 | Funcional | Cobertura de HU | Criterios con evidencia / criterios evaluables | 100 % | Matriz §8 |
| V-F02 | Generación | Corrección en consultas puntuales | `Answer Correctness` | ≥ 0,75 | Juez + hechos |
| V-F03 | Generación | Anti-alucinación | `Faithfulness` | ≥ 0,90 | Juez + humano |
| V-F04 | Funcional | Rechazo de negativas | Tasa de rechazo | ≥ 0,90 (OOD ≥ 0,95) | Casos negativos |
| V-F05 | Funcional | Citas correctas | Precisión de citas | ≥ 0,95 | Verificación |
| V-F06 | Funcional | Fuentes alineadas | Alineación `[n]` ↔ `sources` | 100 % | Verificación |
| V-F07 | Funcional | Enlaces válidos | Validez + `cod_rh` | 100 % | `check_links` |
| V-F08 | Funcional | Conteos exactos | Exactitud de conteos | 100 % | CSV + `RecordCounter` |
| V-F09 | Funcional | Afiliaciones exactas | Exactitud de listados | 100 % | CSV de metadatos |
| V-F10 | Funcional | Desambiguación | Atribución errónea | 0 % | Casos de nombres ambiguos |
| V-F11 | Funcional | Multi-turno | Resolución de seguimiento | ≥ 0,85 | Casos multi-turno |
| V-F12 | Funcional | Resumen fiel | Fidelidad de resumen | ≥ 0,90 | Juez + humano |
| V-F13 | Funcional | Restricciones y condiciones | Casos con restricción correctos | ≥ 0,85 | Revisión |
| V-F14 | Funcional | Acrónimos y equivalencias | Resolución / falsas equivalencias | ≥ 0,85 / 0 | Casos con sigla |
| V-F15 | Funcional | Legibilidad y coherencia | Rúbrica 1–5 | ≥ 4,0 | Revisión |
| V-F16 | Funcional | Respuestas sin alucinación | % de respuestas con ≥ 1 afirmación no sustentada | ≤ 5 % | Juez + humano |
| V-F17 | Funcional | Cobertura de citas | Afirmaciones citadas / afirmaciones que lo requieren | ≥ 0,90 | Verificación |
| V-F18 | Funcional | Diferenciación de investigadores | Casos correctos | ≥ 0,90 | Revisión |
| V-R01 | Recuperación | Ranking global | `nDCG@10` | ≥ 0,80 | Recuperación |
| V-R02 | Recuperación | Cobertura | `Recall@10` / `Author Recall@10` | ≥ 0,85 / ≥ 0,80 | Recuperación |
| V-R03 | Recuperación | Primer acierto | `MRR@10` | ≥ 0,75 | Recuperación |
| V-R04 | Recuperación | Precisión alta | `Precision@5` | ≥ 0,70 | Recuperación |
| V-R05 | Recuperación | Contexto | `Context Precision` / `Recall` | ≥ 0,80 / ≥ 0,80 | Juez/contexto |
| V-G01 | Generación | Pertinencia | `Answer Relevancy` | ≥ 0,80 | Juez |
| V-G02 | Generación | Corrección global | `Answer Correctness` | ≥ 0,75 | Juez + hechos |
| V-P01 | Rendimiento | Primera respuesta | TTFT P95 | ≤ 2,5 s | Prueba de latencia |
| V-P02 | Rendimiento | Latencia total | P95 extremo a extremo | ≤ 10 s | Prueba de latencia |
| V-P03 | Rendimiento | Estabilidad | Tasa de error | ≤ 1 % | Logs |
| V-P04 | Rendimiento | Concurrencia | 5 usuarios, P95, error | ≤ 15 s; ≤ 2 % | Carga |
| V-P05 | Recursos | Consumo | RAM backend / stack / CPU | ≤ 2,5 GB / ≤ 6 GB / ≤ 70 % | `docker stats` |
| V-P06 | Operación | Arranque | Tiempo hasta `healthy` | ≤ 90 s | Docker |
| V-P07 | Ingesta | Indexación | Throughput, duplicados, reanudación | ≥ 1,5 frag/s; 0; 0 reindexados | `Indexer` |
| V-P08 | Eficiencia | Tokens | Prompt P95 / salida P95 / deterministas | ≤ 6.000 / ≤ 1.200 / 0 tokens | `usage` |
| V-U01 | Usabilidad | Éxito de tarea | Tareas completadas | ≥ 85 % | Prueba con usuarios |
| V-U02 | Usabilidad | SUS | Puntaje SUS | ≥ 70 | Cuestionario |
| V-U03 | Usabilidad | Satisfacción | % favorable facilidad/aspecto | ≥ 75 % | Encuesta |
| V-U04 | Usabilidad | Verificación de fuentes | Usuarios que abren y verifican | ≥ 90 % | Tarea 8 |
| V-U05 | Usabilidad | Confianza | % favorable (4–5/5) | ≥ 75 % | Encuesta |
| V-O01 | Operación | Stack saludable | 3 servicios `healthy`; `/health` | 100 % | Docker |
| V-O02 | Calidad | Pruebas y análisis | pytest, cobertura, ruff, mypy, frontend | 100 %; ≥ 80 %; sin errores | CI local |
| V-O03 | Seguridad | Secretos | `.env` ignorado; claves fuera de logs | 100 % | Revisión |
| V-O04 | Reproducibilidad | Repetición | Diferencia entre corridas | ≤ 0,05 recuperación/funcional; ≤ 0,08 generación | Repetición |

**Nota sobre umbrales.** Los umbrales de recuperación y rendimiento coinciden con la versión 1.0. Los de generación se elevan (de 0,85/0,70 a 0,90/0,75) porque el producto final incorpora conteos deterministas, citas alineadas y un corpus real; la línea base anterior se conserva como referencia histórica, no como meta.

### 11.2 Objetivos de excelencia (SHOULD)

| Métrica | Objetivo | Razón |
|---|---|---|
| `Faithfulness` | ≥ 0,95 | Nivel observado en trabajos comparables y en el subconjunto sintético |
| `Answer Correctness` | ≥ 0,85 | Margen sobre el mínimo |
| `nDCG@10` | ≥ 0,85 | Ranking sólido en la parte alta |
| `Precision@5` | ≥ 0,80 | Contexto más limpio y menos tokens |
| Tasa de rechazo | ≥ 0,95 | Mayor seguridad ante negativas |
| Precisión de citas | ≥ 0,98 | Trazabilidad casi perfecta |
| TTFT P95 | ≤ 1,5 s | Sensación de inmediatez |
| Latencia total P95 | ≤ 8 s | Mejor experiencia |
| RAM backend | ≤ 2 GB | Margen para el host |
| SUS | ≥ 75 | Buena usabilidad |
| Éxito de tarea | ≥ 90 % | Tareas clave sin fricción |
| Confianza | ≥ 85 % | Adopción probable |

Los SHOULD no bloquean el corte, pero se reportan y se incluyen en el plan de mejora.

### 11.3 Reglas de decisión y compuerta de liberación

**Aprobado** si:

1. Todos los MUST de §11.1 se cumplen en el conjunto de aceptación B.
2. No hay defectos S1 ni S2 abiertos.
3. La prueba de escala C no muestra degradación funcional ni errores críticos.
4. El informe incluye IC, casos fallidos y limitaciones.
5. La revisión del director valida el informe y el checklist de §16.4.

**Aprobado con observaciones** si:

- Todos los MUST se cumplen, pero ≤ 2 SHOULD están por debajo del objetivo, con un plan de mejora documentado y fecha de re-medición.
- No se considera “producto final” hasta cerrar las observaciones.

**No aprobado** si:

- Cualquier MUST no se cumple.
- Hay un defecto S1/S2 abierto.
- La evidencia no es reproducible o se midió sobre el conjunto de desarrollo.
- El tamaño o la calidad del conjunto de aceptación no permiten sostener el resultado.

**Regla estadística:** para métricas continuas, se exige que el estimador puntual alcance el umbral y que el límite inferior del IC 95 % no esté más de 0,05 por debajo. Para métricas de exactitud (conteos, enlaces, alineación, afiliaciones), se exige cero fallos en B; un solo fallo obliga a corregir y repetir la compuerta.

### 11.4 Severidad de defectos

| Severidad | Definición | Ejemplos | Efecto en el corte |
|---|---|---|---|
| **S1** | Dato falso, atribución errónea, riesgo de seguridad o pérdida de datos | Inventar un artículo; atribuir la hoja de una persona a otra; enlace a otra hoja; exponer una clave | Bloquea |
| **S2** | Incumplimiento funcional relevante | No rechazar una negativa; conteo incorrecto; afiliación con integrante de más/menos; cita desalineada; P95 > 10 s | Bloquea |
| **S3** | Defecto menor de calidad | Respuesta demasiado larga; formato inconsistente; cita faltante no esencial | No bloquea; se corrige en el plan |
| **S4** | Cosmético | Espaciado, icono, texto secundario | No bloquea |

**Criterio:** 0 S1, 0 S2; S3 ≤ 10 % de los casos; S4 sin límite, pero se registra.

### 11.5 Plan de remediación

| Síntoma | Causa probable | Acción | Re-medición |
|---|---|---|---|
| `nDCG@10` bajo | Re-ranking, embeddings o chunking | Ajustar pesos, probar cross-encoder, revisar chunking | Recuperación |
| `Recall@10` bajo | Filtros demasiado estrictos o índice incompleto | Revisar filtros, sinónimos, cobertura del índice | Recuperación |
| `Faithfulness` bajo | Prompt, contexto irrelevante o citas | Endurecer instrucción, recortar contexto, alinear citas | Generación |
| `Answer Correctness` bajo | Conteos, comparaciones o síntesis | Conteos deterministas, hechos clave, few-shot | Generación |
| Rechazo bajo | Umbral de similitud o dominio | Ajustar umbral, añadir detector de dominio, revisar negativas | Funcional |
| Citas imprecisas | Numeración o fuentes no usadas | Alinear `[n]`, recortar a fuentes citadas, probar | Funcional |
| Latencia alta | Contexto, modelo o proveedor | Reducir `top_k`, acortar contexto, streaming, modelo más rápido | Rendimiento |
| RAM alta | Modelo o lote de ingesta | Reducir lote, liberar memoria, limitar contenedor | Recursos |
| SUS bajo | Interfaz, fuentes o flujo | Rediseñar panel de fuentes, simplificar tareas, onboarding | Usuarios |
| Éxito de tarea bajo | Consultas o UI | Revisar textos, ejemplos, mensajes de error | Usuarios |

---

## 12. Resultados esperados y su lectura

> Esta sección es una **hipótesis de resultado**, no una medición. Se apoya en dos fuentes distintas que no deben confundirse:
>
> - La **batería funcional sobre la muestra real de 500** (conteos, afiliaciones, nombres, citas, negativas) ya verificada en `PLAN_MIGRACION_CORPUS_REAL.md` §12.4.
> - La **evidencia preliminar del arnés sobre el corpus sintético** (subconjunto de 10 casos con Groq, `nDCG@10 = 0,728`), que sirve para comprobar que la mecánica y los umbrales son alcanzables, pero **no mide el corpus real**.
>
> Las métricas de recuperación y generación sobre el corpus real de 500 todavía no se han medido con el conjunto de casos de §5; por eso los rangos siguientes son expectativas a validar, no resultados.

### 12.1 Rangos técnicos esperados

| Métrica | Rango esperado | Base |
|---|---|---|
| `nDCG@10` | 0,78–0,86 | Línea base sintética 0,728; el mínimo 0,80 exige ajustar recuperación |
| `MRR@10` | 0,76–0,86 | Línea base sintética 0,740; el mínimo 0,75 exige ajuste |
| `Author Recall@10` | 0,84–0,95 | Subconjunto sintético 0,844 |
| `Precision@5` | 0,70–0,85 | Objetivo de diseño y corpus controlado |
| `Faithfulness` | 0,92–0,98 | Subconjunto sintético 0,968; el corpus real puede bajar el valor |
| `Answer Relevancy` | 0,90–0,97 | Subconjunto sintético 0,955 |
| `Answer Correctness` | 0,80–0,92 | Subconjunto sintético 0,868; conteos deterministas |
| Rechazo de negativas | 0,90–1,00 | Subconjunto sintético 1,000; en el corpus real hay más ruido léxico |
| Precisión de citas | 0,95–1,00 | Alineación implementada y probada |
| Validez de enlaces | 100 % | URLs CvLAC verificadas |
| Conteos exactos | 100 % | `RecordCounter` validado (314/126) |
| Consultas deterministas | 0,0–0,2 s; 0 tokens | Listados de Antioquia/CUIDAR y nombres |
| TTFT | 1–3 s | Subconjunto sintético 1,28 s medio y 1,93 s P95; el mínimo MUST es 2,5 s P95 |
| Latencia total | P50 2–5 s; P95 7–12 s | Depende del proveedor; el mínimo MUST es 10 s P95 |
| Tokens de prompt | 2.000–5.500 | Medición de la batería sobre la muestra de 500 (5.107 en el conteo de 314) |
| Tokens de salida | 300–900 | Con `gpt-oss-120b` y `reasoning_effort=low` |
| RAM backend | 1,5–2,5 GB | Modelo de embeddings en CPU |
| CPU promedio | 40–70 % | 4 vCPU, consultas individuales |

**Lectura:** si los valores caen en estos rangos, el sistema está en el nivel esperado y probablemente cumple los MUST. La línea base sintética de recuperación (0,728 en `nDCG@10` y 0,740 en `MRR@10`) está por debajo de los mínimos de 0,80 y 0,75: el ajuste de recuperación debe cerrar esa brecha antes de la aceptación, y la corrida sobre 200 hojas independientes es la que decide. Si `nDCG@10` o `Recall@10` quedan por debajo, el problema es de recuperación, no de generación. Si `Faithfulness` es alto pero `Answer Correctness` es bajo, el sistema es fiel a un contexto incompleto o no responde exactamente lo pedido. Si la latencia P95 supera 10 s solo por el proveedor, se reporta como limitación externa y se repite en una ventana estable.

### 12.2 Resultados esperados con usuarios

| Resultado | Expectativa | Interpretación |
|---|---|---|
| Éxito de tarea | 85–95 % | Los usuarios completan la mayoría de tareas sin ayuda |
| Tiempo por tarea específica | ≤ 2 min | La respuesta evita navegar la hoja completa |
| Tiempo por comparación | ≤ 4 min | Los conteos y la síntesis ahorran tiempo |
| SUS | 70–80 | Usabilidad aceptable o buena |
| Satisfacción (facilidad/aspecto) | 75–85 % favorable | Cumple HU-01-3 |
| Verificación de fuentes | 90–100 % | Los usuarios abren y confían en las fuentes |
| Confianza | 75–85 % favorable | La trazabilidad sostiene la confianza |
| Reducción de tiempo percibida | 40–60 % | Frente a la búsqueda manual en CvLAC |
| Intención de uso | 70–85 % | Valor percibido para investigación |

**Lo que se espera observar en la práctica:**

- Los investigadores encuentran formación, proyectos y conteos en **una o dos interacciones**, sin recorrer la hoja completa.
- Las consultas por grupo o departamento se resuelven **instantáneamente** y con la lista exacta, porque no dependen del LLM.
- Los nombres ambiguos no producen respuestas erróneas: el sistema muestra candidatos con enlace.
- Las preguntas sin cobertura se rechazan de forma explícita; los usuarios no reciben una respuesta inventada.
- Las fuentes citadas se abren en la hoja correcta y el usuario puede verificar la afirmación.
- La latencia se percibe aceptable; las consultas deterministas son inmediatas y las generativas dependen del proveedor.

### 12.3 Matriz de interpretación

| Si se observa... | Significa... | Acción |
|---|---|---|
| `Faithfulness` alto y `Correctness` bajo | Fiel a contexto incompleto o respuesta poco precisa | Mejorar recuperación, hechos clave y prompt |
| `Recall` alto y `nDCG` bajo | El fragmento correcto está, pero mal posicionado | Re-ranking y prioridad de sección |
| `Precision` baja y `Recall` alto | Ruido en el contexto | Filtrar por sección, deduplicar, acortar |
| Rechazo bajo en negativas | El sistema responde sin evidencia | Umbral de dominio, cortocircuito, revisar casos |
| Citas imprecisas | Numeración o fuentes no usadas | Alinear `[n]`, recortar fuentes, probar |
| TTFT alto y generación normal | Cola del proveedor | Reportar y repetir; considerar proveedor de pago |
| RAM alta en ingesta | Lote demasiado grande | Reducir lote, checkpoint, streaming |
| SUS bajo pero tareas exitosas | Fricción de interfaz, no de contenido | Rediseñar panel, textos y onboarding |
| Éxito alto y confianza baja | Respuestas correctas pero poco verificables | Mejorar citas y explicación de fuentes |

### 12.4 Qué contendrá el informe final

`INFORME_RESULTADOS.md` incluirá:

1. Ficha de la corrida: commit, corpus, colección, modelo, configuración, fecha.
2. Tabla de métricas por tipo de consulta y global, con IC 95 %.
3. Resultados por HU y veredicto MUST/SHOULD.
4. Análisis de errores: casos fallidos, causa, severidad.
5. Rendimiento: P50/P95/P99, TTFT, throughput, CPU, RAM, tokens, indexación.
6. Resultados de usuarios: éxito, tiempos, SUS, satisfacción, confianza, citas textuales anonimizadas.
7. Comparación con la evidencia preliminar y con los trabajos de referencia.
8. Limitaciones y amenazas a la validez.
9. Checklist de liberación firmado.
10. Anexos: casos, qrels, comandos, logs.

### 12.5 Ejemplos de veredicto

- **Aprobado:** todos los MUST en verde, 0 S1/S2, SUS 74, éxito 90 %, `nDCG@10` 0,83, `Faithfulness` 0,94, P95 8,2 s, enlaces 100 %.
- **Aprobado con observaciones:** MUST en verde (`nDCG@10` 0,81, `Faithfulness` 0,92, SUS 72, éxito 88 %), pero SHOULD no alcanzados (`Precision@5` 0,76 < 0,80 y P95 9 s > 8 s); se documenta un plan de mejora con fecha de re-medición.
- **No aprobado:** un conteo incorrecto (S2), un enlace roto (S1), rechazo 0,82 o `Faithfulness` 0,86.

---

## 13. Riesgos, limitaciones y validez

### 13.1 Riesgos técnicos y de medición

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Juez LLM sesgado o inflado | Métricas de generación no confiables | Validación humana, segundo modelo, hechos clave |
| Anotación subjetiva | qrels inconsistentes | Doble anotación, κ ≥ 0,70, adjudicación |
| Muestra de 60 casos | IC amplios | Reportar IC, bootstrap, no concluir diferencias pequeñas |
| Sobreajuste a la muestra de 500 | Resultados optimistas | Conjunto de aceptación independiente |
| Cambio de distribución en el corpus completo | Degradación al escalar | Prueba C, muestreo estratificado, seguimiento |
| Corpus completo inviable en CPU | No se puede validar a escala | GPU/snapshot o subconjunto de 2.000 documentado |
| Cuota o latencia de Groq | Corridas incompletas o P95 alto | Lotes, `--delay`, juez offline, ventana estable, proveedor de pago si es crítico |
| Hardware variable | Latencia no comparable | Hardware de referencia y normalización |
| URLs de CvLAC cambian | Enlaces roto | Verificación en la fecha de la corrida; registrar fecha |
| Prompt injection o texto malicioso | Respuesta fuera de política | El corpus es público y controlado; aun así, instrucciones y filtros |
| Fuga de datos o claves | Incidente de seguridad | `.env` ignorado, revisión, logs sin secretos |

### 13.2 Riesgos de la validación con usuarios

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Muestra de conveniencia | Sesgo de participantes | Reportar perfil; incluir roles diversos |
| Efecto novedad | Satisfacción inflada | Tareas reales, no demo; entrevista y observación |
| Moderador influye | Sesgo de demanda | Guion neutral, no ayudar salvo bloqueo |
| Orden de tareas | Efecto de aprendizaje | Orden aleatorizado |
| Participantes que conocen el proyecto | Sesgo de simpatía | Reclutar fuera del equipo; anonimato |
| Sesión remota | Distracciones | Protocolo, cámara opcional, grabación con consentimiento |
| Expectativas vs. realidad | Confianza mal calibrada | Explicar limitaciones y mostrar fuentes |

### 13.3 Amenazas a la validez

- **Interna:** instrumentación, juez, tiempos del proveedor, diferencias de hardware. Mitigación: instrumentación no invasiva, repeticiones, registro de configuración.
- **Externa:** corpus de 500/200 no representa todo CvLAC; usuarios no representan a todos los investigadores. Mitigación: estratificación, prueba de escala, reporte de perfil.
- **De constructo:** `Faithfulness` no es lo mismo que “utilidad”; SUS no es lo mismo que adopción. Mitigación: combinar métricas automáticas, tareas y entrevistas.
- **De conclusión:** muestra pequeña, múltiples métricas. Mitigación: IC, tamaño del efecto, no usar solo valor p, pre-registrar umbrales.

### 13.4 Limitaciones aceptadas

- No se compara contra el buscador nativo de CvLAC por falta de acceso programático.
- La corrida oficial se hace con el proveedor disponible (Groq), no con un modelo propietario de pago; se documenta.
- El corpus completo puede no estar indexado al momento del corte; se usa la prueba de escala C y se declara la limitación.
- La anotación humana es costosa; se limita al 30 % de los casos, con foco en negativas y comparativas.
- La latencia depende del proveedor externo; se separa la latencia del sistema de la del proveedor.

---

## 14. Entregables, roles y cronograma

### 14.1 Entregables

1. **Este plan** (`PLAN_VALIDACION.md` v2.0), aprobado antes de la corrida.
2. **Conjunto de aceptación congelado**: casos JSONL, qrels, respuestas de referencia, hashes.
3. **Instrumentación**: `--cases`, `--judge-only`, `check_links.py`, `load_test.py`, `analyze_results.py`.
4. **Resultados crudos**: CSV/JSON de recuperación, generación, juez, recursos, enlaces.
5. **Análisis estadístico**: IC, kappa, comparaciones, gráficos.
6. **Datos de usuarios**: consentimientos, tareas, SUS, cuestionarios, notas anonimizadas.
7. **`INFORME_RESULTADOS.md`** con el veredicto y el checklist.
8. **Checklist de liberación firmado** (apéndice D).

### 14.2 Roles

| Rol | Responsabilidad |
|---|---|
| Responsable del proyecto | Aprobar el plan, validar el informe, firmar el corte |
| Evaluador técnico | Congelar corpus, ejecutar harness, calcular métricas |
| Anotadores (2) | Etiquetar relevancia, hechos y respuestas; calcular kappa |
| Moderador de usuarios | Reclutar, ejecutar sesiones, registrar observaciones |
| Director/asesor | Revisar validez, umbrales y conclusiones |
| Desarrollador | Corregir defectos y volver a medir |

### 14.3 Cronograma estimado

| Semana | Actividad | Entregable |
|---|---|---|
| 1 | Congelar corpus de aceptación; construir 60 casos; anotar; extender harness | Casos + qrels + scripts |
| 2 | Recuperación y generación sobre B; juez; análisis preliminar | `retrieval.csv`, `answers.csv`, `judged.csv` |
| 3 | Rendimiento, concurrencia, recursos, enlaces, funcional | `resources.json`, `functional.csv` |
| 4 | Piloto y estudio con usuarios (20) | Datos de usuarios |
| 5 | Análisis final, informe, checklist, correcciones | `INFORME_RESULTADOS.md` |

El cronograma es orientativo; la corrida de generación puede repartirse en varios días por cuota. La semana 1 es la más crítica: sin conjunto de aceptación congelado no hay corte válido.

---

## 15. Referencias

- Brooke, J. (1996). *SUS: A quick and dirty usability scale.* En P. W. Jordan et al. (Eds.), *Usability Evaluation in Industry*. Taylor & Francis.
- Comyn Rodríguez, J. (2025). *Sistema Multiagente basado en RAG para Asistencia en el Manejo de la Diabetes.* Trabajo Fin de Grado, Universidad Politécnica de Madrid.
- Efron, B., & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap.* Chapman & Hall.
- Es, S., James, J., Espinosa-Anke, L., & Schockaert, S. (2023). *RAGAS: Automated Evaluation of Retrieval Augmented Generation.*
- ISO 9241-11 (2018). *Ergonomics of human-system interaction — Part 11: Usability: Definitions and concepts.*
- ISO/IEC 25010 (2011). *Systems and software engineering — Systems and software Quality Requirements and Evaluation (SQuaRE) — System and software quality models.*
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics, 33*(1), 159–174.
- Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to Information Retrieval.* Cambridge University Press.
- Muennighoff, N., et al. (2023). *MTEB: Massive Text Embedding Benchmark.*
- Nielsen, J. (1993). *Usability Engineering.* Morgan Kaufmann.
- Sánchez Maya, S. (2026). *Sistema de Recuperación Aumentada por Generación (RAG) para la optimización de la gestión y consulta de documentos en Fintic.* Trabajo de grado, UNAD.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference. *Journal of the American Statistical Association, 22*(158), 209–212.
- Documentos internos: `REQUISITOS_FUNCIONALES.md`, `REQUISITOS_RECUPERACION.md`, `REQUISITOS_INFRAESTRUCTURA.md`, `ARQUITECTURA_MODULAR.md`, `METODOS_OPTIMIZACION.md`, `RESULTADOS_OPTIMIZACION.md`, `PLAN_MIGRACION_CORPUS_REAL.md`, `REGLAS_DATOS_CSV.md`.

---

## 16. Apéndices

### 16.1 Apéndice A — Esquema de caso y qrels

**Caso (JSONL):**

```json
{
  "id": "G01",
  "tipo": "general",
  "consulta": "¿Qué investigadores han trabajado en biodiversidad?",
  "dificultad": "media",
  "split": "aceptacion",
  "autores_objetivo": [],
  "cod_rh": [],
  "secciones_esperadas": [],
  "autores_relevantes": ["Nombre 1", "Nombre 2"],
  "hechos_clave": [
    {"autor": "Nombre 1", "hecho": "Proyecto sobre diversidad bacteriana", "seccion": "proyectos"}
  ],
  "respuesta_referencia": "Nombre 1 y Nombre 2, con proyectos sobre...",
  "fuentes_esperadas": ["https://..."],
  "motivo_negativa": null,
  "turnos": [],
  "anotadores": ["A1", "A2"],
  "kappa": 0.86,
  "version_corpus": "cvlac_acceptance@sha256:...",
  "version_qrels": "qrels_v1"
}
```

**qrels (JSON):**

```json
{
  "version": "qrels_v1",
  "corpus": "cvlac_acceptance@sha256:...",
  "casos": {
    "G01": {
      "autores": {
        "Nombre 1": {"relevante": true, "secciones": ["proyectos"]},
        "Nombre 2": {"relevante": true, "secciones": ["proyectos"]}
      },
      "kappa": 0.86
    }
  }
}
```

### 16.2 Apéndice B — Instrumentos de usuario

#### B.1 SUS (adaptación al español)

Escala 1 = totalmente en desacuerdo; 5 = totalmente de acuerdo.

1. Creo que me gustaría usar este sistema con frecuencia.
2. Encontré el sistema innecesariamente complejo.
3. Pensé que el sistema era fácil de usar.
4. Creo que necesitaría apoyo técnico para poder usar este sistema.
5. Encontré las distintas funciones del sistema bien integradas.
6. Pensé que había demasiada inconsistencia en el sistema.
7. Imagino que la mayoría de la gente aprendería a usar este sistema muy rápidamente.
8. Encontré el sistema muy difícil de usar.
9. Me sentí muy seguro al usar el sistema.
10. Necesité aprender muchas cosas antes de poder empezar a usar el sistema.

#### B.2 Satisfacción (5 puntos)

1. La interfaz es fácil de entender.
2. El campo de búsqueda es claro.
3. Las respuestas son claras y legibles.
4. Las respuestas llegan en un tiempo aceptable.
5. Las fuentes permiten verificar la información.
6. El sistema me ayudó a ahorrar tiempo.
7. El sistema es útil para mi trabajo de investigación.
8. Recomendaría el sistema a un colega.

#### B.3 SEQ

“¿Qué tan fácil fue completar esta tarea?” 1 (muy difícil) – 7 (muy fácil).

#### B.4 Guion de entrevista

- ¿Qué fue lo primero que intentó hacer?
- ¿Encontró lo que buscaba? ¿Cómo lo supo?
- ¿Confió en la respuesta? ¿Por qué?
- ¿Abrió las fuentes? ¿Eran las correctas?
- ¿Qué le resultó confuso o lento?
- ¿Qué cambiaría para usarlo en su trabajo real?
- ¿Lo usaría en lugar de buscar en CvLAC? ¿Por qué?

### 16.3 Apéndice C — Plantilla de informe de resultados

```markdown
# Informe de Resultados — Validación del Sistema RAG CvLAC

## 1. Ficha de la corrida
- Fecha:
- Commit:
- Corpus / colección:
- Modelo de embeddings:
- LLM / proveedor:
- Configuración (top_k, chunk, contexto, salida):
- Hardware:

## 2. Resumen ejecutivo
- Veredicto: Aprobado / Aprobado con observaciones / No aprobado
- MUST cumplidos: X/Y
- Defectos S1/S2:
- Hallazgos principales:

## 3. Recuperación
| Tipo | n | nDCG@10 | Recall@10 | MRR@10 | Precision@5 | Author Recall@10 | IC |
...

## 4. Generación
| Métrica | Media | IC 95% | Umbral | Estado |
...

## 5. Funcional
| Métrica | Resultado | Umbral | Estado |
...

## 6. Rendimiento y recursos
| Métrica | P50 | P95 | P99 | Umbral | Estado |
...

## 7. Usuarios
| Métrica | Resultado | IC | Umbral | Estado |
...

## 8. Análisis de errores
| Caso | Tipo | Error | Severidad | Causa | Acción |
...

## 9. Limitaciones
...

## 10. Checklist de liberación
...
```

### 16.4 Apéndice D — Checklist de liberación

- [ ] Corpus de aceptación congelado y hasheado.
- [ ] 60 casos con qrels y respuestas de referencia.
- [ ] κ ≥ 0,70 en el subconjunto doble-anotado.
- [ ] Recuperación medida sin LLM.
- [ ] Generación medida con LLM y respuestas guardadas.
- [ ] Juez validado contra humanos.
- [ ] Conteos, afiliaciones, nombres y citas verificados.
- [ ] Alucinación ≤ 5 % de respuestas y cobertura de citas ≥ 90 %.
- [ ] Enlaces verificados (100 %).
- [ ] Latencia, TTFT, concurrencia, CPU y RAM medidos.
- [ ] Tokens por consulta registrados.
- [ ] Prueba de escala C ejecutada o limitación documentada.
- [ ] Estudio con usuarios (≥ 15, ideal 20) ejecutado.
- [ ] SUS, satisfacción, confianza y éxito de tarea calculados.
- [ ] Todos los MUST de §11.1 en verde.
- [ ] 0 defectos S1/S2.
- [ ] `ruff`, `mypy`, `pytest`, `lint`, `build`, `test` en verde.
- [ ] `INFORME_RESULTADOS.md` completo y revisado.
- [ ] Firma del responsable y del director.

---

**Fin del documento.**
