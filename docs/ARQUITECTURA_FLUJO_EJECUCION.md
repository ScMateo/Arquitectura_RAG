# Arquitectura y Flujo de Ejecución del Sistema CvLAC RAG

Este documento describe la arquitectura que ejecuta el código actual y el recorrido de una consulta desde la interfaz hasta la respuesta. Complementa el diseño modular de [ARQUITECTURA_MODULAR.md](ARQUITECTURA_MODULAR.md) y contrasta sus decisiones originales con la implementación vigente.

## 1. Resumen del sistema

El sistema es un monolito modular: la interfaz React se comunica por HTTP con una API FastAPI; el backend organiza el trabajo en capas y consulta Qdrant, un índice léxico SQLite opcional, un proveedor local de embeddings y un proveedor externo de generación. No todas las consultas recorren el camino RAG completo: afiliaciones, enlaces, desambiguaciones, conteos y algunos listados pueden resolverse de forma determinista sin invocar el LLM.

### Vista por capas: módulos y proceso de extremo a extremo

La gráfica resume qué hace cada módulo y cómo se conectan. Las flechas continuas representan el recorrido principal de datos; las discontinuas indican inyección de dependencias o implementación de contratos. En la aplicación, la consulta toma una ruta determinista cuando hay datos verificables, o continúa por recuperación y generación cuando necesita síntesis.

