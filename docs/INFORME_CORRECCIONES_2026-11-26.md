# Informe de Correcciones y Re-prueba — 2026-11-26

> **Alcance:** correcciones posteriores al informe `INFORME_PRUEBAS_2026-11-26.md`.
> **Corpus:** `cvlac_real_500` (500 hojas, 8.577 fragmentos).
> **Objetivo:** corregir los fallos S1/S2 y reducir tokens por consulta sin hardcodear investigadores.
> **Resultado:** los fallos funcionales críticos quedaron corregidos. La cobertura general mejora, salvo G02, que sigue por debajo del 0,80.

---

## 1. Resumen

Se intervinieron las capas deterministas, no el entrenamiento del LLM:

- Prioridad de secciones para libros y formación complementaria.
- Conteos y comparaciones respondidos sin LLM.
- Enlaces de hoja de vida respondidos sin LLM.
- Acrónimos de grupos derivados de los metadatos.
- Listados de afiliación + tema desde la hoja completa de cada integrante.
- Consultas generales por tema resueltas con recuperación y listado determinista.
- Multi-turno con herencia de sección e intención de conteo.
- Resúmenes con cifras oficiales inyectadas.
- Recuperación general con sinónimos, diversidad de autores y hasta 500 candidatos.

La regla de diseño es: **el LLM redacta; el sistema cuenta, filtra, verifica y cita**.

---

## 2. Correcciones aplicadas

| Problema anterior | Corrección | Archivo principal |
|---|---|---|
| “Libros” activaba también “artículos” por “publicado” | Prioridad de sección: una palabra fuerte descarta las débiles y las frases contenidas | `core/constants.py`, `deterministic_analyzer.py` |
| “Formación complementaria” competía con “formación académica” | La sección específica gana sobre la genérica | `deterministic_analyzer.py` |
| Comparaciones “quién ha realizado más” no producían conteo | Se amplió la detección de intención y se responde sin LLM | `answer_support.py`, `chat_use_case.py` |
| Conteo de libros incorrecto | `RecordCounter` + respuesta determinista + sección única | `answer_support.py`, `record_counter.py` |
| Enlaces rechazados | Intención “enlace/URL/hoja de vida” resuelta desde metadatos | `chat_use_case.py` |
| “GAIA” no resolvía | Alias de grupo derivados de paréntesis y prefijo en los metadatos | `metadata_repository.py` |
| R06 devolvía todo el grupo | Listado temático determinista por integrante y evidencia | `chat_use_case.py`, `affiliation_directory.py` |
| Multi-turno perdía el conteo | Herencia de sección e intención del turno anterior | `chat_use_case.py` |
| Resúmenes sin cifras | `summary_facts` inyecta artículos, proyectos y libros | `answer_support.py` |
| Consultas generales con poca cobertura | Sinónimos, diversidad por autor y 500 candidatos; listado determinista | `retrieval_service.py`, `chat_use_case.py` |
| Prompt podía inventar títulos o temas | Instrucción explícita de no inferir temas y no inventar títulos | `generation_service.py` |

---

## 3. Resultados antes y después

| Caso | Antes | Después | Tokens después |
|---|---|---|---|
| K03 libros de Olga | 8 libros | **11 libros** | 0 |
| C03 proyectos Elena vs Raúl | 8 vs 2 | **68 vs 52; gana Elena** | 0 |
| C04 proyectos Orlando vs Liliana | Rechazo | **45 vs 29; gana Orlando** | 0 |
| C05 libros Olga vs Jorge | “Jorge no tiene libros” | **11 vs 9; gana Olga** | 0 |
| C06 libros Carlos vs Sandra | “Sandra 8 > Carlos 3” | **Carlos 15 > Sandra 7** | 0 |
| F01 enlace de Elena | Rechazo | **URL con `cod_rh=0000009962`** | 0 |
| F02 enlace de Olena | Rechazo | **URL con `cod_rh=0000757896`** | 0 |
| P05 formación complementaria | Rechazo | **Lista la sección correcta** | 914 prompt / 860 salida |
| A03 grupo GAIA | Rechazo | **7 integrantes** | 0 |
| R06 grupo Humboldt + educación | 5 integrantes, 2 sin evidencia | **5 con evidencia en proyectos, formación o asesorías** | 0 |
| M01 “¿Y Olena?” | 7 artículos | **126 artículos** | 0 |
| S01 resumen de Elena | Sin totales | **314 artículos, 68 proyectos, 9 libros** | 971 / 253 |
| G01 biodiversidad | Atribución no sustentada | **20 de 22 autores de referencia; sin Alba Lucy** | 0 |

**Ejemplos de ahorro:** K03 pasó de 4.493 a 0 tokens de prompt; C03 de 3.687 a 0; F01 de 1.754 a 0; G01 de 3.953 a 0.

---

## 4. Cobertura de consultas generales y relacionales

Sobre las listas candidatas del registro de consultas:

