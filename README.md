# Arquitectura_RAG — Sistema CvLAC

Sistema de Recuperación Aumentada por Generación (RAG) que responde preguntas
sobre hojas de vida de investigadores registradas en CvLAC, como alternativa a
un buscador tradicional.

- Documento normativo del proyecto: `docs/REGLAS_PROYECTO.md`.
- Guía para clonar e instalar desde cero: `docs/GUIA_CLONACION.md`.
- Configuración del sistema: `backend/app/core/config.py` y `.env.example`.
- Plan de validación y métricas: `docs/PLAN_VALIDACION.md`.
- Conjunto base de consultas de prueba: `docs/CONJUNTO_CONSULTAS_PRUEBA.md`.
- Informe de pruebas del 2026-11-26: `docs/INFORME_PRUEBAS_2026-11-26.md`.
- Informe de correcciones y re-prueba: `docs/INFORME_CORRECCIONES_2026-11-26.md`.
- Informe de ampliación a 1.000 registros: `docs/INFORME_AMPLIACION_1000.md`.
- Informe de ajustes y umbrales (2026-11-27): `docs/INFORME_AJUSTES_2026-11-27.md`.
- Protocolo de prueba con usuarios: `docs/PROTOCOLO_PRUEBA_USUARIOS.md`.
- Estrategia de normalización, abreviaturas y acrónimos: `docs/ESTRATEGIA_NORMALIZACION_CVLAC.md`.
- Auditoría de calidad y tokens sobre B: `docs/INFORME_CALIDAD_TOKENS_2026-12-13.md`.
- Plan de migración al corpus real CvLAC: `docs/PLAN_MIGRACION_CORPUS_REAL.md`.

## Requisitos

| Herramienta | Versión usada | Necesaria para |
|---|---|---|
| Git | — | Clonar y versionar |
| Python | 3.12 | Backend, ingesta y evaluación |
| Docker + Docker Compose | Docker 29.x | Qdrant y/o stack completo |
| Clave de API de Groq (proveedor activo) o de Google (adaptador alternativo) | — | Clasificación y generación (LLM) |
| Node.js | 22 LTS (18.19+; evitar 23+) | Frontend con Vite |

> **Node 22 LTS.** Usa la versión fijada en `frontend/.nvmrc` (`nvm use` dentro
> de `frontend/`). En Node 23+ el `localStorage` global de Node interfiere con
> `jsdom` y hace fallar las pruebas de Vitest. `frontend/.npmrc` activa
> `engine-strict`, así que `npm install` se detiene con un mensaje claro si la
> versión no cumple el rango de `package.json`.

Recursos: ~2 GB de RAM libre (el modelo de embeddings `multilingual-e5-base`
corre en CPU) y ~1.1 GB de descarga inicial del modelo. En máquinas sin GPU se
recomienda instalar `torch` en build CPU antes de
`pip install -r backend/requirements.txt` para no descargar la variante CUDA
(~2.5 GB); ver `docs/GUIA_CLONACION.md`.

## Estructura

```
Arquitectura_RAG/
├── backend/
│   ├── app/                 # Backend (Clean Architecture: api → application → domain ← infrastructure)
│   ├── evaluation/          # Harness de evaluación (corpus, casos, métricas, instrumentación)
│   ├── tests/               # Suite de pruebas (unit / integration)
│   └── requirements.txt
├── data/
│   ├── sample/              # CSV de ejemplo (contrato de datos)
│   └── processed/           # Artefactos generados (corpus de evaluación, resultados) — no versionado
├── docs/                    # Documentación y reglas del proyecto
├── scripts/
│   ├── index.py             # CLI de indexación de un CSV
│   └── evaluate.py          # CLI del harness de evaluación
├── frontend/                # React 19 + Vite + TypeScript (Fase 5)
│   ├── src/
│   │   ├── components/layout|ui/
│   │   ├── features/chat/{components,hooks,services}/
│   │   ├── types/ | utils/
│   │   └── App.tsx | main.tsx
│   ├── Dockerfile           # build multi-etapa + nginx
│   └── nginx.conf
└── docker-compose.yml       # Qdrant + backend + frontend
```

