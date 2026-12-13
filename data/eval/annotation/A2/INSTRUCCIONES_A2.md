# Instrucciones para A2

Eres el **segundo anotador independiente**. No debes ver `qrels_A1.csv`,
`casos_revision.csv` de A1 ni las respuestas del sistema.

## Material

- `casos_A2.csv`: los 18 casos que debes revisar.
- `casos_A2_revision.csv`: marca `ok`, `corregir` o `duda` y comenta.
- `qrels_A2.csv`: para los casos generales/relacionales, marca cada autor.
- `../../acceptance/acceptance_all.csv` y `acceptance_all_metadata.csv`: corpus B.
- `../../../../docs/GUIA_ANOTACION_ACEPTACION.md`: reglas generales.

## Qué hacer

1. Para negativas/comparativas: verifica el comportamiento esperado y anota
   `ok`/`corregir`/`duda` en `casos_A2_revision.csv`.
2. Para generales/relacionales: en `qrels_A2.csv`, marca `relevante=1` solo si
   el autor tiene evidencia real del tema en su hoja; `0` si no.
   Completa `seccion_evidencia` y `hecho_clave`.
3. No edites `casos_A2.csv`; usa `casos_A2_revision.csv` para observaciones.
4. No consultes la anotación de A1.

## Criterio

- Un autor es relevante si al menos un fragmento de su hoja responde al tema.
- No basta con que aparezca la palabra de pasada.
- En relacionales, deben cumplirse **las dos** condiciones.
- En negativas, verifica que el término no tenga cobertura en el corpus B y en
  el corpus completo cuando aplique.

## Entrega

Cuando termines, avisa a A3. No cambies los archivos de A1.
