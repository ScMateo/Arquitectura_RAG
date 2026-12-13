"""Core configuration (S: Single Responsibility, DIP).

Centraliza toda la configuración del sistema RAG CvLAC.
Resuelve REGLAS_PROYECTO.md §6.5: nunca hardcodear keys/paths.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env en la raíz del proyecto (Arquitectura_RAG/), independiente del CWD.
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Configuración única del sistema. Lee .env una sola vez.

    Attributes:
        llm_provider: Proveedor activo del LLM ("gemini" o "groq").
        google_api_key: SecretStr para no exponer en logs (obligatoria con Gemini).
        groq_api_key: SecretStr para no exponer en logs (obligatoria con Groq).
        qdrant_url: URL del servidor Qdrant.
        qdrant_collection: Nombre de la colección vectorial.
        embedding_model_name: Modelo de embeddings (Liskov: intercambiable).
        embedding_device: Dispositivo de ejecución del modelo de embeddings.
        gemini_model: Modelo generativo, con versión fija por reproducibilidad.
        groq_model: Modelo generativo servido por Groq.
        llm_timeout_ms: Límite de tiempo por solicitud al modelo (ms).
        llm_temperature_analysis: Temperatura para la clasificación de consultas.
        llm_temperature_generation: Temperatura para la generación de respuestas.
        chunk_size: Límite máximo de tamaño de una unidad lógica.
        max_history: Ventana conversacional (HU-07-4: mínimo 5, se adopta 10).
        top_k_retrieval: Fragmentos recuperados en la búsqueda.
        top_k_final: Fragmentos finales enviados al modelo.
        cors_origins: Orígenes permitidos del frontend.
    """

    # --- LLM / API Keys ---
    llm_provider: Literal["gemini", "groq"] = Field(
        default="gemini",
        alias="LLM_PROVIDER",
        description="Proveedor del LLM: gemini o groq (Strategy vía ILLMProvider).",
    )
    google_api_key: SecretStr | None = Field(
        default=None,
        alias="GOOGLE_API_KEY",
        description="API key de Google Gemini. Obligatoria si LLM_PROVIDER=gemini.",
    )
    groq_api_key: SecretStr | None = Field(
        default=None,
        alias="GROQ_API_KEY",
        description="API key de Groq. Obligatoria si LLM_PROVIDER=groq.",
    )
    groq_api_key2: SecretStr | None = Field(
        default=None,
        alias="GROQ_API_KEY2",
        description=(
            "API key alternativa de Groq. Se usa cuando la principal agota su "
            "cupo diario; el relevo es automático y vuelve a la principal al "
            "liberarse."
        ),
    )
    groq_key_strategy: Literal["failover", "balance"] = Field(
        default="balance",
        alias="GROQ_KEY_STRATEGY",
        description=(
            "failover: usa la principal y cambia solo al agotarse. "
            "balance: reparte las peticiones entre las claves disponibles, "
            "sumando sus límites por minuto (configuración validada)."
        ),
    )

    # --- Vector Store ---
    qdrant_url: str = Field(
        default="http://localhost:6333",
        alias="QDRANT_URL",
        description="URL del servidor Qdrant.",
    )
    qdrant_collection: str = Field(
        default="cvlac_researchers",
        alias="QDRANT_COLLECTION",
        description="Nombre de la colección vectorial.",
    )
    metadata_csv_path: str | None = Field(
        default=None,
        alias="CVLAC_METADATA_CSV",
        description=(
            "CSV complementario con departamento/grupo por cod_rh. Opcional: "
            "si falta, el índice no se enriquece con afiliación."
        ),
    )
    evidence_index_path: str | None = Field(
        default=None,
        alias="EVIDENCE_INDEX_PATH",
        description=(
            "Ruta del índice léxico SQLite (FTS5) de evidencia. Opcional: si "
            "no se define o no existe, se usa "
            "data/processed/evidence_<colección>.sqlite cuando está presente, "
            "y si no, los listados temáticos caen a la búsqueda vectorial."
        ),
    )
    acronym_aliases_path: str | None = Field(
        default=None,
        alias="ACRONYM_ALIASES_PATH",
        description=(
            "Ruta del diccionario JSON de alias de acrónimos institucionales. "
            "Se aplica solo a consultas; el texto indexado conserva su forma "
            "original. Si falta, no se expanden acrónimos."
        ),
    )

    # --- Embeddings ---
    embedding_model_name: str = Field(
        default="intfloat/multilingual-e5-base",
        alias="EMBEDDING_MODEL_NAME",
    )
    embedding_device: str = Field(
        default="cpu",
        alias="EMBEDDING_DEVICE",
    )
    embedding_batch_size: int = Field(
        default=8,
        ge=1,
        le=256,
        alias="EMBEDDING_BATCH_SIZE",
        description=(
            "Tamaño de lote al embeber. En CPU, lotes pequeños (8) rinden más "
            "que el valor por defecto de la librería (32); en GPU conviene subirlo."
        ),
    )
    embedding_num_threads: int = Field(
        default=8,
        ge=0,
        le=64,
        alias="EMBEDDING_NUM_THREADS",
        description=(
            "Hilos de torch para embeddings en CPU. 0 deja el valor de la "
            "librería; en un equipo de 8 núcleos, 8 es la configuración medida "
            "(2,38 frag/s de extremo a extremo)."
        ),
    )
    embedding_warmup: bool = Field(
        default=False,
        alias="EMBEDDING_WARMUP",
        description=(
            "Carga el modelo de embeddings al arrancar para que /health no "
            "responda hasta que el servicio pueda atender consultas. En Docker "
            "evita que la primera petición agote el timeout mientras descarga."
        ),
    )

    # --- LLM ---
    gemini_model: str = Field(
        default="gemini-3.8-flash",
        alias="GEMINI_MODEL",
        description="Modelo generativo con versión fija (reproducibilidad).",
    )
    groq_model: str = Field(
        default="openai/gpt-oss-120b",
        alias="GROQ_MODEL",
        description="Modelo generativo servido por Groq (versión fija).",
    )

    # --- LLM optimization (METODOS_OPTIMIZACION.md) ---
    llm_timeout_ms: int = Field(
        default=60000,
        ge=1000,
        description="Límite de tiempo por solicitud al modelo (ms). Método: timeout.",
    )
    llm_temperature_analysis: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Temperatura para la clasificación de consultas (determinista).",
    )
    llm_temperature_generation: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description=(
            "Temperatura para la generación de respuestas. 0,2 estabiliza los "
            "hechos entre repeticiones (V-O04) sin volver rígida la redacción."
        ),
    )

    # --- RAG Strategy ---
    chunk_size: int = Field(default=1500, ge=500, le=4000)
    max_history: int = Field(default=10, ge=5, le=20, description="HU-07-4: mínimo 5, se adopta 10")
    max_conversation_sessions: int = Field(
        default=500,
        ge=1,
        le=100_000,
        description=(
            "Sesiones simultáneas conservadas en memoria. Al superar el tope se "
            "descarta la menos usada recientemente."
        ),
    )
    top_k_retrieval: int = Field(default=20, ge=1, le=50)
    top_k_final: int = Field(default=15, ge=1, le=20)
    max_context_tokens: int = Field(
        default=3000,
        ge=1000,
        le=32000,
        description=(
            "Tope de tokens del contexto recuperado enviado al modelo. 3000 "
            "conserva los hechos necesarios y reduce el prompt; el contexto se "
            "limita además a GENERATION_CONTEXT_CHUNKS fragmentos."
        ),
    )
    max_output_tokens: int = Field(
        default=1500,
        ge=256,
        le=8192,
        description=(
            "Tope de tokens de la respuesta generada. Acota el consumo y evita "
            "que la reserva de salida agote el límite por minuto del proveedor."
        ),
    )

    # --- API ---
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000, ge=1024, le=65535)
    cors_origins: list[str] = Field(default=["http://localhost:5173"])

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Factory cacheada (O: reutilizable, no relee .env por request).

    Uso vía FastAPI Depends:
        @app.get("/api/chat")
        def chat(settings: Settings = Depends(get_settings)): ...

    Returns:
        Instancia singleton de Settings validada.
    """
    return Settings()  # type: ignore[call-arg]