## Inicio rápido

> **Sobre los datos.** El repositorio trae todo el código, la documentación y
> las pruebas, pero **no incluye el corpus CvLAC real** (solo un ejemplo mínimo
> de contrato en `data/sample/`). Para tener contenido que responder hay que
> aportar los CSV de las hojas de vida e indexarlos. Los pasos completos, con
> los prerrequisitos y los comandos exactos, están en
> `docs/GUIA_CLONACION.md`. Los comandos de abajo que citan `Nueva informacion/`
> asumen que ya copiaste localmente esos archivos.

### Modo demo: todo con Docker

```bash
git clone https://github.com/ScMateo/Arquitectura_RAG.git
cd Arquitectura_RAG

# Configura el proveedor del LLM y su API key
cp .env.example .env

# Levanta Qdrant + backend + frontend ya compilado
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:8081 (`FRONTEND_PORT` para cambiarlo) |
| API y Swagger | http://localhost:8000/docs |
| Qdrant | http://localhost:6333/dashboard |

El primer arranque descarga el modelo de embeddings (~1.1 GB) en el volumen
`hf_cache`; las ejecuciones siguientes lo reutilizan. El backend no se marca
como saludable hasta que el modelo está cargado (`EMBEDDING_WARMUP`), así que
el frontend no recibe tráfico antes de que el servicio pueda responder. Para
detener el stack: `docker compose down` (usa `-v` solo si quieres borrar
también índice y caché).

> El compose y el `.env.example` usan por defecto `cvlac_real_1000` (1.000
> hojas, 16.700 fragmentos) con la etiqueta “Muestra CvLAC · 1000
> investigadores”. Para el corpus completo usa `cvlac_researchers`. `cvlac_eval`
> se conserva para el corpus sintético y `cvlac_real_sample` para la muestra de
> 100 hojas.

**El volumen de Qdrant arranca vacío.** Antes de la primera consulta hay que
indexar el corpus una sola vez (desde la raíz, con el entorno de Python del paso
de desarrollo):

```bash
# Genera el CSV del corpus de prueba (50 investigadores)
PYTHONPATH=backend python -m evaluation.corpus

# Lo indexa en la colección que consume el backend
QDRANT_COLLECTION=cvlac_eval PYTHONPATH=backend \
  python scripts/index.py data/processed/eval_corpus.csv

# Muestra real de 100 hojas de vida, con metadatos de afiliación por cod_rh
PYTHONPATH=backend python scripts/sample_corpus.py \
  --lote "Nueva informacion/database/investigadores_lote.csv" \
  --metadata "Nueva informacion/database/investigadores.csv" \
  --output data/processed/real_sample_100.csv \
  --metadata-output data/processed/real_sample_100_metadata.csv \
  --size 100

QDRANT_COLLECTION=cvlac_real_sample \
CVLAC_METADATA_CSV=data/processed/real_sample_100_metadata.csv \
PYTHONPATH=backend python scripts/index.py data/processed/real_sample_100.csv

# Muestra ampliada de 500 (misma estratificación; ~8.500 fragmentos)
PYTHONPATH=backend python scripts/sample_corpus.py \
  --lote "Nueva informacion/database/investigadores_lote.csv" \
  --metadata "Nueva informacion/database/investigadores.csv" \
  --output data/processed/real_sample_500.csv \
  --metadata-output data/processed/real_sample_500_metadata.csv \
  --size 500

QDRANT_COLLECTION=cvlac_real_500 \
CVLAC_METADATA_CSV=data/processed/real_sample_500_metadata.csv \
PYTHONPATH=backend python scripts/index.py data/processed/real_sample_500.csv \
  --checkpoint data/processed/cvlac_real_500.checkpoint.json

