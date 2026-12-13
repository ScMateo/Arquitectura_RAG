"""Utilidades de nombres de afiliación.

Los grupos de investigación suelen aparecer con un acrónimo entre paréntesis
("Grupo de Investigación en Gestión y Modelación Ambiental (GAIA)") o como
prefijo antes de dos puntos ("CICOSVIDA: Ciencias ..."). El acrónimo es la forma
habitual de preguntar, así que se deriva del propio nombre: no se codifica
ningún grupo a mano y cualquier grupo nuevo con acrónimo funciona sin cambios.
"""

import re

# Acrónimo entre paréntesis al final del nombre del grupo.
_PAREN_ALIAS = re.compile(r"\(([A-Za-zÁÉÍÓÚÜÑ0-9][A-Za-zÁÉÍÓÚÜÑ0-9 ._-]{1,30})\)")
# Acrónimo precedido por dos puntos, p. ej. "CICOSVIDA: Ciencias ...".
_PREFIX_ALIAS = re.compile(r"^([A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑ0-9_-]{2,20})\s*:")


def group_aliases(group: str) -> set[str]:
    """Devuelve los acrónimos derivados del nombre de un grupo."""
    aliases: set[str] = set()
    for match in _PAREN_ALIAS.finditer(group):
        candidate = match.group(1).strip()
        if candidate and candidate != group:
            aliases.add(candidate)
    prefix = _PREFIX_ALIAS.match(group)
    if prefix:
        aliases.add(prefix.group(1).strip())
    return aliases
