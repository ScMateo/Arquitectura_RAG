# Plan de Migración al Corpus Real CvLAC

> **Versión:** 1.0 | **Fecha:** 2026-11-17 | **Estado:** Propuesta (análisis y planeación, sin implementación)
> Este documento planifica la incorporación del corpus real (`Nueva informacion/database/investigadores_lote.csv`, 17.030 hojas de vida) al sistema, de acuerdo con las reglas de `docs/REGLAS_PROYECTO.md`, el contrato de `docs/REGLAS_DATOS_CSV.md` y los umbrales de `docs/PLAN_VALIDACION.md`. No sustituye a esos documentos; los referencia y define el trabajo incremental para pasar del corpus sintético de 50 investigadores al corpus real.

---

## 1. Objetivo y Alcance

Sustituir el corpus sintético de evaluación (50 investigadores) por el corpus real CvLAC, manteniendo:

- **HE.001–HE.004** y las historias HU-01 a HU-10 sin regresiones.
- Una **calidad mínima** de respuesta equivalente a la validada (umbrales de `docs/PLAN_VALIDACION.md` §11).
- Un **gasto de tokens acotado** por pregunta, aun con un índice de ~350.000 fragmentos.
- La arquitectura limpia y los principios SOLID de `docs/REGLAS_PROYECTO.md` §2–§3.

Alcance: ingesta, metadatos, recuperación, generación, frontend y evaluación. Queda **fuera** de este plan la habilitación de facturación en la API del LLM y la recolección de un nuevo lote de datos; se asume que el lote actual es el corpus a indexar.

---

## 2. Diagnóstico de la Base de Datos Real

Los valores de esta sección se obtuvieron midiendo el corpus real con el pipeline de ingesta actual (`CsvIngestor`, `LogicalUnitChunker`, `HuggingFaceAdapter`).

### 2.1 Contrato y consistencia

| Verificación | Resultado |
|---|---|
| Columnas del lote | 23, en el orden del contrato (`identificacion`, `url_cvlac`, ... `par_evaluador`) |
| Separador / cita / codificación | `\|`, `QUOTE_ALL`, UTF-8 (el lote sin BOM; el CSV de metadatos sí lo trae) |
| Filas del lote | 17.030 (`investigadores_lote.csv`, 356 MB) |
| Filas del CSV de metadatos | 17.844 (`investigadores.csv`: `departamento`, `grupo_investigacion`, `nombre_persona`, `enlace_cvlac`) |
| `grupos_investigacion.csv` | 402 líneas |
| Ingesta sin cambios | El pipeline actual digiere el CSV real sin modificar código |

**Conclusión:** el contrato se cumple y la ingesta funciona tal cual está. La migración no requiere rehacer el lector; requiere resolver **escala** y **metadatos**.

### 2.2 Volumen y costo de indexación

| Métrica | Valor medido |
|---|---|
| Fragmentos por investigador | 20,7 (8.278 en una muestra de 400) |
| Caracteres por hoja de vida | 23.528 (≈ 400 M en todo el corpus) |
| Fragmentos totales estimados | ≈ 350.000 |
| Embedding en CPU, 2 hilos | 1,07 frag/s |
| Embedding en CPU, 4 hilos | 1,32 frag/s (el batch 64 no mejora) |
| Corpus completo en CPU (4 hilos) | **≈ 75–82 h** |
| Vectores (350.000 × 768 × 4 B) | ≈ 1,07 GB |
| Payload estimado | ≈ 0,5 GB |

**Conclusión:** indexar el corpus completo en CPU no es viable en este equipo. El embedding debe hacerse **una sola vez** en GPU (o con ONNX int8) y publicarse como **snapshot de Qdrant**.

### 2.3 Distribución de contenido por sección

| Sección | % caracteres | Sección | % caracteres |
|---|---|---|---|
| `evento_cientifico` | 28,4 % | `formacion_complementaria` | 1,5 % |
| `proyectos` | 15,2 % | `par_evaluador` | 1,2 % |
| `trabajos_dirigidos` | 13,0 % | `identificadores_autor` | 0,1 % |
| `articulos` | 12,6 % | `redes_sociales` | 0,2 % |
| `experiencia_profesional` | 10,4 % | resto (bajo valor) | ≈ 3 % |
| `capitulos_libro` | 10,2 % | `identificacion` | **0,7 %** (pero porta el nombre) |