```mermaid
flowchart TB
    USER((Usuario))

    subgraph PRESENTATION["1. Presentación | frontend React"]
        UI["Interfaz de chat<br/>captura pregunta y sesión"]
        CHAT["useChat + chatApi<br/>consume SSE, muestra tokens y fuentes<br/>maneja cancelar, reintentar y fallback JSON"]
        UI --> CHAT
    end

    subgraph API["2. Entrada HTTP | FastAPI"]
        ROUTES["chat.py<br/>POST /api/chat y POST /api/chat/stream"]
        CONTRACT["ChatRequest / ChatResponse<br/>validación y contrato de datos"]
        ROUTES --> CONTRACT
    end

    subgraph APPLICATION["3. Aplicación | orquestación del caso de uso"]
        CHAT_UC["ChatUseCase<br/>coordina sesión, análisis, rutas y respuesta"]
        ANALYSIS["Consulta + QueryAnalysis<br/>nombres, afiliación, sección,<br/>negación, temas e historial"]
        ROUTE{"¿Se resuelve<br/>sin generación?"}
        DIRECT["Rutas deterministas<br/>afiliaciones · nombres ambiguos<br/>enlaces · conteos · evidencia temática"]
        RETRIEVAL["RetrievalService<br/>normaliza y expande consulta;<br/>busca candidatos y los ordena"]
        GENERATION["GenerationService<br/>arma prompt con pregunta,<br/>contexto, historial y datos verificados"]
        FINAL["Finalización de respuesta<br/>valida suficiencia, alinea citas,<br/>arma fuentes y guarda historial"]
        CHAT_UC --> ANALYSIS --> ROUTE
        ROUTE -->|"Sí: respuesta directa"| DIRECT
        ROUTE -->|"No: requiere evidencia"| RETRIEVAL
        RETRIEVAL --> GENERATION --> FINAL
        DIRECT --> FINAL
    end

    subgraph DOMAIN["4. Dominio | contratos y modelos independientes"]
        PORTS["Puertos/interfaces<br/>IVectorStore · IEmbeddingProvider<br/>ILLMProvider · IConversationStore<br/>IMetadataProvider · IReranker"]
        MODELS["Modelos de negocio<br/>Chunk · Message · Conversation<br/>QueryAnalysis · Section · SourceDTO"]
    end

    subgraph INFRA["5. Infraestructura | adaptadores concretos"]
        ANALYZER["analysis<br/>DeterministicQueryAnalyzer"]
        META["repositories + application directories<br/>CSV metadata · nombres · afiliaciones"]
        EMBEDDINGS["embeddings<br/>HuggingFaceAdapter + E5 multilingüe<br/>modelo local en CPU"]
        SPARSE["embeddings<br/>Bm25SparseEncoder"]
        VECTOR["vectorstore<br/>QdrantAdapter: filtros y RRF"]
        RERANK["reranking<br/>WeightedReranker"]
        EVIDENCE["search<br/>SqliteEvidenceIndex (opcional)"]
        LLM_ADAPTER["llm<br/>GeminiAdapter o GroqAdapter"]
        HISTORY["conversation<br/>InMemoryConversationStore"]
    end

    subgraph DATA["6. Datos y servicios externos"]
        QDRANT[("Qdrant<br/>vectores densos y dispersos<br/>payloads de investigador/sección")]
        SQLITE[("SQLite FTS5<br/>búsqueda léxica exhaustiva opcional")]
        CSV[("CSV de metadatos<br/>nombres y afiliaciones")]
        PROVIDER[("API de generación<br/>Gemini o Groq")]
    end

    subgraph INGESTION["Preparación del corpus | proceso de indexación"]
        SOURCE["CSV CvLAC"] --> INGEST["CsvIngestor<br/>lee por filas y construye Chunk"]
        INGEST --> PREP["Cleaner + AcronymNormalizer<br/>LogicalUnitChunker"]
        PREP --> INDEXER["Indexer<br/>procesa por lotes y puede guardar checkpoint"]
        INDEXER --> DOC_EMBED["Embeddings passage: + vector disperso"]
    end

    USER --> UI
    CHAT -->|"pregunta + session_id"| ROUTES
    CONTRACT --> CHAT_UC
    FINAL -->|"JSON o eventos token / sources / done"| ROUTES
    ROUTES -->|"respuesta"| CHAT

    CHAT_UC -. "get_chat_use_case: construye e inyecta" .-> PORTS
    ANALYSIS --> ANALYZER
    ANALYSIS --> META
    DIRECT --> META
    DIRECT --> EVIDENCE
    DIRECT --> VECTOR
    RETRIEVAL --> EMBEDDINGS
    RETRIEVAL --> SPARSE
    EMBEDDINGS --> VECTOR
    SPARSE --> VECTOR
    VECTOR --> RERANK
    RERANK --> GENERATION
    GENERATION --> LLM_ADAPTER
    LLM_ADAPTER --> PROVIDER
    CHAT_UC --> HISTORY
    META --> CSV
    EVIDENCE --> SQLITE
    VECTOR --> QDRANT
    DOC_EMBED --> QDRANT
    DOC_EMBED --> SQLITE
    ANALYZER -. "implementa análisis" .-> PORTS
    META -. "implementa metadatos" .-> PORTS
    EMBEDDINGS -. "implementa embeddings" .-> PORTS
    VECTOR -. "implementa búsqueda" .-> PORTS
    RERANK -. "implementa re-ranking" .-> PORTS
    LLM_ADAPTER -. "implementa generación" .-> PORTS
    HISTORY -. "implementa memoria temporal" .-> PORTS

    classDef presentation fill:#e8f3ff,stroke:#3676a8,color:#102a43
    classDef api fill:#eef0f4,stroke:#64748b,color:#1f2937
    classDef application fill:#eaf7ed,stroke:#38834a,color:#16351d
    classDef domain fill:#fff5d9,stroke:#b08216,color:#493500
    classDef infrastructure fill:#f1eafe,stroke:#7650a5,color:#2c1749
    classDef data fill:#fce9e7,stroke:#b44d43,color:#4a1b17
    classDef ingestion fill:#e8f5f4,stroke:#37857e,color:#123b38

    class UI,CHAT presentation
    class CHAT_UC,ANALYSIS,ROUTE,DIRECT,RETRIEVAL,GENERATION,FINAL application
    class PORTS,MODELS domain
    class ROUTES,CONTRACT api
    class ANALYZER,META,EMBEDDINGS,SPARSE,VECTOR,RERANK,EVIDENCE,LLM_ADAPTER,HISTORY infrastructure
    class QDRANT,SQLITE,CSV,PROVIDER data
    class SOURCE,INGEST,PREP,INDEXER,DOC_EMBED ingestion
```

