# Guía de clonado e instalación desde cero

Cómo replicar el proyecto en una máquina nueva sin perder ninguno de los
avances. El repositorio contiene **todo el código, la documentación y las
pruebas**; los **datos del corpus CvLAC no se versionan** y hay que aportarlos
por separado (ver «Datos del corpus»).

## 1. Prerrequisitos

| Herramienta | Versión | Necesaria para |
|---|---|---|
| Git | cualquiera reciente | Clonar y versionar |
| Python | 3.12 | Backend, ingesta y evaluación |
| pip + venv | incluidos en Python | Entorno aislado del backend |
| Node.js | 22 LTS (18.19+; evitar 23+) | Frontend (Vite + React 19) |
| Docker + Compose | 24+ | Qdrant (y, opcional, el stack completo) |
| Clave de API de un LLM | Groq (activo) o Gemini (alternativo) | Clasificación/generación |

Qdrant puede correr como contenedor Docker **o** como binario nativo; Docker no
es obligatorio para el backend si ya hay un Qdrant disponible. El modelo de
embeddings (`intfloat/multilingual-e5-base`) corre en CPU y descarga ~1.1 GB la
primera vez.

**Node:** usa Node 22 LTS (`cd frontend && nvm use`, versión fijada en
`frontend/.nvmrc`). Node 23+ activa un `localStorage` global que choca con
`jsdom` y hace fallar las pruebas de Vitest, aunque la aplicación compile.

## 2. Clonar

```bash
git clone https://github.com/ScMateo/Arquitectura_RAG.git
cd Arquitectura_RAG
```

## 3. Backend

```bash
python3.12 -m venv venv
source venv/bin/activate            # Windows PowerShell: venv\Scripts\Activate.ps1

# (Opcional pero recomendado) instala torch en build CPU para no descargar
# la variante CUDA (~2.5 GB) que trae sentence-transformers por defecto.
pip install --index-url https://download.pytorch.org/whl/cpu torch

pip install -r backend/requirements.txt
```

`backend/requirements.txt` está fijado a versiones exactas y cubre API, Qdrant,
embeddings, LLM (Gemini y Groq), pandas y las herramientas de calidad
(`ruff`, `mypy`, `pytest`, `pytest-cov`, `psutil`).

## 4. Configuración (`.env`)

```bash
cp .env.example .env
```

Edita `.env` y define al menos:

```dotenv
LLM_PROVIDER=groq            # proveedor activo (o gemini como alternativo)
GROQ_API_KEY=...             # o GOOGLE_API_KEY=... si usas Gemini
QDRANT_URL=http://localhost:6333
QDRANT_COLLECTION=cvlac_real_sample
```

El resto de variables tiene valores por defecto razonables (ver
`.env.example`). **Nunca** subas `.env`: ya está en `.gitignore`.

## 5. Qdrant

Opción A, con Docker (recomendada):

```bash
docker compose up -d qdrant
```

Opción B, binario nativo (sin Docker): descarga `qdrant` para Linux, ejecútalo y
deja su almacenamiento en `storage/`. El dashboard queda en
`http://localhost:6333/dashboard`.

## 6. Datos del corpus

**El repositorio no incluye el corpus CvLAC real.** Solo trae un ejemplo mínimo
de contrato (`data/sample/investigadores.csv`). Para responder preguntas reales
debes aportar los CSV (contrato de 23 columnas separadas por `|`, UTF-8 sin BOM;
ver `docs/REGLAS_DATOS_CSV.md`):

- CSV del lote de investigadores (hojas de vida CvLAC).
- CSV de metadatos por `cod_rh` (departamento y grupo), opcional.

Para reproducir la muestra estratificada de 100 hojas de vida:

```bash
PYTHONPATH=backend python scripts/sample_corpus.py \
  --lote "ruta/al/investigadores_lote.csv" \
  --metadata "ruta/al/investigadores.csv" \
  --output data/processed/real_sample_100.csv \
  --metadata-output data/processed/real_sample_100_metadata.csv \
  --size 100
```

## 7. Indexar

Con Qdrant en ejecución y el CSV disponible:

```bash
# Muestra real de 100 hojas de vida
QDRANT_COLLECTION=cvlac_real_sample \
CVLAC_METADATA_CSV=data/processed/real_sample_100_metadata.csv \
PYTHONPATH=backend python scripts/index.py data/processed/real_sample_100.csv

# Corpus completo (cambia la colección a cvlac_researchers).
# El checkpoint permite reanudar si se interrumpe; --restart empieza de cero.
QDRANT_COLLECTION=cvlac_researchers \
PYTHONPATH=backend python scripts/index.py "ruta/al/investigadores_lote.csv" \
  --checkpoint data/processed/cvlac_full.checkpoint.json
```

`CVLAC_METADATA_CSV` es opcional: sin él el índice funciona igual, pero sin
afiliación ni índice de nombres precalculado. Con el corpus completo conviene
definirlo siempre: las consultas por departamento/grupo y el listado de
integrantes se resuelven desde ese CSV, sin recorrer el índice vectorial.

## 8. Ejecutar

```bash
# Backend
PYTHONPATH=backend python -m uvicorn app.main:app --reload --port 8000

# Frontend (otra terminal)
cd frontend
npm install
npm run dev     # http://localhost:5173 (proxy /api -> localhost:8000)
```

O todo con Docker (requiere haber copiado los CSV a `data/processed/`):

```bash
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Frontend | http://localhost:8081 |
| API y Swagger | http://localhost:8000/docs |
| Qdrant | http://localhost:6333/dashboard |

## 9. Verificación

```bash
curl http://localhost:8000/health
# {"status":"ok"}

curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "¿Quién ha investigado sobre salud pública?"}'
```

## 10. Pruebas y calidad

```bash
# Backend (desde backend/, el pytest.ini fija pythonpath=.)
cd backend && python -m pytest && cd ..

# Lint y tipado (desde la raíz)
ruff check backend/app backend/evaluation
cd backend && mypy app evaluation && cd ..

# Frontend (desde frontend/)
npm run lint && npm run build && npm test
```

Las pruebas de integración requieren Qdrant en ejecución y se omiten si no está
disponible.

## 11. Qué no se versiona (a propósito)

| Elemento | Razón |
|---|---|
| `.env` | Secretos (API keys) |
| `Nueva informacion/` | Corpus CvLAC crudo y zips de gran tamaño |
| `data/processed/*.csv` y `*.log` | Artefactos generados (muestras, resultados de evaluación) |
| `scripts/check_credentials*.sh`, `scripts/security_check.sh` | Contienen fragmentos de credenciales locales |
| `venv/`, `__pycache__/`, caches, `node_modules/`, `dist/` | Entornos y artefactos de build |

Si cambias de equipo, copia aparte `Nueva informacion/` y
`data/processed/real_sample_100*.csv` (o vuelve a generarlos con la sección 6).