# Muestra de 1000: conserva las 500 anteriores y añade 500 estratificados.
PYTHONPATH=backend python scripts/extend_sample.py \
  --lote "Nueva informacion/database/investigadores_lote.csv" \
  --metadata "Nueva informacion/database/investigadores.csv" \
  --base data/processed/real_sample_500.csv \
  --output data/processed/real_sample_1000.csv \
  --metadata-output data/processed/real_sample_1000_metadata.csv \
  --new-output data/processed/real_sample_1000_new.csv \
  --size 1000

# Reutiliza los vectores de la base y solo embebe los 500 nuevos.
python scripts/copy_collection.py \
  --source cvlac_real_500 --target cvlac_real_1000

QDRANT_COLLECTION=cvlac_real_1000 \
CVLAC_METADATA_CSV=data/processed/real_sample_1000_metadata.csv \
PYTHONPATH=backend python scripts/index.py data/processed/real_sample_1000_new.csv \
  --checkpoint data/processed/cvlac_real_1000_new.checkpoint.json

# Corpus real completo: la misma indexación por lotes con reanudación.
# Si se interrumpe, el mismo comando continúa desde la última fila completada.
PYTHONPATH=backend python scripts/index.py \
  "Nueva informacion/database/investigadores_lote.csv" \
  --checkpoint data/processed/cvlac_full.checkpoint.json

# Índice de evidencia léxica (listados temáticos sin LLM). Repetir tras indexar
# un lote nuevo; es idempotente y tarda segundos por cada 17.000 fragmentos.
python scripts/build_evidence_index.py --collection cvlac_real_1000
```

La indexación es incremental: lee el CSV fila a fila, embebe y hace *upsert*
por lotes (`--batch 256` por defecto) y guarda el progreso en el checkpoint.
La memoria no crece con el corpus. Para empezar de cero, añade `--restart`.
Al terminar, el log informa la tasa real (`fragmentos/s`).

El rendimiento de los embeddings se ajusta con `EMBEDDING_BATCH_SIZE` y
`EMBEDDING_NUM_THREADS`. Medido en este equipo (8 núcleos): lote 8 con 8 hilos
da ~2,8 fragmentos/s; los valores por defecto de la librería (lote 32, 4 hilos)
dan ~1,8. La ingesta completa de una muestra representativa quedó en
**2,38 frag/s** (679 fragmentos en 286 s), por encima del mínimo de 1,5.

> **Escala:** el modelo de embeddings corre en CPU. La muestra de 1.000
> (`cvlac_real_1000`, 16.700 fragmentos) se construyó copiando los 8.577
> vectores base y embebiendo solo 500 hojas nuevas (~2 h 14 min con la
> configuración anterior). Con el ajuste actual y ~3,4 millones de fragmentos,
> el corpus completo tardaría ~1,6 días en este equipo. Para las 17.030 hojas
> usa GPU (o un servidor de embeddings); el checkpoint permite repartir el
> trabajo en varias sesiones o máquinas. Las consultas por departamento/grupo
> no dependen del tamaño del índice: se resuelven desde el CSV de metadatos.

`CVLAC_METADATA_CSV` es opcional. Cuando se define, la ingesta une
`departamento` y `grupo_investigacion` por el `cod_rh` del `url_cvlac`, los
guarda como listas en el payload y usa el nombre canónico del CSV. Sin esa
variable el índice funciona igual, pero sin afiliación ni índice de nombres
precalculado.

### Modo desarrollo: Vite con recarga en caliente

```bash
# 1. Base vectorial
docker compose up -d qdrant

# 2. Backend
python3.12 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
PYTHONPATH=backend python -m uvicorn app.main:app --reload --port 8000