La poda de secciones de bajo valor (`redes_sociales`, `par_evaluador`, `insumos_politica`, etc.) solo ahorra **4,4 %** de fragmentos, por lo que **no se recomienda podar**. La única palanca de volumen real sería `evento_cientifico` (28 %), que se conserva porque aporta evidencia para consultas de participación académica.

### 2.4 Metadatos complementarios (join por `cod_rh`)

El `url_cvlac` de ambos archivos contiene el parámetro `cod_rh`, que es el identificador estable de Minciencias.

| Verificación | Resultado |
|---|---|
| `cod_rh` únicos en el lote | 17.029 |
| `cod_rh` únicos en metadatos | 17.029 |
| Intersección (cobertura del join) | **17.029 / 17.029 (100 %)** |
| Huérfanos (sin correspondencia) | 0 en ambos sentidos |
| Investigadores con >1 departamento | 225 |
| Investigadores con >1 grupo | 746 |
| Nombres repetidos (homónimos) | 748 nombres → 1.565 filas |
| Departamentos distintos | 26 (CUNDINAMARCA 1.326, BOYACA 1.173, ANTIOQUIA 978, ...) |

**Conclusiones:**

1. `cod_rh` es la **clave de unión** y debe ser el identificador del investigador en el índice (no el nombre, que es ambiguo).
2. `departamento` y `grupo_investigacion` son **multi-valor** (un investigador puede estar en varios grupos/departamentos): deben almacenarse como listas, no como cadena única.
3. El nombre no resuelve unívocamente a un investigador; el emparejamiento por nombre debe apoyarse en `cod_rh` y, ante homónimos, devolver la unión o desambiguar por contexto.

### 2.5 Hallazgos en el código actual

Los siguientes puntos se verificaron leyendo el código y condicionan el plan. Se referencian como `F#` en las fases.

| Id | Hallazgo | Efecto |
|---|---|---|
| F1 | `RetrievalService.retrieve` calcula `analysis.sections` pero **no** pasa el filtro `section` a `IVectorStore.search` (el parámetro existe y no se usa) | Consultas "¿cuántos artículos tiene X?" recuperan todas las secciones: más ruido y más tokens |
| F2 | `AcronymNormalizer` se inyecta con mapeo **vacío** en `api/dependencies.py` | HU-09 (acrónimos) sin efecto sobre el corpus real |
| F3 | `DeterministicQueryAnalyzer` obtiene los nombres con `list_authors()`, que hace scroll de toda la colección | Con 350.000 puntos es un scroll costoso, pagado en el primer arranque |
| F4 | El contexto final se acota por **cantidad** de fragmentos (`top_k_final=15`), no por tokens | Con fragmentos reales de ~1.200–1.500 caracteres el prompt puede superar 20.000 caracteres |
| F5 | `_point_id` se deriva de `author + section + content` | Con homónimos y nombres cambiantes, la idempotencia debería basarse en `cod_rh` |
| F6 | `Indexer.index` ingiere y embebe todo de una vez en memoria | No escala a 350.000 fragmentos ni es reanudable |
| F7 | La respuesta "insuficiente" se emite como texto y el modelo suele parafrasearla | El frontend la detecta por comparación exacta (`isInsufficientAnswer`) y falla con frecuencia |
| F8 | El modelo genera marcadores `【n】` sin correlación estable con `sources` | Las citas clicables (HU-10) no son fiables |
| F9 | El payload solo guarda `content`, `author`, `section`, `url` | No hay filtro nativo por departamento/grupo (HU-05) |

---

## 3. Principios de la Migración

