"""Chat DTOs: contracts for the chat endpoint."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ...domain.value_objects.token_usage import TokenUsage

# Una consulta CvLAC normal no llega a 2.000 caracteres. El límite evita que una
# sola petición sature el prompt, el proveedor o la memoria del servidor.
_MAX_MESSAGE_LENGTH = 2000
_MAX_SESSION_ID_LENGTH = 64


class SourceDTO(BaseModel):
    """Fuente citada en la respuesta (HU-10).

    Attributes:
        author: Nombre del investigador.
        section: Sección de la hoja de vida.
        url: Enlace directo a CvLAC (HU-03).
        excerpt: Extracto del fragmento empleado.
        researcher_id: Identificador estable del investigador (``cod_rh``).
        departamentos: Departamentos de afiliación.
        grupos: Grupos de investigación de afiliación.
    """

    author: str
    section: str
    url: str
    excerpt: str
    researcher_id: str = ""
    departamentos: list[str] = Field(default_factory=list)
    grupos: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """Petición de chat."""

    message: str = Field(min_length=1, max_length=_MAX_MESSAGE_LENGTH)
    session_id: str | None = Field(
        default=None,
        max_length=_MAX_SESSION_ID_LENGTH,
        pattern=r"^[A-Za-z0-9_.:-]+$",
    )

    @field_validator("message")
    @classmethod
    def _reject_blank_message(cls, value: str) -> str:
        """Rechaza mensajes vacíos o compuestos solo por espacios."""
        if not value.strip():
            raise ValueError("El mensaje no puede estar vacío.")
        return value.strip()


class ChatResponse(BaseModel):
    """Respuesta de chat con sus fuentes y consumo de tokens.

    Attributes:
        answer: Texto de la respuesta.
        sources: Fuentes que sustentan la respuesta (HU-10).
        usage: Consumo de tokens de la generación.
        sufficient: False cuando el contexto no permite responder (HU-04-5);
            el frontend lo usa para no presentar fuentes de una respuesta vacía.
    """

    answer: str
    sources: list[SourceDTO]
    usage: TokenUsage | None = None
    sufficient: bool = True


class ChatStreamEvent(BaseModel):
    """Evento del flujo incremental de respuesta (METODOS_OPTIMIZACION.md: streaming).

    Attributes:
        type: Tipo de evento: `token`, `sources` o `done`.
        content: Porción de texto cuando el evento es `token`.
        sources: Fuentes citadas cuando el evento es `sources`.
        usage: Consumo de tokens cuando el evento es `done`.
        sufficient: Suficiencia del contexto, informada en el evento `done`.
    """

    type: Literal["token", "sources", "done"]
    content: str | None = None
    sources: list[SourceDTO] | None = None
    usage: TokenUsage | None = None
    sufficient: bool | None = None