## 2. Módulos y responsabilidades

| Capa o módulo                   | Responsabilidad en ejecución                                                                                                                                                                          | Componentes principales                                                                                                    |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Frontend                        | Capturar la pregunta, mantener el estado visible de la sesión, consumir SSE, mostrar texto y fuentes; puede cancelar, reintentar y usar JSON como fallback si el stream falla antes del primer token. | `frontend/src/features/chat/hooks/useChat.ts`, `services/chatApi.ts`                                                       |
| API                             | Validar el contrato HTTP, resolver el caso de uso y serializar respuesta JSON o eventos Server-Sent Events.                                                                                           | `api/v1/endpoints/chat.py`, `health.py`                                                                                    |
| Composición                     | Leer configuración y construir/cachar adaptadores, servicios y caso de uso.                                                                                                                           | `api/dependencies.py`, `core/config.py`                                                                                    |
| Aplicación                      | Orquestar rutas deterministas, recuperación, generación, historial, validación de evidencia y ensamblaje de fuentes.                                                                                  | `ChatUseCase`, `RetrievalService`, `GenerationService`, `AffiliationDirectory`, `NameDirectory`, `RecordCounter`           |
| Dominio                         | Definir los contratos y tipos del negocio sin depender de Qdrant, FastAPI o un proveedor LLM.                                                                                                         | Entidades `Chunk`, `Message`, `Conversation`; interfaces y objetos de valor de consulta, sección, fuentes y uso de tokens. |
| Infraestructura de análisis     | Inferir tipo de consulta, investigadores, secciones, afiliaciones, temas y negación mediante reglas deterministas.                                                                                    | `DeterministicQueryAnalyzer`                                                                                               |
| Infraestructura de recuperación | Generar embeddings densos y vectores léxicos; consultar y filtrar Qdrant; reordenar candidatos.                                                                                                       | `HuggingFaceAdapter`, `Bm25SparseEncoder`, `QdrantAdapter`, `WeightedReranker`                                             |
| Infraestructura de generación   | Implementar el puerto común del LLM, streaming y traducción/reintentos de errores del proveedor.                                                                                                      | `GeminiAdapter`, `GroqAdapter`, `build_llm_provider`                                                                       |
| Infraestructura de datos        | Leer metadatos complementarios, guardar el historial temporal y mantener/buscar evidencia léxica opcional.                                                                                            | `CsvMetadataRepository`, `InMemoryConversationStore`, `SqliteEvidenceIndex`                                                |
| Ingesta                         | Convertir filas CSV en fragmentos, calcular representaciones y alimentar los índices.                                                                                                                 | `CsvIngestor`, `Cleaner`, `AcronymNormalizer`, `LogicalUnitChunker`, `Indexer`                                             |

La dirección de dependencias es `API -> aplicación -> dominio`; los adaptadores de infraestructura implementan los puertos del dominio. `get_chat_use_case()` es el punto de composición: la lógica de consulta recibe contratos ya conectados y no instancia directamente los proveedores externos.

## 3. Petición y contrato de respuesta

El frontend envía `message` y `session_id` a uno de estos endpoints:

| Endpoint                | Transporte                | Resultado                                                                                                     |
| ----------------------- | ------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `POST /api/chat`        | JSON                      | `answer`, `sources`, `usage` y `sufficient` en una respuesta completa.                                        |
| `POST /api/chat/stream` | SSE (`text/event-stream`) | Eventos `token` durante la salida, `sources` al terminar y `done` con respuesta final, consumo y suficiencia. |

`ChatRequest` rechaza mensajes vacíos, limita la pregunta a 2.000 caracteres y valida el formato del identificador de sesión. Si no llega `session_id`, el backend usa `default`. Las fuentes incluyen investigador, sección, URL CvLAC, extracto, identificador estable y afiliaciones cuando están disponibles.