1. **Una sola indexación costosa, reutilizable:** el embedding del corpus completo se hace una vez (GPU) y se distribuye como snapshot; la consulta en tiempo de ejecución solo embebe la pregunta (un vector, barato).
2. **El LLM solo genera:** la clasificación, el filtrado, el conteo y el cortocircuito siguen sin gastar tokens (se conserva el analizador determinista).
3. **Contexto acotado por tokens, no por número:** la respuesta debe estar fundamentada pero con un presupuesto de tokens fijo.
4. **`cod_rh` como identidad:** estable ante homónimos y cambios de nombre; el nombre es metadato para emparejar consultas, no la clave.
5. **Sin regresiones de HU/HE:** cada cambio se mapea a una HU y se valida con el harness existente.

---

## 4. Decisiones de Diseño

### 4.1 Identificador único (`cod_rh`)

Se extrae `cod_rh` del `url_cvlac` (expresión `cod_rh=(\d+)`) y se añade a `Chunk` como `researcher_id`. Pasa al payload y a `SourceDTO`. `_point_id` pasa a derivarse de `researcher_id + section + content`.

### 4.2 Metadatos multi-valor

`departamento` y `grupo_investigacion` se almacenan como **listas** en el payload (`departamentos`, `grupos`), unidos desde `investigadores.csv` por `cod_rh`. El filtrado nativo de Qdrant usa `MatchAny`. Un investigador sin metadatos conserva listas vacías (no bloquea la ingesta).

### 4.3 Índice de nombres

Se construye un índice ligero `cod_rh → (nombre, departamentos, grupos)` desde `investigadores.csv` al arranque (en memoria, sin scroll de Qdrant). Sustituye a `list_authors()`. El `DeterministicQueryAnalyzer` empareja nombres normalizados (con `fold_text`) y, ante homónimos, devuelve todos los `cod_rh` coincidentes.

### 4.4 Presupuesto de tokens por contexto

Se introduce `max_context_tokens` (config, p. ej. 4.000–6.000). El contexto se construye en orden de re-ranking hasta agotar el presupuesto, con truncado de extractos para generación (la fuente completa queda en `SourceDTO`). El fragmento `identificacion` se incluye siempre en consultas a un investigador concreto (161 caracteres, despreciable).

### 4.5 Conteo determinista

Las consultas "¿cuántos/cuántas/número de ... tiene X?" (específica + sección + verbo de cantidad) se resuelven **contando registros sobre la hoja completa**, sin pedirle el total al LLM. `RecordCounter` cuenta los separadores de registro que emite cada sección (`Producción bibliográfica - Artículo`, `Tipo de proyecto:`, `Producción bibliográfica - Libro`); los conteos se validaron contra el CSV y coinciden exactamente con el campo original. El resultado se inyecta en el prompt como `DATOS VERIFICADOS`, de modo que comparativas como "quién tiene más artículos" no dependan de los pocos fragmentos que caben en el contexto.

### 4.6 Embedding en GPU + snapshot

El embedding único del corpus corre en GPU (Colab T4) con el mismo modelo `multilingual-e5-base` y el mismo prefijo `passage:`. El resultado se publica como **snapshot de Qdrant** que el stack carga sin re-embeder. El backend de consulta conserva el embedding de la pregunta en CPU.

---

## 5. Plan por Fases

Cada fase es un incremento verificable. El orden respeta dependencias: los metadatos (F1) deben estar antes de la indexación completa (F3); el control de tokens (F2) es independiente de la escala.

### Fase 0 — Muestra estratificada y línea base real

**Objetivo:** validar el pipeline completo sobre texto real antes de invertir en el corpus completo.

- Construir una muestra **estratificada** (por departamento y por productividad, no las primeras N filas): 400 investigadores (~8.300 fragmentos, ≈ 1,7 h de embedding en CPU).
- Indexarla en una colección aparte `cvlac_real_sample` (no toca `cvlac_eval`).
- Verificar: nombres, URLs, distribución de secciones, y 10–15 preguntas reales de punta a punta.

**Herramientas:** script de muestreo en Python (`csv` + `re`), `scripts/index.py`, `QDRANT_COLLECTION=cvlac_real_sample`.

**Pruebas:** las 20 consultas de prueba sobre la muestra + revisión manual de fuentes (HU-03, HU-10).

**Riesgos:** homónimos en consultas por nombre; se mitiga con el índice de nombres (F1).