| Consulta | Cobertura | Estado |
|---|---:|---|
| G01 Biodiversidad | 20/22 (0,909) | Cumple |
| G02 Salud pública | 16/24 (0,667) | **No cumple 0,80** |
| G03 Inteligencia artificial | 6/6 (1,000) | Cumple |
| G04 Aprendizaje automático | 3/3 (1,000) | Cumple |
| G05 Cambio climático | 11/11 (1,000) | Cumple |
| G06 Biotecnología | 16/20 (0,800) | Cumple en el límite |
| G07 Cáncer | 15/15 (1,000) | Cumple |
| G08 Salud mental | 9/10 (0,900) | Cumple |
| R01–R06 | 100 % de la lista mínima | Cumple, con autores adicionales |

**Lectura:** las consultas generales ya no dependen del LLM ni de su latencia. La cobertura se calcula sobre listas candidatas; G02 sigue por debajo del umbral y requiere anotación o un índice de texto completo. Las listas amplias pueden incluir autores con menciones incidentales, que el qrels debe depurar.

---

## 5. Rendimiento y tokens

| Tipo de consulta | Antes | Después |
|---|---|---|
| Conteos | 1–32 s, 3.000–5.000 tokens | **0,02–0,17 s, 0 tokens** |
| Comparaciones | 18–34 s, 3.700–5.000 tokens | **0,02–0,09 s, 0 tokens** |
| Enlaces | 12–30 s, 1.700–4.400 tokens | **0,01–0,04 s, 0 tokens** |
| Afiliaciones | 0,02 s, 0 tokens | **0,02–0,04 s, 0 tokens** |
| Relacionales | 17–30 s, 3.000–4.600 tokens | **0,1–0,7 s, 0 tokens** |
| Generales | 19–36 s, 3.200–4.600 tokens | **0,2–0,5 s, 0 tokens** |

En la corrida final, **31 de 45 consultas quedaron en 0 tokens**. Solo las consultas puntuales, los listados de libros/formación y los resúmenes siguen usando generación.

La cuota gratuita de Groq se agotó durante la tanda de generación (429 en P02–P04, P06–P10, D02 y N01–N03). Esos casos ya habían pasado en corridas anteriores; no son fallos de la aplicación.

---

## 6. Qué sigue pendiente

1. **G02 salud pública:** 0,667 de cobertura. Opciones: anotar el qrels para retirar falsos positivos o añadir un índice de texto completo en Qdrant para buscar la frase en todo el corpus.
2. **Listas generales largas:** hasta 30 autores con extractos. En la interfaz conviene agrupar o plegar.
3. **P09 listado de libros:** la sección ya es correcta; el prompt prohíbe títulos genéricos, pero falta revalidar con cuota.
4. **Precisión relacional:** las listas R01–R06 incluyen autores con evidencia en secciones distintas. El qrels debe decidir si esas evidencias cuentan.
5. **Negativas N01/N02:** siguen gastando una generación antes de rechazar. Se puede añadir un cortocircuito por ausencia de frase.
6. **Arnés de aceptación:** siguen faltando `--cases`, `--judge-only`, `check_links.py`, `load_test.py` y `analyze_results.py`.
7. **Conjunto B, qrels, usuarios y escala:** no ejecutados.

---

## 7. Escalabilidad a nuevos registros

Las correcciones no contienen nombres de los 500:

- Las secciones se resuelven por reglas y nombres de columna.
- Los acrónimos se extraen de los metadatos (`(GAIA)`, `CICOSVIDA:`).
- Los conteos salen de `RecordCounter` sobre los fragmentos indexados.
- Los integrantes salen del CSV de metadatos por `cod_rh`.
- Las consultas generales usan recuperación y frases temáticas.
- Los límites son configurables: `GENERAL_RETRIEVAL_LIMIT`, `AFFILIATION_THEME_MAX_MEMBERS`, `MAX_THEME_LISTED`, `DEFAULT_CONTEXT_CHUNKS`.

Al agregar registros hay que reindexar y refrescar los metadatos. Si se agrega una sección nueva al CSV, se registra en `SECTION_KEYWORDS`; no se programa un caso por investigador.

---

## 8. Verificación técnica

- `ruff check backend/app backend/tests`: correcto.
- `mypy backend/app backend/evaluation`: correcto en 82 archivos.
- `pytest backend/tests`: suite completa en verde, incluidas las pruebas nuevas de secciones, alias, conteos, comparaciones, enlaces, multi-turno y listados temáticos.
- Docker: Qdrant, backend y frontend `healthy`; `/health` responde `{"status":"ok"}`.
- Frontend: sin cambios; se mantiene la corrida previa con `lint`, `build` y 99 pruebas en verde.

---

## 9. Veredicto

**Los defectos S1/S2 identificados están corregidos.** El sistema ya responde correctamente conteos, comparaciones, enlaces, afiliaciones, acrónimos, multi-turno y listados relacionales, con cero tokens en la mayoría de esos casos.

Queda una brecha de calidad en **G02 (salud pública)** y la validación formal sobre el conjunto B. No se declara todavía el corte final.

---

## 10. Artefactos

- `data/processed/validation_20261126_after_fixes.json`
- `data/processed/validation_20261126_batch2.json`
- `data/processed/validation_20261126_final.json` (incluye los 429 por cuota)
- `docs/INFORME_PRUEBAS_2026-11-26.md` (línea base anterior)
- `docs/CONJUNTO_CONSULTAS_PRUEBA.md` (consultas y listas de referencia)

**Fin del informe.**