# 3. Frontend (en otra terminal)
cd frontend
npm install
npm run dev        # http://localhost:5173, proxy /api -> localhost:8000
```

> En Windows (PowerShell) usa `py -3.12 -m venv venv`, activa con
> `venv\Scripts\Activate.ps1` y exporta la variable con
> `$env:PYTHONPATH = "backend"` antes de los comandos que la requieren.

### Verificar que funciona

```bash
curl http://localhost:8000/health          # {"status":"ok"}

curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "¿Quién ha investigado sobre salud pública?"}'
```

### Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio |
| `POST` | `/api/chat` | Pregunta–respuesta (retrieval + generación) |
| `POST` | `/api/chat/stream` | Igual que `/api/chat` pero en *streaming* (SSE) |

Cuerpo de las peticiones de chat: `{"message": "...", "session_id": "opcional"}`.

### Consultas por afiliación (sin LLM)

Los departamentos y grupos se detectan cotejando la consulta contra el CSV de
metadatos; no se gasta generación en esa detección:

- “¿Qué investigadores pertenecen al grupo Biología vegetal?” → el directorio
  de metadatos devuelve todos los integrantes (hasta 30 en la respuesta) con su
  enlace a CvLAC, en milisegundos y **sin llamar al modelo**.
- “¿Qué proyectos tienen los investigadores del grupo Biología vegetal?” →
  búsqueda vectorial **filtrada por `grupos`** y por la sección `proyectos`.
- “¿Qué investigadores de Antioquia han trabajado en biodiversidad?” → filtro
  por `departamentos` combinado con la búsqueda semántica.

Los filtros usan los índices de payload de Qdrant, así que su coste no crece
con el número de fragmentos.

### Listados temáticos exhaustivos (sin LLM)

“¿Qué investigadores trabajan en cambio climático?” no puede resolverse con el
top-k vectorial: al crecer el corpus, autores relevantes quedan fuera de los
500 candidatos. El sistema mantiene un **índice de evidencia léxica** (SQLite
FTS5) con todos los fragmentos ya indexados. La consulta busca la frase exacta
(“cambio climático”, sin depender de acentos) en todo el corpus, agrupa por
autor y ordena por fuerza de la evidencia:

1. artículos, proyectos, libros y capítulos (evidencia directa);
2. otros productos y actividades de investigación;
3. formación, experiencia y eventos (solo si no hay nada mejor).

El resultado es un listado determinista, con enlace a cada hoja de vida, en
milisegundos y **0 tokens**. El tope es de 60 autores en consultas generales
(30 con extracto para afiliación + tema); si hay más, la respuesta indica
cuántos quedaron fuera. Las frases que no aparecen en ninguna hoja, ni en sus
sinónimos configurados, se rechazan con la respuesta canónica sin llamar al
modelo.

Se construye una vez por colección, sin re-embeber:

```bash
# Desde la raíz, con Qdrant en marcha
python scripts/build_evidence_index.py --collection cvlac_real_1000
```

El archivo queda en `data/processed/evidence_<colección>.sqlite` y el backend
lo detecta solo (o usa `EVIDENCE_INDEX_PATH`). El `Indexer` lo actualiza en la
misma ingesta cuando el índice existe, así que añadir hojas nuevas no exige
reconstruirlo. Referencia de escala: 16.700 fragmentos → 4,5 s y 42 MB;
334.000 fragmentos → 6 min, 760 MB y consultas de 50–450 ms.

### Nombres parciales o ambiguos (sin LLM)

Si la consulta no contiene un nombre completo indexado, se comparan sus
palabras con los nombres canónicos del CSV de metadatos:

- una única coincidencia (“Carlos Alvarez”) se usa como filtro de autor;
- varias coincidencias (“Ana Maria”) devuelven una lista de candidatos con su
  enlace CvLAC para que el usuario elija, sin gastar generación;
- sin coincidencias, se mantiene la búsqueda temática normal.

El índice de nombres se construye una vez y no depende de Qdrant.

### Frontend

Aplicación React 19 + TypeScript + Vite. Consume `/api/chat/stream` (SSE) y cae
a `/api/chat` si el stream falla antes de emitir tokens.

- **Respuestas:** Markdown saneado con `react-markdown` + `rehype-sanitize`;
  las referencias `[n]` del modelo enlazan a la hoja de vida citada (HU-10).
- **Fuentes:** tarjetas con autor, sección, departamento, grupo, extracto y
  enlace directo a la hoja de vida (HU-03 y HU-10), siempre con
  `rel="noopener noreferrer"`.
- **Suficiencia:** el backend informa `sufficient`; si es `false` no se
  presentan fuentes de una respuesta no fundamentada (HU-04-5).
- **Consumo:** cada respuesta muestra tokens y latencia; el error 429 de cuota
  del proveedor se explica con una acción de reintento.
- **Historial:** conversaciones en `localStorage` (máximo 20) y un `session_id`
  propio por conversación.
- **Estados:** carga, streaming con botón de detener, error con reintento,
  respuesta insuficiente y estado vacío con preguntas de ejemplo.
- **Diseño:** identidad visual del mockup, fuentes autoalojadas con
  `@fontsource`, responsive y accesible (foco, `aria-live`,
  `prefers-reduced-motion`).

```bash
cd frontend
npm run dev        # desarrollo en http://localhost:5173
npm run build      # verificación de tipos + build de producción
npm run lint
npm test           # Vitest + Testing Library
npm run coverage
```

### Proveedor del LLM

El sistema es agnóstico al proveedor: `ILLMProvider` tiene dos adaptadores y la
selección se hace por configuración, sin tocar dominio ni aplicación.

**Proveedor activo de la validación y del producto: Groq.** El `.env` del
proyecto fija `LLM_PROVIDER=groq` y `openai/gpt-oss-120b`; la corrida oficial
no usa Gemini.

```bash
# Groq (proveedor activo)
LLM_PROVIDER=groq
GROQ_API_KEY=...
# Opcional: segunda clave para relevo cuando se agota el cupo diario
# GROQ_API_KEY2=...
GROQ_MODEL=openai/gpt-oss-120b