**Mapeo:** HU-04, HU-05, HU-10.

**Salida:** CSV de la muestra + colección `cvlac_real_sample` + informe de hallazgos (no `INFORME_RESULTADOS.md`).

### Fase 1 — Metadatos e índice de nombres (backend, base)

**Objetivo:** dotar al índice de identidad estable (`cod_rh`), metadatos multi-valor y un índice de nombres sin scroll.

**Cambios backend (Clean Architecture):**

| Módulo | Cambio |
|---|---|
| `domain/entities/chunk.py` | Añadir `researcher_id: str` (y opcional `departamentos: tuple[str, ...]`, `grupos: tuple[str, ...]`) |
| `domain/interfaces/vector_store.py` | Extender filtros: `departamentos`, `grupos` (listas) |
| `infrastructure/ingestion/ingestor.py` | Extraer `cod_rh` del URL; aceptar un `IMetadataProvider` para departamento/grupo |
| `infrastructure/repositories/` (nuevo) | `CvLACRepository` o `MetadataRepository`: carga `investigadores.csv`, expone `cod_rh → (nombre, departamentos, grupos)` |
| `infrastructure/vectorstore/qdrant_adapter.py` | `_point_id` por `researcher_id`; payload con listas; `create_payload_index` para `author`, `section`, `researcher_id`, `departamentos`, `grupos` |
| `api/dependencies.py` | Inyectar el índice de nombres desde `MetadataRepository` en lugar de `list_authors()` |

**Cambios en el analizador:** `DeterministicQueryAnalyzer` recibe `cod_rh` junto al nombre y desambigua homónimos (unión de `cod_rh`).

**Herramientas:** Python `csv`/`re`, `qdrant-client`.

**Pruebas:** unit (join, homónimos, multi-afiliación), integración (filtro por grupo/departamento). `ruff`, `mypy`, `pytest`, cobertura ≥ 80 % en `domain`/`application`.

**Mapeo:** HU-04, HU-05, HU-09 (base para acrónimos).

### Fase 2 — Recuperación y control de tokens a escala

**Objetivo:** garantizar recuperación correcta y gasto de tokens acotado con el corpus grande.

**Cambios backend:**

| Id | Cambio |
|---|---|
| F1 | En `RetrievalService.retrieve`, pasar `section` a `search` cuando la consulta específica pida una sección concreta |
| F4 | Añadir `max_context_tokens` en `core/config.py` y construir el contexto por presupuesto de tokens (truncado de extractos) |
| 4.5 | `CountingService` (aplicación) + detección de verbo de cantidad en el analizador: resuelve conteos sin LLM |
| F7 | `ChatResponse`/`ChatStreamEvent` con campo explícito `sufficient: bool` (o `status`), independiente del texto |
| F8 | Normalizar el formato de salida (lista/tabla coherente) y emitir referencias `[n]` correlacionadas con `sources` |
| F2 | Construir el mapeo de acrónimos desde el corpus (instituciones como UNAL, UdeA, UPTC, INS) y cargarlo en `AcronymNormalizer` |
| — | Deduplicación de fragmentos casi duplicados (hash exacto primero; MinHash opcional) para reducir índice y tokens |
| — | Re-ranking: conservar `WeightedReranker`; evaluar cross-encoder (`ms-marco-MiniLM` ya en caché) como evolución |

**Herramientas:** `qdrant-client`, `sentence-transformers` (cross-encoder opcional), `datasketch` (opcional).

**Pruebas:** las 20 consultas parametrizadas + medición de tokens por pregunta (`usage`) antes/después. Debe mantenerse o mejorar `nDCG@10`, `MRR@10`, `Recall@10` sobre la muestra real.

**Mapeo:** HU-04, HU-05, HU-06, HU-08, HU-09, HU-10; RT-2, RT-3, RT-6, RT-7.

### Fase 3 — Indexación del corpus completo

**Objetivo:** indexar los 17.029 investigadores de forma reanudable y publicar el snapshot.

**Cambios backend:**