El frontend utiliza normalmente el endpoint SSE. Acumula los fragmentos `token`, recibe las fuentes y luego reemplaza el texto provisional por el contenido de `done`; esto permite que la numeración de citas coincida con el orden final de fuentes. Si el stream falla antes de recibir texto, intenta `/api/chat`; si ya recibió texto parcial, no repite la petición para no duplicar una respuesta.

## 4. Recorrido de una consulta

### 4.1 Entrada, sesión y análisis

1. FastAPI valida el cuerpo de la petición con `ChatRequest`.
2. `chat.py` obtiene el singleton `ChatUseCase` mediante `Depends(get_chat_use_case)`.
3. El caso de uso busca el historial asociado a `session_id` en `InMemoryConversationStore`.
4. `RetrievalService.analyze()` normaliza alias configurados y llama a `DeterministicQueryAnalyzer`.
5. El analizador compara la pregunta con los nombres y afiliaciones conocidos; infiere secciones, negación y posibles subtemas. Produce un `QueryAnalysis` utilizado por las ramas posteriores.
6. Si la pregunta es un seguimiento que solo aporta un nombre, el caso de uso puede heredar la sección y la intención de conteo de la última pregunta del usuario.

El catálogo de nombres se carga del CSV de metadatos cuando está disponible; si no, se obtiene de los autores de Qdrant. La detección de afiliaciones depende del proveedor de metadatos. La configuración actual no usa una llamada LLM para clasificar la consulta.

### 4.2 Decisión de ruta: respuestas sin generación

Antes de invocar recuperación generativa, `ChatUseCase` intenta resolver casos que tienen una respuesta determinista. El orden importa: la primera ruta aplicable devuelve la respuesta y evita seguir por las demás.

```mermaid
flowchart TD
    A[Pregunta validada e historial cargado] --> B[Analizar consulta y aplicar contexto del historial]
    B --> C{Listado puro de integrantes<br/>de grupo o departamento?}
    C -->|Sí| C1[Consultar metadatos CSV<br/>construir lista y fuentes]
    C -->|No| D[Resolver nombre parcial]
    D --> E{Nombre ambiguo?}
    E -->|Sí| E1[Devolver candidatos y enlaces]
    E -->|No| F{Pide enlace CvLAC<br/>de investigador identificado?}
    F -->|Sí| F1[Construir respuesta desde metadatos]
    F -->|No| G{Conteo verificable<br/>o comparación?}
    G -->|Sí| G1[Contar registros sobre secciones completas<br/>en Qdrant]
    G -->|No| H{Listado temático elegible<br/>y SQLite FTS5 disponible?}
    H -->|Sí| H1[Buscar evidencia léxica<br/>y devolver autores coincidentes]
    H -->|No| I[Recuperación vectorial híbrida]
    I --> J{Evidencia insuficiente,<br/>negación sin evidencia o fuera de dominio?}
    J -->|Sí| J1[Respuesta controlada sin LLM]
    J -->|No| K{Listado temático derivable<br/>de candidatos recuperados?}
    K -->|Sí| K1[Construir lista determinista<br/>con fuentes]
    K -->|No| L[Generar respuesta fundamentada con LLM]
    C1 --> Z[Guardar pregunta y respuesta]
    E1 --> Z
    F1 --> Z
    G1 --> Z
    H1 --> Z
    J1 --> Z
    K1 --> Z
    L --> Z
    Z --> R[Responder JSON o eventos SSE]
```

Las rutas tienen propósitos distintos:

- **Afiliación pura:** `AffiliationDirectory` enumera integrantes desde el CSV. Si la pregunta añade un tema, no se considera un listado puro y pasa a recuperación temática.
- **Nombre parcial:** `NameDirectory` resuelve una coincidencia única como autor; si hay empate, pide precisar el nombre y devuelve hasta cinco candidatos con enlaces.
- **Enlaces y conteos:** los enlaces salen de metadatos. Los conteos de artículos, libros o proyectos recorren los fragmentos de la sección completa del autor, no el contexto reducido que se entrega al modelo.
- **Evidencia temática exhaustiva:** cuando el tipo de consulta es elegible y el índice existe, SQLite FTS5 encuentra todos los fragmentos coincidentes y agrupa por investigador. Este índice es opcional; si no está cargado, el flujo puede continuar con recuperación vectorial.
- **Listas desde candidatos:** si la recuperación devuelve evidencia suficiente para ciertas consultas temáticas o de afiliación, el caso de uso puede redactar una lista determinista, evitando que el LLM omita autores. A diferencia del índice FTS5, esta ruta está limitada por los candidatos recuperados.
- **Insuficiencia:** si no hay fragmentos, o no cubren la pregunta y la consulta es negativa o general fuera del dominio, se devuelve una respuesta controlada, sin gastar tokens de generación.

### 4.3 Recuperación híbrida

Cuando ninguna ruta directa responde, `RetrievalService.retrieve()` prepara la búsqueda y obtiene los fragmentos candidatos.

```mermaid
flowchart LR
    Q[Pregunta original] --> N[Normalizar alias configurados]
    N --> X[Expandir sinónimos configurados]
    X --> V[Embedding query: con multilingual-e5-base]
    X --> S[Vector disperso léxico<br/>TF por token y hash]
    V --> R[Qdrant: prefetch denso]
    S --> T[Qdrant: prefetch disperso<br/>IDF del servidor]
    R --> F[Filtros nativos de payload]
    T --> F
    F --> U[Fusión RRF en Qdrant]
    U --> C[Candidatos Chunk + puntuación]
    C --> W[WeightedReranker<br/>prioridad de sección y score]
    W --> D[Diversidad por autor<br/>en consultas generales]
    D --> K[Top-k final para el contexto]
```

Detalles que condicionan el resultado:

1. El embedding de consulta lleva el prefijo `query:`; durante indexación, cada fragmento se representa con `passage:`. El modelo por defecto es `intfloat/multilingual-e5-base` en CPU.
2. El encoder disperso produce frecuencias de términos con hashes deterministas; Qdrant aplica IDF y fusiona rankings densos y dispersos mediante Reciprocal Rank Fusion (RRF). Si el encoder no está configurado, el adaptador puede operar en modo denso.
3. Los filtros Qdrant pueden incluir autor, sección, departamento o grupo. El filtro por sección se activa solo cuando hay una sección inequívoca y la consulta está acotada a un investigador o afiliación; artículos requiere mención explícita para evitar confundir publicaciones, libros y capítulos.
4. En consultas multitema sin autor específico, se hace una búsqueda por tema, se unen los fragmentos y se ordenan por cobertura de términos y puntuación. En las demás consultas se ejecuta una búsqueda híbrida conjunta.
5. `WeightedReranker` prioriza la sección solicitada cuando puede identificarla; de lo contrario combina la prioridad configurada por sección con el score. En consultas generales también se prioriza que los primeros resultados representen autores distintos.
6. La recuperación puede obtener más candidatos que los que se enviarán al modelo. El caso de uso aplica límites de contexto diferentes a preguntas generales, afiliaciones y consultas normales.

### 4.4 Contexto y generación

`GenerationService` construye un único prompt con:

- instrucción de sistema: responder únicamente con el contexto, no inventar datos y citar afirmaciones con `[n]`;
- alcance de afiliación, cuando corresponde;
- fragmentos seleccionados, numerados y rotulados con investigador y sección;
- historial disponible de la sesión;
- pregunta actual;
- datos verificados, por ejemplo conteos calculados sobre la hoja completa.

El formateador respeta `max_context_tokens` mediante una estimación aproximada de caracteres por token. Los fragmentos se agregan en orden de relevancia; el primero se incluye aunque supere el presupuesto para no dejar el contexto vacío. La instrucción pide que, si el contexto no responde la pregunta, el LLM devuelva la frase de insuficiencia definida por el sistema.

