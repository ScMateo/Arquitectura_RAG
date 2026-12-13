"""Evidence listing value object.

Resultado de una consulta léxica exacta sobre el índice de evidencia: los
fragmentos representativos (uno por autor) y el total de autores que cumplen
la condición, para poder informar cuántos quedaron fuera del tope de listado.
"""

from dataclasses import dataclass, field

from ..entities.chunk import Chunk


@dataclass(frozen=True)
class EvidenceListing:
    """Autores con evidencia de una frase, ordenados por fuerza de la evidencia.

    Attributes:
        chunks: Un fragmento representativo por autor, ya ordenado.
        total: Autores distintos que cumplen la condición (puede superar a
            ``len(chunks)`` cuando se aplica un tope de listado).
        sections: Secciones en las que se encontró la evidencia.
    """

    chunks: tuple[Chunk, ...] = ()
    total: int = 0
    sections: frozenset[str] = field(default_factory=frozenset)