| Id | Cambio |
|---|---|
| F6 | `Indexer` por lotes (`batch_size`) con progreso y reanudación (persistir `cod_rh` ya procesados); liberar memoria entre lotes |
| — | Soporte de `embedding_device`/backend: GPU en Colab o ONNX int8 en CPU (mismo modelo, mismo prefijo) |
| — | `scripts/index.py` con banderas `--batch`, `--resume`, `--limit` |

**Proceso de ejecución:**

1. Generar el CSV completo normalizado (o reutilizar `investigadores_lote.csv` directamente).
2. Embeber en GPU (Colab T4) por lotes y subir a una colección `cvlac_researchers`.
3. Crear el **snapshot** de Qdrant y publicarlo como artefacto del proyecto.
4. Cargar el snapshot en el stack Docker (sin re-embeder).

**Herramientas:** `sentence-transformers` + `torch` (GPU), `onnxruntime`/`optimum` (fallback CPU), `qdrant-client`, API de snapshots de Qdrant.

**Pruebas:** recuento de puntos por colección, muestreo de payloads, verificación de idempotencia (reindexar no duplica).

**Riesgos:** interrupción larga en CPU; se mitiga con GPU y reanudación. Divergencia de modelo: se usa el mismo modelo/versión que la muestra.

**Mapeo:** RT-1, RT-2, RT-3.

### Fase 4 — Frontend

**Objetivo:** adaptar la interfaz a los metadatos reales y a la señal estructurada de insuficiencia, y cerrar brechas de robustez.

**Cambios frontend:**

| Archivo / capa | Cambio |
|---|---|
| `types/chat.ts` | `Source` con `researcherId`, `departamentos`, `grupos` opcionales; `ChatResponse` con `sufficient: boolean` |
| `utils/format.ts` | Sustituir `isInsufficientAnswer` por la señal `sufficient`; `citedSources` usa esa señal |
| `features/chat/components/SourceCard.tsx` | Mostrar departamento/grupo; enlace CvLAC (ya existe) |
| `features/chat/components/SourcesPanel.tsx` | Agrupar/colapsar; listar hojas de vida únicas citadas (HU-03) |
| `features/chat/components/AnswerMarkdown.tsx` | Citas `[n]` clicables correlacionadas con `sources` (HU-10) |
| `features/chat/hooks/useChat.ts` | Tratar error 429/cuota; mostrar latencia y tokens (`usage`) |
| raíz | `ErrorBoundary`; mostrar tokens/latencia por turno |

**Herramientas:** React 19 + Vite + TypeScript existentes; Vitest/Testing Library.

**Pruebas:** unit + integración (`useChat`, `SourceCard`, `AnswerMarkdown`), lint + build.

**Mapeo:** HU-01, HU-02, HU-03, HU-07, HU-10.

### Fase 5 — Validación de calidad y corte

**Objetivo:** demostrar que el sistema con el corpus real alcanza los umbrales de `docs/PLAN_VALIDACION.md`.

- Construir un **conjunto de evaluación real** (40 casos, estratificado por tipo: puntuales, generales, relacionales, comparativas, negativas) con *ground truth* derivado del corpus real.
- Anotación humana de ≥ 30 % de los casos con dos anotadores y κ ≥ 0,7.
- Ejecutar el harness (`scripts/evaluate.py`) sobre la muestra real y, al final, sobre el corpus completo.
- Reportar umbrales: `Recall@10 ≥ 0,85`, `nDCG@10 ≥ 0,80`, `MRR@10 ≥ 0,75`, `Precision@5 ≥ 0,70`, `Faithfulness ≥ 0,85`, `Answer Relevancy ≥ 0,80`, `Answer Correctness ≥ 0,70`, rechazo negativo ≥ 0,90, alucinación ≤ 5 %.

**Herramientas:** `scripts/evaluate.py`, `evaluation/judge.py` (juez LLM), Groq (`openai/gpt-oss-120b`) para las corridas de desarrollo y `gemini-3.8-flash` (pinned) para la corrida oficial.

**Mapeo:** todas las HU evaluables; cierre de HE.001–HE.004.

---

## 6. Mapa de Cambios Backend por Módulo