# Gemini (adaptador alternativo; no se usa en la corrida oficial)
LLM_PROVIDER=gemini
GOOGLE_API_KEY=...
GEMINI_MODEL=gemini-3.8-flash
```

Solo se exige la API key del proveedor activo. Si `LLM_PROVIDER` no se define,
el valor por defecto del código es `gemini`; el stack de validación siempre lo
sobrescribe con `groq`. El adaptador de Groq usa salida JSON validada con
Pydantic y reintentos con retroceso exponencial que respetan el header
`Retry-After`.

**Relevo entre claves.** Con `GROQ_API_KEY2` definida, cuando la clave principal
agota su cupo **diario** el adaptador la bloquea (según la pista del proveedor,
entre 1 y 60 minutos), reintenta la misma petición con la alternativa y sigue
usándola. Al liberarse el bloqueo vuelve a la principal. Un 429 por minuto no
cambia de clave: se reintenta con espera fija. Si todas las claves están
agotadas, la API responde 429 con `Retry-After` y las rutas deterministas
(listados, conteos, enlaces, negativas) siguen disponibles sin cuota.

`GROQ_KEY_STRATEGY` decide cómo se usan varias claves:

- `balance` (por defecto y configuración validada): reparte las peticiones
  entre las claves disponibles. Suma los límites por minuto, así que reduce la
  latencia con usuarios concurrentes (P95 25,7 s → 11,6 s con 5 usuarios) sin
  cambiar el total de consultas por día, que es la suma de ambos cupos.
- `failover`: la principal hasta agotarla; la alternativa solo entra cuando
  hace falta. Alarga el cupo diario en el tiempo.

### Optimización de tokens

Para que cada pregunta gaste lo mínimo necesario, el pipeline hace la mayor
parte del trabajo sin llamar al LLM:

- **Analizador determinista de consultas** (`IQueryAnalyzer`): clasifica la
  intención (nombre/s, sección, negación, multi-tema) por reglas sobre el índice
  de investigadores, en vez de una llamada al LLM. Se elimina así una llamada por
  pregunta.
- **Recuperación multi-tema**: las consultas relacionales ("X y además Y") se
  recuperan por cada tema y se re-ordenan por cobertura, manteniendo acotado el
  contexto final (`top_k_final`).
- **Cortocircuito sin contexto**: si no se recupera nada, se devuelve una
  respuesta canónica sin gastar generación.
- **Rutas deterministas (0 tokens)**: conteos, comparaciones, enlaces CvLAC,
  integrantes de grupos/departamentos, desambiguación de nombres y listados
  temáticos (índice de evidencia) se responden con datos, sin LLM.
- **Negativas verificadas**: si la frase temática (y sus sinónimos) no aparece
  en ninguna hoja, se rechaza con la respuesta canónica en milisegundos. Antes
  se generaba una respuesta de ~4.200 tokens para rechazarla.
- **Contabilidad de tokens**: `ChatResponse.usage` (y el evento `done` del
  streaming) reporta `prompt_tokens` y `completion_tokens` de cada respuesta.
- **Contexto acotado en generación**: se envían como máximo
  `GENERATION_CONTEXT_CHUNKS=8` fragmentos al LLM (`top_k_final=15` se conserva
  para las métricas de recuperación), con `MAX_CONTEXT_TOKENS=3000` y
  `MAX_OUTPUT_TOKENS=1500`. En la muestra generativa de B esto redujo el prompt
  entre 23 % y 31 % sin perder los hechos esperados.

El LLM solo interviene para generar la respuesta final a partir del contexto
recuperado. En la batería funcional de 45 casos (muestra de 1.000), 34 se
resuelven con 0 tokens y el total consumido es ≈ 25.300. En la auditoría de B,
47 casos deterministas se resolvieron con **0 tokens**; la muestra generativa
pasó 8/8 y el contexto acotado redujo el consumo. La evidencia está en
`docs/INFORME_CALIDAD_TOKENS_2026-12-13.md`, `docs/RESULTADOS_OPTIMIZACION.md`
y `docs/INFORME_AJUSTES_2026-11-27.md`.

## Calidad y pruebas

```bash
# Pruebas (desde backend/, el pytest.ini fija pythonpath=.)
cd backend && python -m pytest && cd ..

