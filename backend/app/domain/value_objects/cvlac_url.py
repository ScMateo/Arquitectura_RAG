"""CvLAC URL value object with validation (HU-03)."""

import re
from dataclasses import dataclass

_COD_RH = re.compile(r"cod_rh=(\d+)")
_CV_BASE = (
    "https://scienti.minciencias.gov.co/cvlac/visualizador/"
    "generarCurriculoCv.do?cod_rh="
)


@dataclass(frozen=True)
class CvLACUrl:
    """Enlace directo a la hoja de vida de un investigador en CvLAC.

    Attributes:
        value: URL completa con protocolo https.
    """

    value: str

    def __post_init__(self) -> None:
        if not self.value.startswith("https://"):
            raise ValueError(f"URL must use HTTPS: {self.value!r}")

    @classmethod
    def for_researcher(cls, researcher_id: str) -> "CvLACUrl":
        """Construye la URL canónica a partir del ``cod_rh``.

        Se usa cuando la fuente es el CSV de metadatos y no un fragmento
        indexado (por ejemplo, para listar integrantes de un grupo)."""
        return cls(f"{_CV_BASE}{researcher_id}")

    @property
    def researcher_id(self) -> str:
        """Identificador ``cod_rh`` extraído de la URL, o cadena vacía.

        ``cod_rh`` es la clave estable del investigador en Minciencias; se usa
        como identidad del índice para evitar ambigüedad por homónimos.
        """
        match = _COD_RH.search(self.value)
        return match.group(1) if match else ""
