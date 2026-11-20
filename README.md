# Arquitectura_RAG — Sistema CvLAC

Sistema de Recuperación Aumentada por Generación (RAG) que responde preguntas
sobre hojas de vida de investigadores registradas en CvLAC, como alternativa a
un buscador tradicional.

- Documento normativo del proyecto: `docs/REGLAS_PROYECTO.md`.
- Guía para clonar e instalar desde cero: `docs/GUIA_CLONACION.md`.
- Configuración del sistema: `backend/app/core/config.py` y `.env.example`.
- Plan de validación y métricas: `docs/PLAN_VALIDACION.md`.
- Plan de migración al corpus real CvLAC: `docs/PLAN_MIGRACION_CORPUS_REAL.md`.

## Requisitos

| Herramienta | Versión usada | Necesaria para |
|---|---|---|
| Git | — | Clonar y versionar |
| Python | 3.12 | Backend, ingesta y evaluación |
| Docker + Docker Compose | Docker 29.x | Qdrant y/o stack completo |
| Clave de API de Google (Gemini) o de Groq | — | Clasificación y generación (LLM) |
| Node.js | 18.19+ (desarrollo) | Frontend con Vite |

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
`hf_cache`; las ejecuciones siguientes lo reutilizan. Para detener el stack:
`docker compose down` (usa `-v` solo si quieres borrar también índice y caché).

> El compose usa `QDRANT_COLLECTION=cvlac_real_sample` (muestra real de 100
> hojas de vida). Cambia a `cvlac_researchers` cuando el corpus completo esté
> indexado; `cvlac_eval` se conserva para comparar contra el corpus sintético.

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

# Corpus real completo (cuando se indexe en GPU): usa la colección cvlac_researchers
PYTHONPATH=backend python scripts/index.py "Nueva informacion/database/investigadores_lote.csv"
```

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

```bash
# Gemini (por defecto)
LLM_PROVIDER=gemini
GOOGLE_API_KEY=...
GEMINI_MODEL=gemini-3.8-flash

# Groq (nivel gratuito con límite alto; útil para pruebas de usuario)
LLM_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
```

Solo se exige la API key del proveedor activo. El adaptador de Groq usa salida
JSON validada con Pydantic y reintentos con retroceso exponencial que respetan
el header `Retry-After`.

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
- **Contabilidad de tokens**: `ChatResponse.usage` (y el evento `done` del
  streaming) reporta `prompt_tokens` y `completion_tokens` de cada respuesta.

El LLM solo interviene para generar la respuesta final a partir del contexto
recuperado. La medición del ahorro de tokens y de la paridad de calidad está en
`docs/RESULTADOS_OPTIMIZACION.md`.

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

El harness mide recuperación, generación y desempeño sobre un corpus sintético
de 50 investigadores y 40 casos (ver `docs/PLAN_VALIDACION.md`).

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

> **Cuota de la API.** El nivel gratuito de `gemini-3.8-flash` permite ≈ 20
> solicitudes por día y cada caso consume 2 (sin juez) o 3 (con juez). Para la
> corrida completa de 40 casos se requiere una clave con facturación habilitada.
> Como alternativa gratuita, Groq ofrece ~1000 solicitudes/día y 8000
> tokens/minuto para `openai/gpt-oss-120b`; con `--delay` se evita el error 429.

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
