# Informe de Pruebas — Sistema RAG CvLAC

> **Fecha:** 2026-11-26 | **Tipo:** prueba funcional y de métricas sobre la muestra de 500 | **Estado:** preliminar, no acta de aceptación final
> **Corpus:** `cvlac_real_500` (500 hojas, 8.577 fragmentos)
> **Documento de referencia:** `docs/PLAN_VALIDACION.md` v2.0 y `docs/CONJUNTO_CONSULTAS_PRUEBA.md` v1.0
> **Conclusión anticipada:** el sistema **no cumple todavía** los requisitos mínimos. Hay fallos S1/S2 en conteos, comparaciones, enlaces, afiliaciones y consultas relacionales.
>
> **Actualización:** los fallos S1/S2 de este informe se corrigieron y se re-probaron en `docs/INFORME_CORRECCIONES_2026-11-26.md`. Este documento se conserva como línea base.

---

## 1. Alcance ejecutado

Se ejecutaron:

- **30 consultas núcleo** del conjunto de prueba: 10 puntuales, 8 generales, 6 relacionales y 6 comparativas.
- **14 consultas complementarias**: conteos, afiliaciones, desambiguación, negativas y fuentes.
- **24 sondas de recuperación** sin LLM: 10 puntuales, 8 generales y 6 relacionales.
- **Pruebas adicionales**: multi-turno, dos resúmenes y variantes de fraseo para aislar causas.
- **Pruebas de operación**: Docker, `/health`, `ruff`, `mypy`, `pytest`, `lint`, `build` y `test` del frontend.

No se ejecutaron:

- El juez RAGAS sobre las respuestas.
- El conjunto de aceptación B.
- La prueba de escala sobre el corpus completo.
- El estudio con usuarios.
- La prueba de concurrencia y TTFT.

Por tanto, este informe **no reemplaza** el informe de aceptación ni permite declarar `Faithfulness`, `Answer Correctness` o `Author Recall@10` formales.

---

## 2. Entorno

| Elemento | Valor |
|---|---|
| Hardware | Intel Core i5-8265U, 4 núcleos / 8 hilos, 24 GB RAM |
| Docker | Qdrant `v1.19.2`, backend y frontend `healthy` |
| Qdrant | `cvlac_real_500`, 8.577 puntos |
| Embeddings | `intfloat/multilingual-e5-base`, CPU |
| LLM | Groq `openai/gpt-oss-120b` |
| Fecha | 2026-11-26 |
| Corpus | `real_sample_500.csv` SHA-256 `e9bb65715969bdc27ec6b0dfe8c57f7564906cc4039d5d9db807d3cc0052ec3e` |
| Metadatos | `real_sample_500_metadata.csv` SHA-256 `9c1e43d9376db81980ed3430dadaf94147a67839af61ef423dcc0cd0a60f657d` |

Artefactos crudos:

- `data/processed/validation_20261126_batch1.json`
- `data/processed/validation_20261126_batch2.json`
- `data/processed/validation_20261126_retrieval.json`

---

## 3. Resumen de resultados

| Prueba | Resultado | Lectura |
|---|---:|---|
| Consultas núcleo con respuesta funcional correcta | 20 de 30 | 10 fallos reales |
| Consultas generales con cobertura completa de autores | 0 de 8 | Cobertura parcial y una atribución no sustentada |
| Consultas relacionales con cobertura y condición correctas | 0 de 6 | R06 cubre 3 de 3, pero agrega 2 integrantes sin evidencia |
| Sondas de recuperación | Cobertura variable, 0,0–1,0 | Lists candidatas incompletas; no sustituye `Author Recall@10` formal |
| Conteos deterministas correctos | 2 de 3 | Artículos y proyectos correctos; libros incorrectos |
| Afiliaciones deterministas correctas | 3 de 4 | CUIDAR, Antioquia e INNOVACION ESREY correctos; GAIA falla por acrónimo |
| Negativas rechazadas | 3 de 3 | Correctas, pero N01 y N02 consumen generación y ~30 s |
| Citas fuera de rango | 0 de 44 | Alineación `[n]` con `sources` correcta en esta corrida |
| Enlaces de hoja de vida | 0 de 2 | El sistema rechaza la consulta en lugar de devolver la URL |
| `ruff`, `mypy`, `pytest` | Correctos | Backend sin errores; suite en verde |
| Frontend `lint`, `build`, `test` | Correctos | 99 pruebas en verde |

---

## 4. Hallazgos críticos

### 4.1 Conteo de libros incorrecto y comparaciones de libros erróneas — S2

