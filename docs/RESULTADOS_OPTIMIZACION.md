# Resultados de la Optimización del Consumo de Tokens

Documento de evidencia. Recoge la medición que sustenta la propuesta de valor
del sistema: **reducir de forma notoria el número de tokens por consulta
manteniendo la calidad de las respuestas**. Sirve de comprobante ante un comité
evaluador de que el proyecto ofrece una alternativa más eficiente en costo
frente a un RAG que delega la clasificación de la consulta en el LLM.

Los métodos seleccionados se justifican en `METODOS_OPTIMIZACION.md`; aquí se
reporta su efecto medido sobre el subconjunto de validación con el proveedor
alternativo Groq (`openai/gpt-oss-120b`).

## 1. Propuesta de valor

El sistema hace con reglas deterministas todo lo que no exige comprensión del
lenguaje (clasificar la intención, detectar investigadores, secciones y temas,
recuperar y re-ordenar evidencia) y reserva el modelo de lenguaje **únicamente
para generar la respuesta final**. Con ello:

- se **elimina una llamada completa al LLM por pregunta** (la clasificación);
- el contexto enviado al modelo permanece **acotado** (`top_k_final`), incluso
  en consultas relacionales;
- la **calidad es igual o superior** a la línea base (misma medición, mismo
  corpus, mismo juez).

## 2. Técnicas implementadas

| Técnica | Qué hace | Efecto medido |
|---|---|---|
| Analizador determinista de consultas (`IQueryAnalyzer`) | Clasifica tipo, nombres, sección, negación y multi-tema por reglas sobre el índice de autores | Clasificación de ≈ 800 ms (1 llamada LLM) a ≈ 2.7 ms (0 tokens) |
| Recuperación multi-tema | En consultas "X y además Y" recupera por cada tema y ordena por cobertura | Correctitud relacional 0.71 → 1.00 (R1/R2) |
| Cortocircuito sin contexto | Si no hay nada que responder, devuelve respuesta canónica sin generación | 0 tokens en preguntas sin evidencia |
| Contabilidad de tokens | Registra `prompt_tokens`/`completion_tokens` por respuesta | Verificación objetiva del gasto |
| Detección de sección en plural | Re-ranker reconoce "proyecto**s**", "artículo**s**", etc. | nDCG puntual P2 0.43 → 1.00 |

## 3. Reducción de tokens por pregunta

| Flujo | Antes | Después | Reducción de llamadas |
|---|---|---|---|
| Sin juez (producción) | 2 llamadas (clasificar + generar) | 1 llamada (generar) | −50 % |
| Con juez (evaluación) | 3 llamadas (clasificar + generar + juzgar) | 2 llamadas (generar + juzgar) | −33 % |

Además, la llamada eliminada aportaba sus propios tokens de entrada y salida;
ahora la clasificación es de costo nulo.

## 4. Evidencia de calidad (10 casos, mismo corpus, con juez)

Comparación directa antes/después de los cambios, sobre el mismo subconjunto
de 10 casos (2 por tipo) y el mismo proveedor y juez.

| Métrica | Antes | Después | Δ |
|---|---|---|---|
| nDCG@10 | 0.582 | 0.686 | +0.104 |
| MRR@10 | 0.592 | 0.733 | +0.142 |
| Recall de autores@10 | 0.675 | 0.700 | +0.025 |
| Cobertura de autores | 0.886 | 0.940 | +0.053 |
| Faithfulness | 0.968 | 0.975 | +0.007 |
| Relevancy | 0.955 | 0.990 | +0.035 |
| Correctness | 0.868 | 0.925 | +0.057 |
| Rechazo en negativas | 1.000 | 1.000 | = |

Mejoras puntuales relevantes:

- Relacionales (R1, R2): correctitud 0.75 / 0.67 → **1.00**; R1 nDCG 0.39 → 0.80.
- Puntual P2 (sección en plural): nDCG 0.43 → **1.00**.
- Puntuales P1, comparativas y negativas: sin cambios (1.00).

La única oscilación a la baja (G2, correctitud 0.59 → 0.45) se verificó como
**ruido de generación/juez** y no como regresión: la respuesta lista los mismos
investigadores y solo cambia el formato (lista vs. tabla).

## 5. Salvedades

- N = 10 casos; el proveedor alternativo Groq y el juez son el **mismo modelo**
  (`gpt-oss-120b`), por lo que existe sesgo de autopreferencia en las métricas
  de generación.
- **Modelo de razonamiento.** `openai/gpt-oss-120b` es un modelo que "piensa"
  antes de responder: los tokens de razonamiento cuentan dentro de
  `completion_tokens` (≈ 500 por consulta). Esto encarece cada respuesta y
  hace inviable acotar la salida con un `max_tokens` bajo (se consume en el
  razonamiento y la respuesta queda vacía). Para minimizar tokens en producción
  conviene evaluar un modelo **sin razonamiento** (p. ej. `qwen/qwen3.8-27b`) o
  desactivar el razonamiento si el proveedor lo permite.
- La corrida oficial de la tesis usa el proveedor activo Groq (`openai/gpt-oss-120b`);
  estas cifras son preliminares y de validación funcional.
- El corpus sintético asigna el tema "salud pública" por presencia del término
  en el texto, incluido el **nombre de revista** ("Revista de Salud Pública"),
  lo que infla los autores relevantes de las consultas relacionales y penaliza
  su correctitud. Corregido en `evaluation/corpus.py` (las revistas de salud
  solo se usan para artículos de ese tema).
