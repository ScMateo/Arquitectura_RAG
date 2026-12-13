"""Query analysis value object (HU-04 / HU-05 classification)."""

from dataclasses import dataclass

from .query_type import QueryType
from .section import Section


@dataclass(frozen=True)
class QueryAnalysis:
    """Resultado del análisis de una consulta.

    Attributes:
        query_type: Tipo de consulta (específica o general).
        researcher_names: Nombres de los investigadores mencionados cuando la
            consulta es específica; puede ser más de uno en consultas
            comparativas (p. ej. "¿quién tiene más artículos, X o Y?").
        sections: Secciones CvLAC detectadas en la consulta (p. ej. "artículos",
            "formación"). Vacío si la consulta no pide una sección concreta.
        is_negative: True si la consulta niega o pregunta por algo que
            probablemente no exista (p. ej. "¿hay alguien en astrofísica?"),
            lo que permite responder de forma breve sin gastar en generación.
        topics: Frases temáticas de la consulta cuando combina varios temas
            (relacional), p. ej. "aprendizaje automático" y "salud pública".
        affiliations: Departamentos o grupos de investigación detectados en la
            consulta, tal como aparecen en los metadatos (p. ej. "ANTIOQUIA" o
            "Biología vegetal"). Permiten filtrar por payload sin LLM.
    """

    query_type: QueryType
    researcher_names: tuple[str, ...] = ()
    sections: tuple[Section, ...] = ()
    is_negative: bool = False
    topics: tuple[str, ...] = ()
    affiliations: tuple[str, ...] = ()

    @property
    def researcher_name(self) -> str | None:
        """Primer investigador, o None si la consulta no nombra a ninguno."""
        return self.researcher_names[0] if self.researcher_names else None

    @property
    def is_multi_topic(self) -> bool:
        """True si la consulta combina dos o más temas (relacional)."""
        return len(self.topics) >= 2
