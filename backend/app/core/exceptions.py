"""Domain exceptions (S: manejo de errores tipado, REGLAS_PROYECTO.md §6.3)."""


class DomainError(Exception):
    """Base para errores de dominio."""


class RetrievalError(DomainError):
    """No se encontraron documentos relevantes (HU-04/05)."""


class ConfigurationError(DomainError):
    """Falta configuración crítica (ej. GOOGLE_API_KEY)."""


class IngestionError(DomainError):
    """Fallo en cleaner/chunker/indexer."""


class LLMQuotaError(DomainError):
    """El proveedor del LLM agotó su cuota o límite por minuto (HTTP 429)."""

    def __init__(
        self,
        message: str,
        retry_after: float | None = None,
        daily_limit: bool = False,
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.daily_limit = daily_limit


class LLMUnavailableError(DomainError):
    """El proveedor del LLM no está disponible temporalmente (HTTP 503)."""