`build_llm_provider()` selecciona Gemini o Groq según `LLM_PROVIDER`. Los adaptadores implementan `ILLMProvider`; el adaptador de Gemini, por ejemplo, admite generación completa y streaming, limita el tiempo, reintenta errores transitorios y traduce cuotas/indisponibilidad a errores del dominio. El analizador determinista evita gastar una llamada separada al LLM en la clasificación normal.

### 4.5 Validación, fuentes y retorno

Al recibir el texto generado, el caso de uso:

1. normaliza el formato de las citas;
2. reemplaza cifras no verificadas cuando existen datos deterministas;
3. alinea los números de cita con los fragmentos que realmente entraron al prompt;
4. convierte esos fragmentos en fuentes con investigador, sección, URL, extracto e identificador;
5. suprime las fuentes si la respuesta es insuficiente; para ciertas respuestas de conteo puede devolver enlaces de CvLAC en lugar de fragmentos no citados;
6. guarda pregunta y respuesta en el historial temporal;
7. devuelve `ChatResponse` o, en SSE, emite tokens, fuentes y evento final `done`.

El campo `sufficient` indica si la respuesta tiene soporte suficiente. El frontend lo usa para no presentar como válida una respuesta sin evidencia.

## 5. Preparación e indexación del corpus

La ingesta se ejecuta fuera del ciclo normal de consulta y prepara los índices que este utiliza.

```mermaid
flowchart LR
    CSV["CSV CvLAC delimitado por |"] --> READ[CsvIngestor<br/>procesamiento fila a fila]
    META[CSV metadatos opcional] -->|unión por cod_rh| READ
    READ --> CLEAN[Cleaner]
    CLEAN --> NORM[AcronymNormalizer<br/>transformación según mapping]
    NORM --> CHUNK[LogicalUnitChunker<br/>unidades lógicas y tamaño máximo]
    CHUNK --> BATCH[Indexer<br/>buffer por lotes y checkpoint opcional]
    BATCH --> E5[Embeddings passage:]
    BATCH --> SP[Vectores dispersos por contenido]
    E5 --> QD[QdrantAdapter]
    SP --> QD
    QD --> Q[(Colección Qdrant<br/>dense + sparse + payload)]
    BATCH -. opcional .-> FTS[SqliteEvidenceIndexBuilder]
    FTS --> DB[(SQLite FTS5)]
```

Cada fila produce fragmentos por sección. El payload conserva contenido, autor, sección, URL CvLAC, `researcher_id`/`cod_rh`, departamento y grupo. Los IDs de puntos son deterministas, por lo que reindexar el mismo contenido es idempotente. El indexador procesa en lotes para limitar memoria y puede guardar progreso mediante checkpoint.

La normalización de acrónimos está diseñada para recibir un mapping; en la configuración de `get_indexer()` se instancia sin mapping, mientras que el diccionario institucional configurado se aplica al texto de consulta. Por ello, no se debe asumir que en la indexación actual se expanden acrónimos. El índice SQLite FTS5 es complementario y opcional; su construcción puede inicializarse desde Qdrant y la ingesta puede mantenerlo incrementalmente.

## 6. Estado, errores y límites operativos