| Módulo | Archivos | Cambio principal |
|---|---|---|
| `core` | `config.py`, `constants.py` | `max_context_tokens`, mapeo de acrónimos por defecto, prioridades |
| `domain/entities` | `chunk.py` | `researcher_id`, `departamentos`, `grupos` |
| `domain/interfaces` | `vector_store.py`, `ingestor.py` (nuevo `metadata_provider.py`) | filtros multi-valor, proveedor de metadatos |
| `application/services` | `retrieval_service.py`, `generation_service.py`, nuevo `counting_service.py` | filtro por sección, presupuesto de tokens, conteo determinista |
| `application/dto` | `chat.py` | `sufficient`, metadatos en `SourceDTO` |
| `infrastructure/ingestion` | `ingestor.py`, `indexer.py` | `cod_rh`, metadata, lotes/reanudación |
| `infrastructure/repositories` | nuevo `metadata_repository.py` | join `investigadores.csv` por `cod_rh` |
| `infrastructure/vectorstore` | `qdrant_adapter.py` | payload índices, filtros, `_point_id` |
| `infrastructure/analysis` | `deterministic_analyzer.py` | homónimos, verbo de cantidad |
| `scripts` | `index.py` | banderas `--batch`, `--resume`, `--limit` |

Todos los cambios mantienen la regla de dependencia `api → application → domain ← infrastructure` y las convenciones de `docs/REGLAS_PROYECTO.md` §4.

---

## 7. Mapa de Cambios Frontend por Módulo

| Capa | Archivos | Cambio principal |
|---|---|---|
| `types` | `chat.ts` | `Source` extendido, `sufficient` |
| `utils` | `format.ts`, `constants.ts` | señal de insuficiencia, helpers de citas |
| `features/chat/components` | `SourceCard`, `SourcesPanel`, `AnswerMarkdown`, `ChatTurn` | metadatos de fuente, citas clicables, tokens/latencia |
| `features/chat/hooks` | `useChat.ts` | 429/cuota, `sufficient` |
| raíz | `App.tsx`, nuevo `ErrorBoundary.tsx` | manejo de errores global |

---

## 8. Aseguramiento de la Calidad Mínima

La calidad se mide con el harness existente y los umbrales de `docs/PLAN_VALIDACION.md` §11. La migración se considera exitosa cuando, sobre el corpus real:

- Las métricas de recuperación y generación alcanzan o superan los umbrales de referencia.
- La tasa de rechazo en negativas se mantiene ≥ 0,90 (evitar inventar información, HU-04-5).
- La alucinación se mantiene ≤ 5 %.
- El gasto de tokens por pregunta no crece de forma desproporcionada respecto al corpus sintético (medido con `usage`).

El juez LLM y el modelo generador son el mismo, por lo que la anotación humana (κ ≥ 0,7) es la salvaguarda contra métricas infladas.

---

## 9. Herramientas

| Herramienta | Uso |
|---|---|
| Python 3.12 (`csv`, `re`) | muestreo estratificado, join por `cod_rh`, extracción de nombres |
| `sentence-transformers` + `torch` (GPU) | embedding único del corpus completo |
| `onnxruntime` + `optimum` (int8) | alternativa CPU al GPU para el embedding único |
| `qdrant-client` | upsert por lotes, `create_payload_index`, snapshots |
| API de snapshots de Qdrant | exportar/importar el índice sin re-embeder |
| Google Colab (T4) | cómputo GPU puntual y gratuito |
| `scripts/index.py`, `scripts/evaluate.py` | CLI de indexación y evaluación existentes |
| `datasketch` (MinHash) | deduplicación de fragmentos (opcional) |
| React 19 + Vite + Vitest | frontend y sus pruebas |

---