**Casos:** K03, P09, C05, C06.

| Caso | Respuesta observada | Dato oficial | Problema |
|---|---|---|---|
| K03 | “Olga Lucía Bejarano ha publicado **8 libros**” | **11** | Conteo parcial de fragmentos |
| P09 | Lista **8** libros | **11** | Faltan 3 libros; no usa el total oficial |
| C05 | “Olga tiene más libros… Jorge no contiene ninguna entrada en libros” | Olga **11**, Jorge **9** | Jorge sí tiene 9; conclusión correcta por casualidad, dato falso |
| C06 | “Sandra Milena Delgado ha publicado **8**… Carlos Iván **3**… Sandra ha publicado más” | Carlos Iván **15**, Sandra **7** | **Ganador invertido** y cifras falsas |

**Causa raíz confirmada:** el analizador devuelve dos secciones para las consultas de libros:

```
sections: ('articulos', 'libros')
```

La palabra “publicado” activa `articulos` y “libros” activa `libros`. `verified_facts` exige exactamente una sección, así que no inyecta el conteo determinista y el modelo cuenta solo los fragmentos del contexto.

**Prueba de aislamiento:** al preguntar “¿Cuántos libros tiene Olga…” sin la palabra “publicado”, el sistema responde correctamente **11 libros**. Al preguntar “¿Quién tiene más libros…?” responde correctamente **11 vs 9**. El defecto está en la combinación de palabras, no en `RecordCounter`.

**Requisitos afectados:** V-F08 (conteos 100 %), V-F02/V-G02 (corrección), HU-04 y HU-06.

---

### 4.2 Comparaciones de proyectos: cifras parciales o rechazo — S2

**Casos:** C03 y C04.

- **C03:** “Elena tiene 8 proyectos y Raúl 2”, cuando las cifras oficiales son **68 y 52**. La conclusión es correcta, pero las cifras son falsas.
- **C04:** “No hay información suficiente” para comparar a Orlando Londoño (45 proyectos) y Liliana Moreno (29 proyectos), aunque ambos tienen datos.

**Causa raíz:** `_COUNT_QUESTION_RE` no reconoce la forma “¿Quién ha realizado más proyectos…?”. Solo detecta “cuántos”, “quién tiene más”, “compara” o “cantidad de”. Sin hechos verificados, el modelo cuenta fragmentos o se niega a responder.

**Requisitos afectados:** V-F08, V-F02, HU-06.

---

### 4.3 Consultas de enlace rechazadas — S2

**Casos:** F01 y F02.

- “Dame el enlace de la hoja de vida de Elena Stashenko” → “No hay información suficiente”.
- “Dame el enlace de la hoja de vida de Olena Klimenko Klimenko” → “No hay información suficiente”.

La recuperación sí encuentra 15 fragmentos y no se cortocircuita. El problema es que no existe una ruta determinista para la intención “enlace/URL/hoja de vida”; el modelo no recibe la URL y prefiere rechazar.

**Requisitos afectados:** HU-03, HU-10, V-F07 (enlaces 100 %) y V-F05 (trazabilidad).

---

### 4.4 Formación complementaria no recuperada — S2

**Caso:** P05.

“¿Qué formación complementaria tiene Tannia Alvarez Meneses?” → “No hay información suficiente”.

El analizador devuelve dos secciones:

```
sections: ('formacion_complementaria', 'formacion_academica')
```

La palabra “formación” activa `formacion_academica`; “formación complementaria” activa la específica. El reranker y el prompt reciben una mezcla y el modelo no encuentra la sección solicitada, aunque la hoja tiene 1.691 caracteres de formación complementaria.

**Requisitos afectados:** HU-04-3, V-F02, V-F13.

---

### 4.5 Acrónimo de grupo no resuelto — S2/S3

**Caso:** A03.

- “¿Quiénes integran el grupo GAIA?” → “No hay información suficiente”.
- “¿Quiénes integran el grupo de Investigación en Gestión y Modelación Ambiental (GAIA)?” → **7 investigadores, 0 tokens**.

**Causa:** `AffiliationDirectory` reconoce el nombre completo del grupo, pero no su acrónimo “GAIA”. No hay normalización de siglas de grupos.

**Requisitos afectados:** HU-09-1/2, V-F14.

---

### 4.6 Consulta relacional de grupo ignorada — S2

**Caso:** R06.

“¿Qué integrantes del grupo Ciencias de la Salud Humboldt han trabajado en educación?” → devuelve **5 integrantes**, no los 3 que cumplen la condición temática:

- Martha Beatriz Mora Castro
- Luisa María Restrepo Hurtado
- Maria Camila Naranjo Rincon
- **Diony Lozano Munoz** (sin coincidencias de “educación”)
- **Lina Maria Echeverry Pineda** (sin coincidencias de “educación”)

**Causa:** la consulta entra por la ruta de listado de afiliación, que devuelve todos los miembros y no aplica el filtro temático “han trabajado en educación”.

**Requisitos afectados:** HU-05, HU-06, V-F09, V-F18.

---

### 4.7 Atribución temática no sustentada — S1 candidato

**Caso:** G01.

La respuesta sobre biodiversidad incluye a **Alba Lucy Guerrero Diaz** y afirma que su proyecto de primera infancia “menciona la biodiversidad y la protección de entornos vulnerables”. En su hoja de vida, el término “biodiversidad” aparece **0 veces**.

Puede ser una inferencia del modelo a partir de “diversidad” o “entornos”, pero la afirmación no está sustentada por el fragmento citado. Es una **atribución temática errónea** y debe revisarse como S1.

**Requisitos afectados:** V-F03 (`Faithfulness`), HU-05, HU-10.

---

### 4.8 Multi-turno: el seguimiento pierde el conteo — S2

**Caso:** M01.

- Turno 1: “¿Cuántos artículos tiene Elena Stashenko?” → **314**.
- Turno 2: “¿Y Olena Klimenko?” → **7**.

El segundo turno no hereda la intención de conteo ni la sección; el modelo cuenta fragmentos. La cifra oficial es **126**.

**Requisitos afectados:** HU-07-2/3, V-F11.

---

### 4.9 Resúmenes sin cifras oficiales — S3

**Casos:** S01 y S02.

- S01: no incluye 314 artículos, 68 proyectos ni 9 libros. El “9” que aparece es un año, no el total de libros.
- S02: no incluye 126 artículos ni 6 libros.

Los resúmenes son legibles y no inventan abiertamente, pero no cumplen el criterio de hechos clave del plan.

**Requisitos afectados:** HU-08, V-F12.

---

### 4.10 Rendimiento: P95 muy por encima del umbral — S2

| Métrica | Resultado | Umbral |
|---|---:|---:|
| Consultas medidas | 44 | — |
| Mínimo | 0,025 s | — |
| Mediana | 23,6 s | — |
| P50 | 23,6 s | — |
| P90 | 34,0 s | — |
| P95 | **35,1 s** | ≤ 10 s |
| P99 | 40,0 s | — |
| Máximo | 40,0 s | — |
| Consultas > 10 s | **29 de 44** | ≤ 5 % |
| Consultas > 20 s | 23 de 44 | — |

Las consultas deterministas sí son rápidas: CUIDAR 0,025 s, Antioquia 0,042 s, INNOVACION ESREY 0,026 s, Ana Maria 0,042 s. La latencia alta está en las consultas con generación y es muy variable; en esta corrida incumple V-P02.

**Limitación:** no se midió TTFT por separado; solo latencia total. No se ejecutó prueba de concurrencia.

---

### 4.11 Negativas correctas, pero costosas — S3

N01, N02 y N03 se rechazaron correctamente. Sin embargo:

- N01 “computación cuántica”: 33,1 s y 4.611 tokens de prompt.
- N02 “capital de Francia”: 30,0 s y 4.105 tokens.
- N03 “ingeniería de minas”: 3,8 s y 658 tokens.

El sistema no cortocircuita siempre las consultas fuera de dominio; gasta una generación antes de rechazar.

---

## 5. Lo que sí cumple

- **Conteos de artículos:** Elena Stashenko 314; Olena Klimenko 126.
- **Conteos de proyectos:** Elena Stashenko 68.
- **Afiliaciones:** CUIDAR 8; Antioquia 28; INNOVACION ESREY 6; GAIA 7 con el nombre completo.
- **Desambiguación:** “Ana Maria” devuelve 3 candidatos; “Tannia Alvarez” resuelve a Tannia Alvarez Meneses.
- **Negativas:** 3 de 3 rechazadas.
- **Comparación de artículos:** C01 314 vs 126 correcta; C02 168 vs 84 correcta.
- **Puntuales:** P01, P02, P03, P04, P06, P07, P08 y P10 responden con datos correctos.
- **Citas:** 0 citas fuera de rango en las 44 consultas; no se detectaron `[n]` sin `sources`.
- **Operación:** Docker con 3 servicios `healthy`; `/health` responde `{"status":"ok"}`.
- **Calidad de código:** `ruff` y `mypy` sin errores; `pytest` en verde; frontend con `lint`, `build` y **99 pruebas** correctas.