# Lint y tipado (desde la raíz)
ruff check backend/app backend/evaluation
cd backend && mypy app evaluation && cd ..

# Frontend (desde frontend/)
npm run lint && npm run build && npm test
```

Las pruebas de integración requieren un Qdrant en ejecución y se omiten
automáticamente si no está disponible. Los umbrales de calidad son los de
`docs/REGLAS_PROYECTO.md` (cobertura ≥ 80 % en `domain` y `application`).

## Evaluación

El `docs/PLAN_VALIDACION.md` v2.0 define la validación del producto final:
métricas de recuperación, generación, rendimiento, recursos, comportamiento
funcional y experiencia de usuario, con umbrales mínimos y compuertas de
aceptación. La evidencia de aceptación se toma sobre un conjunto independiente
de la muestra de 1.000 usada para desarrollo.

El harness `backend/evaluation/` mide recuperación, generación y desempeño sobre
el corpus sintético de 50 investigadores y 40 casos. Para el corpus real ya
están en el repositorio:

- `scripts/validate_functional.py`: batería funcional de 45 casos contra la API.
- `scripts/check_links.py`: valida HTTP y `cod_rh` de los enlaces CvLAC.
- `scripts/load_test.py`: prueba de carga con usuarios concurrentes.
- `scripts/sample_acceptance.py`: genera el conjunto de aceptación B.
- `scripts/build_acceptance_cases.py`: borrador de los 60 casos y plantillas.
- `scripts/evaluate_acceptance.py`: recuperación sobre una colección real.

### Conjunto de aceptación B

El conjunto B está construido en `data/eval/acceptance/`: 200 investigadores
base (sin solape con la muestra de 1.000) + 20 de suplemento de homónimos, 219
únicos. La colección `cvlac_acceptance` tiene 3.296 puntos y su índice de
evidencia 3.296 fragmentos. El estado, los hashes y la representatividad están
en `docs/INFORME_ACEPTACION_B.md`.

Los 60 casos están congelados en `data/eval/cases_acceptance.v1.jsonl`; el
borrador anterior se conserva como historial. La anotación humana y el paquete
ciego de A2 están en `data/eval/annotation/`. La guía está en
`docs/GUIA_ANOTACION_ACEPTACION.md`.

La extensión del harness para leer los casos reales (`--cases`, `--judge-only`)
y el cierre de los qrels siguen especificados en el §9.2 y el §9.4 del plan.

```bash
# Corrida completa (requiere cuota de la API del LLM)
PYTHONPATH=backend python scripts/evaluate.py