| Elemento                | Comportamiento actual                                                                                                                                                               |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Historial backend       | `InMemoryConversationStore`, limitado por sesión (10 mensajes por defecto) y por cantidad de sesiones (500 por defecto). No persiste al reiniciar el backend.                       |
| Qdrant                  | Servicio independiente con volumen persistente en Docker Compose. Guarda puntos, vectores y payloads.                                                                               |
| Índice SQLite FTS5      | Opcional; ausencia o incompatibilidad deshabilita esa ruta, no la búsqueda vectorial.                                                                                               |
| Metadatos de afiliación | CSV opcional. Si falta, se pierde enriquecimiento/listado de afiliaciones, pero el backend puede iniciar y buscar en Qdrant.                                                        |
| Alias de acrónimos      | JSON opcional cargado al construir dependencias. Si falta o no es válido, las consultas continúan sin expansión institucional.                                                      |
| Cuota del proveedor     | En JSON, `LLMQuotaError` se traduce a HTTP 429; proveedor no disponible a HTTP 503. En SSE, una vez iniciadas las cabeceras, el fallo se cierra con un evento `done` no suficiente. |
| Embeddings              | Modelo Hugging Face local; el calentamiento al arrancar es configurable. Docker Compose lo habilita para que el backend espere al modelo antes de aceptar tráfico.                  |

## 7. Despliegue

```mermaid
flowchart TB
    BROWSER[Navegador] -->|HTTP frontend| FRONT[Contenedor frontend<br/>React construido y servido por nginx]
    FRONT -->|/api/chat y /api/chat/stream| BACK[Contenedor backend<br/>FastAPI + Uvicorn]
    BACK -->|HTTP| QD[Contenedor Qdrant]
    BACK -->|lectura de volumen| DATA[CSV y SQLite procesados<br/>solo lectura en Docker]
    BACK -->|HTTPS| LLM[API Gemini o Groq]
    BACK -->|carga/uso local| HF[Modelo Hugging Face<br/>caché en volumen]
    QD --> VOL[(Volumen qdrant_data)]
    HF --> HFVOL[(Volumen hf_cache)]
```

Docker Compose define tres servicios: Qdrant, backend y frontend. El backend espera a que Qdrant esté saludable; el frontend espera a que el backend pase su healthcheck. Qdrant y la caché del modelo usan volúmenes persistentes; `data/processed` se monta como solo lectura. El proveedor LLM permanece como servicio externo y se selecciona mediante configuración.

## 8. Diferencias importantes frente al diseño original

| En documentos de diseño anteriores                                                  | Implementación actual                                                                                                                                                      |
| ----------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clasificador de consultas basado en LLM / salida estructurada.                      | `DeterministicQueryAnalyzer` usa nombres conocidos, palabras clave, secciones, afiliaciones, negación y separación de temas; no llama al LLM para clasificar.              |
| La búsqueda híbrida se describe como una etapa general o lexical/vectorial.         | Qdrant recibe prefetch denso y disperso, aplica filtros de payload y fusiona resultados con RRF. Además existe SQLite FTS5 opcional para listados exhaustivos específicos. |
| Se mencionan `SummarizeUseCase` y `CiteSourcesUseCase` como casos de uso separados. | Las decisiones de resumen, conteo, citación, evidencia y rutas de chat están orquestadas por `ChatUseCase` y servicios de aplicación.                                      |
| El flujo se representa como recuperación y luego generación para cada consulta.     | Hay respuestas anticipadas sin LLM para afiliación, nombre ambiguo, enlaces, conteos, evidencia temática y casos de insuficiencia.                                         |
| El diagrama de despliegue muestra un proveedor concreto.                            | El proveedor activo depende de `LLM_PROVIDER`; están implementados adaptadores Gemini y Groq.                                                                              |

Para describir el comportamiento ejecutable del sistema, los diagramas de este documento prevalecen sobre cualquier secuencia conceptual anterior que contradiga estos puntos.

## 9. Documentos y código contrastados

El flujo se contrastó con `ARQUITECTURA_MODULAR.md`, `REQUISITOS_RECUPERACION.md`, `REQUISITOS_INFRAESTRUCTURA.md`, `REQUISITOS_FUNCIONALES.md`, `ESTRATEGIA_SEGMENTACION_EMBEDDINGS.md`, `METODOS_OPTIMIZACION.md` y `ANALISIS_ESTRUCTURA_CVLAC.md`, y con las implementaciones de API, dependencias, caso de uso, recuperación, generación, indexación, adaptadores, frontend y Docker Compose.
