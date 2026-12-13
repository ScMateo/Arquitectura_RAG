# Auditoría de calidad y tokens sobre el conjunto B

> **Fecha:** 2026-12-13
> **Corpus:** `cvlac_acceptance` (219 investigadores; 3.296 puntos)
> **Casos:** `data/eval/cases_acceptance.v1.jsonl` (60, congelados)
> **SHA-256 de los casos:** `9f89a1775f9572d8…`
> **Objetivo:** verificar respuestas correctas, citas, enlaces y consumo de tokens antes de la aceptación final.

---

## 1. Resumen

| Bloque | Resultado |
|---|---|
| Casos deterministas auditados | **47/47** correctos |
| Tokens en rutas deterministas | **0** |
| Latencia determinista media / máxima | 24,3 ms / 266,1 ms |
| Muestra generativa | **8/8** correcta |
| Tokens muestra original | 28.768 (media 3.596) |
| Tokens muestra compacta | 23.387 (media 2.923; −18,7 %) |
| Reducción final en 3 casos comparables | **23–31 %** |
| Pruebas | 289 pasan, 5 omitidas |
| `ruff` / `mypy` | Sin errores |
| Docker (UTF-8): conteo / enlace | 11 libros con **0 tokens** / enlace con **0 tokens** |
| Docker: configuración | contexto 3000, salida 1500, 9 alias cargados |

La auditoría detectó dos discrepancias reales en las afiliaciones B-A03 y B-A04:
se habían construido sobre las 200 hojas base, mientras la colección indexada
tiene 219 (base + suplemento). Se corrigió el generador y se re-congeló v1 antes
de que A1 empezara.

---

## 2. Auditoría determinista

Se ejecutaron los 60 casos con `scripts/audit_acceptance.py`. Las rutas
deterministas no llaman al LLM:

| Tipo | Casos | Resultado |
|---|---:|---|
| Conteo | 4 | Correctos, 0 tokens |
| Comparativa | 6 | Correctos, 0 tokens |
| Afiliación | 4 | Correctos, 0 tokens |
| Fuente/enlace | 2 | Correctos, 0 tokens |
| Negativa | 6 | Rechazo correcto, 0 tokens |
| Acrónimo | 3 | Correctos, 0 tokens |
| Desambiguación | 4 | Correctos, 0 tokens |
| General | 8 | Al menos un candidato y fuentes, 0 tokens |
| Relacional | 6 | Al menos un candidato y fuentes, 0 tokens |
| Multi-turno | 4 | Dos turnos correctos, 0 tokens |
| Puntual | 10 | Omitidos: requieren LLM |
| Resumen | 3 | Omitidos: requieren LLM |

Comprobaciones aplicadas:

- cifras exactas en conteos, comparativas y resúmenes;
- número de integrantes en afiliaciones;
- URL con `cod_rh` en enlaces y fuentes;
- rechazo canónico en negativas;
- candidatos en desambiguación y acrónimos;
- citas `[n]` dentro del rango de `sources`;
- todas las fuentes con `cod_rh`.

### Corrección de universo

Las afiliaciones se calculan ahora sobre **219** investigadores indexados, no
sobre 200. La app devuelve:

- CUNDINAMARCA: 17 investigadores.
- ANTIOQUIA: 13 investigadores.

Los casos se actualizaron y la auditoría determinista quedó en 47/47.

---

## 3. Muestra generativa

Se ejecutaron 8 casos: 5 puntuales y 3 resúmenes.

### Configuración original

| Caso | Tokens | Prompt | Salida | Fuentes |
|---|---:|---:|---:|---:|
| B-P01 | 1.102 | — | — | 1 |
| B-P02 | 4.257 | — | — | 8 |
| B-P03 | 2.578 | — | — | 2 |
| B-P04 | 896 | — | — | 1 |
| B-P05 | 6.832 | — | — | 11 |
| B-S01 | 4.617 | — | — | 5 |
| B-S02 | 5.430 | — | — | 6 |
| B-S03 | 3.056 | — | — | 7 |
| **Total** | **28.768** | | | |

Media: **3.596 tokens** por consulta. El prompt dominaba el consumo; la salida
era secundaria.

### Configuración compacta