---

## 6. Cobertura de recuperación

Sonda sobre el top-15 de fragmentos, sin LLM. No es `Author Recall@10` formal porque cuenta fragmentos, no autores únicos, y las listas de referencia son candidatas.

| Consulta | Cobertura | Consulta | Cobertura |
|---|---:|---|---:|
| G01 Biodiversidad | 6/22 (0,273) | G02 Salud pública | 5/24 (0,208) |
| G03 Inteligencia artificial | 3/6 (0,500) | G04 Aprendizaje automático | 0/3 (0,000) |
| G05 Cambio climático | 5/11 (0,455) | G06 Biotecnología | 4/20 (0,200) |
| G07 Cáncer | 5/15 (0,333) | G08 Salud mental | 4/10 (0,400) |
| R01 Boyacá + educación | 4/6 (0,667) | R02 Antioquia + biotecnología | 3/4 (0,750) |
| R03 Meta + biodiversidad | 2/3 (0,667) | R04 Magdalena + salud mental | 2/3 (0,667) |
| R05 Santander + salud pública | 2/3 (0,667) | R06 Grupo Humboldt + educación | 3/3 (1,000) |

**Advertencia:** las listas candidatas están incompletas. Ejemplos:

- G04 no incluía “machine learning”, aunque el sistema encontró autores pertinentes con ese sinónimo.
- R01 no incluía a Angela Andrea López Guío, que sí está en Boyacá y tiene formación en educación.
- R03 no incluía a Yinny Marcela Cano Calderón, que sí está en Meta y trabaja en flora y vegetación.
- G06 no incluía a Maritza Buitrago Vásquez, que sí tiene 10 coincidencias de biotecnología.

Por eso, la cobertura baja es una señal de alerta, pero **no se puede convertir todavía en un veredicto de `Author Recall@10`** sin anotación y qrels.

---

## 7. Requisitos del plan no cumplidos

| Compuerta | Estado | Evidencia |
|---|---|---|
| G1. Recuperación | **No medida formalmente** | Sin `--cases`, sin qrels anotados, sin `nDCG@10` ni `Author Recall@10` reales |
| G2. Generación | **No medida formalmente** | No se ejecutó el juez RAGAS; además hay errores factuales observados |
| G3. Funcional | **No cumple** | Fallan conteos, comparaciones, enlaces, afiliación GAIA, R06 y multi-turno |
| G4. Rendimiento | **No cumple** | P95 35,1 s > 10 s; TTFT y concurrencia no medidos |
| G5. Usuarios | **No ejecutada** | Sin estudio con usuarios |
| G6. Operabilidad | **Cumple** | Docker, pruebas, lint, tipado y build correctos |
| Escala | **No ejecutada** | Solo muestra de 500; no corpus completo ni 2.000 |

**Requisitos específicos incumplidos o no verificables:**

- V-F05: precisión de citas; no se midió, aunque no hubo citas fuera de rango.
- V-F07: enlaces 100 %; F01 y F02 fallan.
- V-F08: conteos 100 %; K03, C03, C05 y C06 fallan.
- V-F09: afiliaciones 100 %; A03 falla y R06 agrega integrantes.
- V-F11: multi-turno ≥ 0,85; M01 falla.
- V-F12: resumen fiel; S01 y S02 omiten cifras clave.
- V-F14: acrónimos ≥ 0,85; GAIA falla.
- V-F18: diferenciación de investigadores; R06 mezcla perfiles.
- V-P02: P95 ≤ 10 s; la corrida dio 35,1 s.

---

## 8. Brechas de instrumentación

El plan exige una corrida formal, pero el arnés actual todavía no la soporta:

- `backend/evaluation/runner.py` solo genera el corpus sintético.
- No existe `--cases` para casos JSONL reales.
- No existe `--judge-only` para evaluar respuestas ya guardadas.
- No existe `scripts/check_links.py`.
- No existe `scripts/load_test.py`.
- No existe `scripts/analyze_results.py`.
- No se guardan TTFT, tokens por caso ni repeticiones en el CSV.
- No hay conjunto B ni qrels anotados.
- No hay prueba de escala ni de concurrencia.

Sin estas piezas, los resultados de este informe son **pruebas de humo y diagnóstico**, no la corrida de aceptación.

---

## 9. Plan de corrección recomendado

### Prioridad P0 — defectos S1/S2

