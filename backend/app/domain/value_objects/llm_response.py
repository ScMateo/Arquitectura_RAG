"""Resultados de una llamada al modelo, con su consumo de tokens.

Cada llamada devuelve su propio objeto. Así el consumo y el texto no dependen
de estado compartido en el adaptador: dos peticiones concurrentes no pueden
intercambiar sus métricas ni sus respuestas.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from .token_usage import TokenUsage


@dataclass(frozen=True)
class LLMResponse:
    """Respuesta completa de una llamada al modelo.

    Attributes:
        text: Texto generado.
        usage: Tokens consumidos por esta llamada concreta.
    """

    text: str
    usage: TokenUsage = field(default_factory=TokenUsage)


class LLMStream:
    """Flujo incremental con el consumo de tokens de *esta* llamada.

    Es iterable (produce porciones de texto) y expone ``usage`` cuando el flujo
    se ha consumido. El adaptador es el encargado de rellenar ``usage``; el
    consumidor solo lo lee al terminar.
    """

    def __init__(self) -> None:
        self._deltas: Iterator[str] | None = None
        self._parts: list[str] = []
        self.usage = TokenUsage()

    def set_iterator(self, deltas: Iterator[str]) -> None:
        """Asocia el iterador de porciones de texto a este flujo."""
        if self._deltas is not None:
            raise RuntimeError("El flujo de tokens ya tiene un iterador asociado.")
        self._deltas = deltas

    @classmethod
    def from_iterable(
        cls,
        deltas: Iterable[str],
        usage: TokenUsage | None = None,
    ) -> LLMStream:
        """Crea un flujo a partir de un iterador y un consumo ya conocido."""
        stream = cls()
        stream.usage = usage or TokenUsage()

        def _iterate() -> Iterator[str]:
            yield from deltas

        stream.set_iterator(_iterate())
        return stream

    def __iter__(self) -> Iterator[str]:
        if self._deltas is None:
            raise RuntimeError("El flujo de tokens no tiene un iterador asociado.")
        for delta in self._deltas:
            self._parts.append(delta)
            yield delta

    @property
    def text(self) -> str:
        """Texto acumulado hasta el momento."""
        return "".join(self._parts)


def stream_from_factory(
    factory: Callable[[LLMStream], Iterator[str]],
) -> LLMStream:
    """Construye un ``LLMStream`` cuyo iterador puede actualizar su ``usage``."""
    stream = LLMStream()
    stream.set_iterator(factory(stream))
    return stream