Se probó `TOP_K_FINAL=8`, `MAX_CONTEXT_TOKENS=3000` y `MAX_OUTPUT_TOKENS=1500`:

| Caso | Tokens | Prompt | Salida | Fuentes |
|---|---:|---:|---:|---:|
| B-P01 | 1.052 | 765 | 287 | 1 |
| B-P02 | 3.119 | 2.693 | 426 | 8→6 |
| B-P03 | 2.512 | 1.380 | 1.132 | 2 |
| B-P04 | 883 | 661 | 222 | 1 |
| B-P05 | 5.081 | 4.173 | 908 | 11→8 |
| B-S01 | 3.715 | 3.062 | 653 | 5 |
| B-S02 | 3.738 | 3.465 | 273 | 6→3 |
| B-S03 | 3.287 | 2.405 | 882 | 7 |
| **Total** | **23.387** | | | |

8/8 correctos. Reducción global: **−18,7 %**. En los casos con más contexto
(P02, P05, S02) la reducción fue de **23–31 %**.

### Configuración final adoptada

Para no degradar las métricas de recuperación, `top_k_final` se mantiene en
**15**; el recorte a 8 se aplica solo al contexto que se envía al LLM:

| Parámetro | Valor |
|---|---:|
| `TOP_K_FINAL` (recuperación) | 15 |
| `GENERATION_CONTEXT_CHUNKS` (LLM) | **8** |
| `MAX_CONTEXT_TOKENS` | **3000** |
| `MAX_OUTPUT_TOKENS` | **1500** |

Verificación final en 3 casos comparables:

| Caso | Original | Final | Reducción |
|---|---:|---:|---:|
| B-P02 | 4.259 | 3.263 | 23 % |
| B-P05 | 7.254 | 5.084 | 30 % |
| B-S02 | 5.517 | 3.819 | 31 % |

Los tres pasaron las comprobaciones de suficiencia, cifras, citas y fuentes.

---

## 4. Qué se comprobó y qué no

### Comprobado

- Cifras exactas contra `RecordCounter` en conteos, comparativas y resúmenes.
- Afiliaciones contra el CSV de metadatos.
- Enlaces con `cod_rh`.
- Rechazo canónico en negativas.
- Citas dentro del rango de fuentes.
- Respuestas no vacías y suficientes en puntuales.
- 0 tokens en todas las rutas deterministas.

### No comprobado todavía

- Corrección semántica completa de las respuestas generativas: el auditor
  verifica hechos y citas, no sustituye al juez ni a la anotación humana.
- Qrels finales de general/relacional: la auditoría usa la lista de candidatos.
- Repeticiones de generación para V-O04.
- Enlaces de las 219 hojas: se verificará con `scripts/check_links.py`.

---

## 5. Cambios de código

| Archivo | Cambio |
|---|---|
| `backend/app/core/constants.py` | `GENERATION_CONTEXT_CHUNKS = 8` |
| `backend/app/application/use_cases/chat_use_case.py` | Recorta a 8 fragmentos en generación; la recuperación sigue en 15 |
| `backend/app/core/config.py` | `max_context_tokens=3000`, `max_output_tokens=1500` |
| `backend/tests/unit/test_chat_use_case.py` | Prueba de recorte de contexto |
| `scripts/audit_acceptance.py` | Auditoría de v1, tokens, citas y fuentes |
| `scripts/build_acceptance_cases.py` | Afiliaciones sobre 219; protección contra sobrescribir anotaciones |
| `scripts/prepare_a2_package.py` | Protección del paquete A2 |
| `backend/app/api/dependencies.py` | Carga alias de acrónimos institucionales en consulta |
| `data/processed/acronym_aliases.json` | 9 entradas de alta confianza (8 instituciones) |

---

## 6. Próximos pasos

1. Ejecutar la muestra generativa completa de 60 casos cuando los qrels estén
   anotados.
2. Verificar los 219 enlaces con `scripts/check_links.py`.
3. Medir repeticiones y V-O04 con la configuración final.
4. Ampliar el catálogo de alias en `AcronymNormalizer`; la integración inicial
   de 9 entradas ya está activa en consulta (HU-09).
5. Actualizar la app Docker con la configuración compacta y repetir el smoke.

---

**Fin del informe.**
