"""CvLAC URL value object with validation (HU-03)."""

import re
from dataclasses import dataclass

_COD_RH = re.compile(r"cod_rh=(\d+)")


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

    @property
    def researcher_id(self) -> str:
        """Identificador ``cod_rh`` extraído de la URL, o cadena vacía.

        ``cod_rh`` es la clave estable del investigador en Minciencias; se usa
        como identidad del índice para evitar ambigüedad por homónimos.
        """
        match = _COD_RH.search(self.value)
        return match.group(1) if match else ""