## 10. Riesgos y Mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| Indexación completa en CPU (≈ 75–82 h) | Bloquea el avance | GPU (Colab T4) o ONNX int8; snapshot reutilizable |
| Homónimos (748 nombres repetidos) | Consulta por nombre ambigua | Identidad por `cod_rh`; unión de resultados o desambiguación |
| Multi-afiliación (225 dept., 746 grupos) | Metadato inconsistente | Listas multi-valor + `MatchAny` |
| Crecimiento del prompt (F4) | Costo de tokens y latencia | Presupuesto de tokens, filtro por sección, dedup |
| Conteos incorrectos (correctness 0,463) | Respuestas comparativas erróneas | Conteo determinista sin LLM |
| Respuesta insuficiente parafraseada (F7) | Fuentes falsas en el frontend | Campo `sufficient` estructurado |
| Métricas infladas (mismo modelo juez) | Corte engañoso | Anotación humana κ ≥ 0,7 |
| Cuota gratuita del LLM | Corridas incompletas | Groq para desarrollo; Gemini para la corrida oficial |

---

## 11. Criterios de Aceptación (Checklist)

- [ ] Muestra estratificada indexada en `cvlac_real_sample` y validada (Fase 0).
- [ ] `cod_rh` como identidad; join de metadatos al 100 % (Fase 1).
- [ ] Filtro por sección, presupuesto de tokens y conteo determinista operativos (Fase 2).
- [ ] Índice completo publicado como snapshot y cargado en el stack (Fase 3).
- [ ] Frontend con metadatos de fuente, señal `sufficient`, citas clicables y 429/ErrorBoundary (Fase 4).
- [ ] Corrida oficial con `gemini-3.8-flash` sobre el corpus real alcanza los umbrales (Fase 5).
- [ ] `ruff`, `mypy`, `pytest` (≥ 80 % en `domain`/`application`) y `lint`/`build`/`test` del frontend en verde.
- [ ] Documentación actualizada (`README.md`, `ARQUITECTURA_MODULAR.md`, `REGLAS_DATOS_CSV.md` §5 si se añaden metadatos) y sin exponer `.env`.

---

## 12. Estado de Implementación (muestra de 100)

Registro del avance real sobre la muestra estratificada de 100 hojas de vida.

| Fase | Estado | Evidencia |
|---|---|---|
| 0. Muestra y línea base | Completada | `cvlac_real_sample`: 2.108 puntos, 100 `researcher_id`, 100 autores, 5 índices de payload; consultas específicas, generales y negativas verificadas; una respuesta real con 4 fuentes y 1.338 tokens de prompt |
| 1. Metadatos e identidad | Completada | `Chunk.researcher_id/departamentos/grupos`, `CsvMetadataRepository`, payload e índices en Qdrant, índice de nombres sin scroll |
| 2. Recuperación y tokens | Completada | Filtro por sección (incluido `articulos` explícito), presupuesto `max_context_tokens`, señal `sufficient`, rechazo fuera de dominio sin generar, índices de payload, conteo determinista (`RecordCounter`) y fuentes recortadas a las citadas |
| 3. Corpus completo | Parcial | `Indexer` y `QdrantAdapter` ya trabajan por lotes (memoria acotada y upsert < 32 MB). Falta GPU/snapshot y reanudación por `cod_rh` |
| 4. Frontend | Completada en lo esencial | `sufficient`, afiliaciones, citas `[n]`, 429, tokens/latencia y `ErrorBoundary`. Pendiente: colapsar fuentes |
| 5. Validación de calidad | Parcial | Batería de 10 casos sobre la muestra con sesiones aisladas y cuota controlada; falta la anotación humana y la corrida oficial de 40 casos con Gemini |

Verificación local de la muestra: 2.108 puntos, 100 `researcher_id`, 100
autores y todas las filas con departamento y grupo. La colección de trabajo es
`cvlac_real_sample`; `cvlac_eval` se conserva para comparar contra el corpus
sintético. La diferencia entre 2.109 fragmentos y 2.108 puntos es un fragmento
duplicado exacto de la misma hoja y sección, colapsado por el `_point_id`
determinista.

Consultas verificadas contra el índice real: proyectos de una investigadora (4
fuentes, solo sección `proyectos`), formación académica (1 fuente), tema general
(15 fuentes heterogéneas), negativa explícita y pregunta fuera de dominio
("capital de Francia"), ambas cortocircuitadas sin llamar al LLM. Una respuesta
real de Groq devolvió 11 proyectos citando 4 fragmentos, con
`sufficient=True` y 1.338 tokens de prompt.