1. **Prioridad de sección en el analizador.**
   - Si la consulta menciona “libros”, no añadir `articulos` por “publicado”.
   - Si menciona “formación complementaria”, no añadir `formacion_academica` por “formación”.
   - Archivos: `backend/app/infrastructure/analysis/deterministic_analyzer.py` y `backend/app/core/constants.py`.

2. **Conteos comparativos.**
   - Ampliar `_COUNT_QUESTION_RE` para “quién ha … más”, “más artículos”, “más proyectos”, “más libros”.
   - Hacer que `verified_facts` elija la sección explícita cuando haya varias, en lugar de devolver cadena vacía.
   - Archivo: `backend/app/application/services/answer_support.py`.

3. **Intención de enlace.**
   - Si hay un solo investigador y la consulta pide “enlace”, “URL” o “hoja de vida”, responder con la URL de la fuente y `cod_rh`, sin depender del LLM.
   - Archivos: `backend/app/application/use_cases/chat_use_case.py` y DTO de fuentes.

4. **Acrónimos de grupo.**
   - Resolver “GAIA” al nombre completo registrado en metadatos.
   - Archivo: `backend/app/application/services/affiliation_directory.py`.

5. **Listados de afiliación con condición temática.**
   - No devolver el listado completo cuando la consulta añade “han trabajado en…”.
   - Si hay tema, filtrar por evidencia o pasar a recuperación.
   - Archivo: `chat_use_case.py` y `affiliation_directory.py`.

6. **Multi-turno.**
   - Heredar sección e intención de conteo del turno anterior; volver a ejecutar `verified_facts`.
   - Archivo: `chat_use_case.py`.

7. **Resúmenes con cifras oficiales.**
   - Inyectar los totales de `RecordCounter` en el bloque de resumen.
   - Archivo: prompt de generación y `answer_support.py`.

### Prioridad P1 — calidad y validación

8. **Cobertura de consultas generales.**
   - Revisar híbrido, re-ranking y prompt para que la respuesta se limite a autores recuperados y no invente relaciones.
   - Añadir una instrucción explícita: “solo afirma un tema si el fragmento lo contiene”.
   - Validar con qrels anotados.

9. **Arnés de evaluación real.**
   - Implementar `--cases`, `--judge-only`, `check_links.py`, `load_test.py` y `analyze_results.py`.
   - Guardar TTFT, tokens, repeticiones y errores por caso.

10. **Conjunto B y anotación.**
    - Construir 150–200 hojas independientes.
    - Anotar 30 % con dos personas y κ ≥ 0,70.
    - Completar las listas candidatas de G1–G8 y R01–R06.

11. **Rendimiento.**
    - Medir TTFT y latencia por etapa.
    - Probar concurrencia y ventanas estables del proveedor.
    - Evaluar un modelo sin razonamiento o un proveedor con menor cola.

12. **Escala.**
    - Indexar el corpus completo o el subconjunto de 2.000.
    - Medir latencia, RAM, disco, arranque y estabilidad.

---

## 10. Veredicto

**No aprobado para el corte final.**

El sistema demuestra una base funcional sólida: Docker, pruebas, conteos de artículos y proyectos, afiliaciones principales, desambiguación y citas alineadas. Pero incumple requisitos mínimos obligatorios en conteos de libros, comparaciones, enlaces, formación complementaria, acrónimos, consultas relacionales y multi-turno. Además, la latencia observada está muy por encima del umbral y no se han ejecutado las compuertas de aceptación, escala y usuarios.

La siguiente corrida debe hacerse después de corregir los defectos P0, sobre el conjunto B congelado y con el arnés extendido.

---

## 11. Anexo — Casos y resultados

| Grupo | Casos | Resultado |
|---|---|---|
| Puntuales | P01–P10 | 8 correctos; P05 y P09 con problemas |
| Generales | G01–G08 | Cobertura parcial; G01 con atribución no sustentada; G04 con lista incompleta |
| Relacionales | R01–R06 | R06 viola la condición temática; R01–R05 incompletas |
| Comparativas | C01–C06 | C01 y C02 correctas; C03, C04, C05 y C06 fallan |
| Conteos | K01–K03 | K01 y K02 correctos; K03 falla |
| Afiliaciones | A01–A04 | A01, A02 y A04 correctas; A03 falla por acrónimo |
| Desambiguación | D01–D02 | Correctas |
| Negativas | N01–N03 | Correctas, con latencia y tokens altos |
| Fuentes | F01–F02 | Fallan |
| Multi-turno | M01 | Falla el segundo turno |
| Resúmenes | S01–S02 | Omiten cifras oficiales |

**Fin del informe.**