# Con el juez LLM de generación (faithfulness / relevancy / correctness)
PYTHONPATH=backend python scripts/evaluate.py --judge

# Subconjunto estratificado (p. ej. 2 casos por tipo = 10 casos), útil con la cuota gratuita
PYTHONPATH=backend python scripts/evaluate.py --per-kind 2

# Lote por IDs (sin repetir casos ya ejecutados)
PYTHONPATH=backend python scripts/evaluate.py \
  --provider groq --judge --skip-index --delay 35 \
  --only P3,P4,G3,G4,R3,R4,C3,C4,N3,N4

# Lote secuencial sobre el conjunto completo
PYTHONPATH=backend python scripts/evaluate.py --offset 10 --limit 10

# Con proveedor Groq y pausas para respetar el límite de tokens por minuto
PYTHONPATH=backend python scripts/evaluate.py \
  --provider groq --per-kind 2 --judge --delay 35 --skip-index

# Modo offline sin cuota (LLM simulado): valida la mecánica y las métricas de recuperación
PYTHONPATH=backend python scripts/evaluate.py --stub-llm
```

Opciones: `--corpus`, `--output`, `--collection`, `--judge`, `--per-kind`,
`--only`, `--offset`, `--limit`, `--thresholds`, `--stub-llm`, `--provider`,
`--delay`, `--skip-index`. Los resultados se escriben en
`data/processed/evaluation_results.csv`.

> **Cuota de la API.** El proveedor activo es Groq: el nivel gratuito de
> `openai/gpt-oss-120b` ofrece ≈ 1.000 solicitudes/día y 8.000 tokens/minuto;
> con `--delay` se evita el error 429 y el límite diario (TPD) se reporta sin
> reintentar. El nivel gratuito de `gemini-3.8-flash` (≈ 20 solicitudes/día) solo
> aplica si se cambia de adaptador; cada caso consume 2 llamadas (sin juez) o 3
> (con juez).

## Datos

El sistema consume un CSV con el contrato de 23 columnas separadas por `|`
(UTF-8 sin BOM). Detalles y obligatoriedad de columnas en
`docs/REGLAS_DATOS_CSV.md`. `data/sample/investigadores.csv` es un ejemplo
mínimo; `backend/evaluation/corpus.py` genera el corpus sintético de evaluación.

## Notas

- **Nunca** subas `.env` al repositorio: ya está en `.gitignore`. Usa
  `.env.example` como plantilla.
- Todo PR debe referenciar una Historia de Usuario (HU) y pasar
  `ruff`, `mypy` y `pytest` (checklist en `docs/REGLAS_PROYECTO.md` §11).
- El historial del backend vive en memoria por `session_id`: al reiniciar el
  servicio se pierde el contexto conversacional, aunque el frontend conserve la
  transcripción en `localStorage`.