El stack Docker se reconstruyó con el código nuevo y consume la misma colección:
el snapshot de `cvlac_real_sample` (23 MB) se importó en el Qdrant del compose.
La API en contenedor devuelve `sufficient=false` y `sources=[]` para la pregunta
fuera de dominio, y `sufficient=true` con 4 fuentes y afiliación `ANTIOQUIA`
para la consulta específica. El CSV de metadatos se monta como volumen de solo
lectura y, si falta, la API arranca sin enriquecimiento en lugar de fallar.

Hallazgo de escala durante la primera indexación: enviar los 2.109 puntos en un
solo `upsert` produjo un HTTP 400 porque el cuerpo JSON superaba el límite de
32 MB de Qdrant. La ingesta ahora intercala embedding y upsert por lotes
(128–256 fragmentos), lo que acota la memoria y mantiene cada petición bajo el
límite.

### 12.1 Calidad de respuestas (batería de 10 casos)

Primera corrida real sobre la muestra con una sesión aislada por caso. Los 10
casos respondieron sin error HTTP, pero aparecieron cinco defectos de calidad:

| Defecto | Evidencia | Corrección |
|---|---|---|
| Respuesta truncada | P1 agotó los 1.800 tokens de salida y cortó a mitad de palabra | `reasoning_effort=low` en `gpt-oss` y `max_output_tokens=2200` |
| Conteo parcial como total | P3 respondió "39 artículos" contando solo los 11 fragmentos del prompt | `RecordCounter` inyecta el total real (314) como `DATOS VERIFICADOS` |
| Comparación invertida | C1 concluyó que Olena tenía más artículos que Elena | mismo conteo determinista: 314 frente a 126 |
| Fuentes no usadas | 15 fuentes para respuestas que citaban 2 fragmentos | `used_context()` y recorte a las citas `[n]` |
| Citas con formato ajeno | `【1†L1-L4】` en lugar de `[n]` | instrucción de citar solo fragmentos del contexto con `[n]` |

Validación del conteo: los separadores de registro detectados en los fragmentos
coinciden exactamente con el campo original del CSV (Elena Stashenko: 314
artículos; Olena Klimenko: 126). Tras las correcciones, la corrida final de 10
casos terminó sin errores en 0,1–2,8 s: P1 lista 18 proyectos sin truncarse (930
tokens de salida), P3 responde 314 artículos, C1 responde Elena (314) por encima
de Olena (126), las fuentes coinciden con las citas (1–12 por respuesta) y P4/N1
se rechazan sin gastar generación. El coste por caso queda en 390–4.947 tokens de
prompt, dentro del límite de 8.000 TPM de Groq con una petición por minuto.

Distinción de rechazos: cuando la consulta nombra a un investigador y no hay
fragmentos, el mensaje consulta su hoja completa con `list_by_author` y separa
tres casos: hoja ausente del corpus, sección solicitada vacía (se nombra la
sección) y consulta sin coincidencias dentro de una hoja indexada. El filtro por
sección solo se menciona si realmente se aplicó en la búsqueda. Verificado en
vivo con P4: ahora responde "No se encontraron registros de PABLO ANDRES
MENDOZA SANCHEZ en la sección proyectos de su hoja de vida indexada." en lugar
de atribuir la ausencia a todo el corpus.

## 13. Referencias

- `docs/REGLAS_PROYECTO.md` — reglas normativas (arquitectura, nombres, SOLID, testing).
- `docs/REGLAS_DATOS_CSV.md` — contrato CSV de 23 columnas.
- `docs/REQUISITOS_RECUPERACION.md` — requerimientos RF-1..RF-9 y RT-1..RT-7.
- `docs/ARQUITECTURA_MODULAR.md` — diseño por capas y flujos.
- `docs/PLAN_VALIDACION.md` — métricas, umbrales y procedimiento de anotación.
- `docs/METODOS_OPTIMIZACION.md` y `docs/RESULTADOS_OPTIMIZACION.md` — decisiones de optimización de tokens y resultados previos.
- `Nueva informacion/database/` — `investigadores_lote.csv` (corpus), `investigadores.csv` (metadatos), `grupos_investigacion.csv`.
