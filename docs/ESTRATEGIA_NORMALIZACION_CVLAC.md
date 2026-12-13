# Estrategia de normalización, abreviaturas y acrónimos en CvLAC

> **Versión:** 1.0 | **Fecha:** 2026-12-13
> **Corpus analizado:** 17.029 hojas de vida
> **SHA-256 del lote:** `b41b3b41ab176b14cca8e214fdd9ef9211eda220e94e0d8bfe90865837bb47b8`
> **Estado:** estrategia, evidencia e integración inicial de alias institucionales en consulta; pendiente ampliar el catálogo con validación.
> **Historias:** HU-09 (acrónimos y equivalencias), HU-04/HU-05 (identificación y búsqueda), HU-10 (trazabilidad).

---

## 0. Resumen ejecutivo

CvLAC no tiene un vocabulario controlado. Los investigadores, grupos, instituciones y proyectos se escriben en texto libre, con mayúsculas inconsistentes, tildes omitidas, espacios dobles, siglas entre paréntesis, prefijos antes de dos puntos y errores de digitación. La estrategia no puede ser una lista cerrada de acrónimos: debe ser un **conjunto de reglas y niveles de confianza** que se apliquen a registros nuevos.

Hallazgos principales del corpus completo:

| Fenómeno | Evidencia |
|---|---|
| Nombres de investigadores | 17.019 nombres normalizados; 7 claves con variantes de escritura; 10 homónimos exactos; **1.640 claves parciales ambiguas** |
| Grupos | 397 grupos; 40 acrónimos entre paréntesis; 10 acrónimos como prefijo; 49 alias; **1 alias ambiguo** (`FPI`) |
| Instituciones | 548.411 menciones candidatas; 253.938 claves normalizadas crudas; una misma universidad puede tener **30–54 formas** |
| Proyectos | 70.718 bloques; solo **10** usan “Nombre del proyecto”; el patrón real es `Tipo de proyecto: … Inicio: … Fin: …` |
| Acrónimos | 34.801 candidatos; 3.738 ambiguos; 331 nombres taxonómicos filtrados |
| Abreviaturas | 587.594 menciones, en su mayoría bibliográficas (`v.`, `p.`, `fasc.`, `D.C.`, `pags.`) |

La conclusión es clara: **normalizar para buscar y agrupar, no para reescribir la fuente**. La identidad de una persona sigue siendo `cod_rh`; un alias de institución o proyecto solo se acepta con evidencia y confianza.

---

## 1. Objetivo y alcance

### 1.1 Objetivo

Definir cómo detectar, normalizar y validar variantes de escritura, abreviaturas y acrónimos en CvLAC, de modo que:

1. una consulta con “UNAL”, “U. Nacional” o “Universidad Nacional de Colombia” recupere lo mismo;
2. una consulta con un nombre parcial no atribuya la hoja a la persona equivocada;
3. un grupo con sigla (`GAIA`, `GITYD`) se resuelva sin codificar grupos a mano;
4. el proceso funcione con 17.029 registros y con los que se agreguen después;
5. la decisión sea trazable y auditable.

### 1.2 Alcance

Incluye:

- nombres de investigadores y sus variantes;
- nombres de grupos y sus acrónimos;
- instituciones en formación, experiencia y proyectos;
- títulos de proyectos;
- abreviaturas bibliográficas y taxonómicas;
- reglas de consulta y de indexación.

No incluye:

- resolución completa de entidades con NER;
- desambiguación automática de homónimos sin revisión;
- traducción de títulos;
- normalización de todo el texto libre a una ontología.

---

## 2. Corpus y método

### 2.1 Fuente

| Archivo | Uso |
|---|---|
| `Nueva informacion/database/investigadores_lote.csv` | 17.029 hojas, 23 columnas |
| `Nueva informacion/database/investigadores.csv` | Metadatos: nombre, departamento, grupo por `cod_rh` |
| `scripts/analyze_normalization.py` | Análisis reproducible y streaming |
| `data/processed/normalization_inventory.json` | Evidencia cuantificada |
| `data/processed/normalization_inventory.csv` | Top de variantes, instituciones, proyectos, acrónimos y abreviaturas |

### 2.2 Método

El script lee una hoja a la vez y mantiene contadores acotados. No carga las 17.029 hojas en memoria ni depende del tamaño del corpus. Las funciones de extracción viven en `backend/app/core/normalization.py` y están cubiertas por pruebas unitarias.

Se distingue entre:

- **evidencia exhaustiva:** nombres y grupos desde el CSV de metadatos;
- **evidencia candidata:** instituciones, proyectos, acrónimos y abreviaturas extraídos de texto libre, con ruido y necesidad de validación.

---

## 3. Hallazgos por tipo

### 3.1 Nombres de investigadores

El nombre canónico vive en el CSV de metadatos y se asocia a `cod_rh`. La variación de escritura es pequeña, pero la ambigüedad parcial es alta.

| Métrica | Valor |
|---|---:|
| Nombres normalizados | 17.019 |
| Claves con más de una forma de escritura | 7 |
| Homónimos exactos (mismo nombre, distinto `cod_rh`) | 10 |
| Claves parciales ambiguas (2–3 tokens) | **1.640** |

Ejemplos de variantes:

- `Juan Fernando Cucuyame  Morales` vs `Juan Fernando Cucuyame Morales` (doble espacio).
- `Francisco Javier Diaz Toledo` vs `Francisco Javier Díaz Toledo` (tilde).
- `Jose  Vericat` vs `JOSÉ  VERICAT` (mayúsculas y tilde).
- `ARNOLD ADRIAN CARVAJAL   MARTINEZ` vs `ARNOLD ADRIAN CARVAJAL MARTINEZ`.

Ejemplos de homónimos exactos:

- `arnold adrian carvajal martinez` → `0000017494`, `0001384605`.
- `francisco javier diaz toledo` → `0000738840`, `0001051024`.
- `claudia patricia leguizamon londono` → `0000000817`, `0001356109`.

**Regla:** normalizar el nombre para buscar, pero **nunca** fusionar dos `cod_rh` por nombre. La desambiguación se resuelve con `cod_rh`, enlace y contexto.

### 3.2 Grupos de investigación

| Métrica | Valor |
|---|---:|
| Grupos normalizados | 397 |
| Acrónimos entre paréntesis | 40 |
| Acrónimos como prefijo | 10 |
| Alias derivados | 49 |
| Alias ambiguos | 1 |

El único alias ambiguo detectado es `FPI`, asociado a dos grupos distintos:

- `GRUPO DE INVESTIGACIÓN EN INNOVACIÓN Y ESTRATEGIA (FPI)`
- `GRUPO DE INVESTIGACIÓN EN PROCESOS INDUSTRIALES SOSTENIBLES - GIPIND (FPI)`

**Regla:** `group_aliases()` puede derivar el alias del nombre, pero si un alias apunta a más de un grupo no se resuelve automáticamente; se exige contexto o revisión.

### 3.3 Instituciones

| Métrica | Valor |
|---|---:|
| Menciones candidatas | 548.411 |
| Claves normalizadas crudas | 253.938 |
| Formas de una misma universidad | 30–54 |

Las claves crudas no son 253.938 instituciones: muchas son la misma institución con colas de “Participantes”, “Productos asociados”, “Tipo de vinculación” o variantes de sede. Las principales formas sí son claras:

| Institución | Menciones |
|---|---:|
| Universidad de Antioquia | 5.387 |
| Universidad Tecnológica de Pereira | 4.188 |
| Universidad de La Guajira | 3.766 |
| Universidad de Córdoba | 3.735 |
| Universidad de Caldas | 3.560 |
| Universidad Nacional de Colombia | 3.505 |
| Universidad del Quindío | 3.473 |
| Universidad Industrial de Santander | 3.408 |
| Universidad del Cauca | 3.336 |
| Universidad de Cartagena | 3.182 |

Ejemplos de variación real:

- `UNIVERSIDAD NACIONAL DE COLOMBIA SEDE BOGOTA` (844) y 48 formas más con guion, coma, paréntesis, tilde o minúsculas.
- `Universidad Nacionalde Colombia` (2.978): falta el espacio entre “Nacional” y “de”.
- `UNIVERSIDAD TECNOLOGICA DEL CHOCO DIEGO LUIS CORDOBA` (735) y 53 variantes de tilde, mayúsculas y puntuación.
- `CORPORACIÓN UNIVERSITARIA DEL CARIBE - CECAR` (390) y 34 variantes.

**Regla:** separar la institución de la sede y de la cola administrativa. La sede (`Bogotá`, `Medellín`, `Amazonia`) es un atributo, no parte del nombre canónico. Las colas (`Participantes`, `Productos asociados`, `Tipo de vinculación`) se cortan. La variante sin espacio se corrige con un alias de alta confianza, no con una regla universal.

### 3.4 Proyectos

| Métrica | Valor |
|---|---:|
| Bloques de proyecto | 70.718 |
| Títulos candidatos distintos | 60.570 |
| Usan “Nombre del proyecto” | **10** |
| Usan `Tipo de proyecto` | 70.708 |

El patrón real es:

```
Tipo de proyecto: <tipo> <título> Inicio: <fecha> Fin: <fecha> Duración ... Resumen ...
```

Tipos observados:

| Tipo | Bloques |
|---|---:|
| Investigación y desarrollo | 54.101 |
| Sin tipo explícito | 8.456 |
| Extensión y responsabilidad social CTI | 8.151 |

**Regla:** no buscar “Nombre del proyecto”. Se debe parsear el bloque `Tipo de proyecto` y separar el tipo del título antes de `Inicio:`. Los títulos son únicos en su mayoría; no se deben fusionar por parecido. Los acrónimos dentro del título se tratan como acrónimos de proyecto, no como instituciones.

### 3.5 Acrónimos

| Métrica | Valor |
|---|---:|
| Candidatos | 34.801 |
| Entre paréntesis | 34.800 |
| Como prefijo en texto libre | 1 |
| Ambiguos (más de una expansión inmediata) | 3.738 |
| Nombres taxonómicos filtrados | 331 |

Los acrónimos más frecuentes no son solo instituciones. La lista incluye conceptos, organizaciones, técnicas y plataformas:

| Acrónimo | Menciones | Categoría probable |
|---|---:|---|
| TIC | 238 | Concepto |
| OCYT | 234 | Concepto |
| CENICAFÉ | 133 | Institución |
| OMS | 128 | Organización |
| ODS | 124 | Concepto |
| SIG | 116 | Técnica |
| IIAP | 110 | Institución |
| ITESM | 108 | Institución |
| PCT | 99 | Tratado |
| RSE | 98 | Concepto |
| UFRJ | 92 | Institución |
| IA | 84 | Concepto |

**Regla:** la categoría importa. Un acrónimo institucional se puede usar como alias de una institución; un concepto (`TIC`, `ODS`, `RSE`) no. Un acrónimo técnico (`HPLC`, `IoT`) se normaliza para búsqueda, pero no se convierte en institución.

### 3.6 Abreviaturas

| Abreviatura | Menciones | Uso probable |
|---|---:|---|
| `v.` | 137.675 | Bibliográfico |
| `p.` | 134.612 | Bibliográfico |
| `fasc.` | 99.932 | Bibliográfico |
| `D.C.` | 26.932 | Geográfico |
| `pags.` | 12.414 | Bibliográfico |
| `S.A.` | 6.112 | Societario |
| `www.` | 5.299 | URL |
| `google.` | 2.960 | URL |

**Regla:** las abreviaturas bibliográficas no son alias de instituciones. Se mantienen en el texto original y se excluyen del diccionario de entidades. `S.A.` y `S.A.S.` identifican naturaleza jurídica, no una organización concreta.

### 3.7 Nombres taxonómicos

Expresiones como `(ANNONACEAE)`, `(ORCHIDACEAE)` o `(EUPHORBIACEAE)` parecen acrónimos por las mayúsculas y los paréntesis, pero son **familias taxonómicas**. Se detectaron 331 menciones.

**Regla:** los sufijos `-aceae`, `-idae`, `-ales`, `-ineae`, `-oideae` se clasifican como taxones y se excluyen del diccionario de acrónimos institucionales.

---

## 4. Tipología de patrones

| Patrón | Ejemplo | Extracción | Confianza inicial |
|---|---|---|---|
| Nombre completo + acrónimo entre paréntesis | `Grupo ... (GAIA)` | Texto anterior al paréntesis | Alta si las iniciales coinciden |
| Acrónimo como prefijo | `CICOSVIDA: Ciencias ...` | Texto posterior a los dos puntos | Alta |
| Sigla en mayúsculas sin expansión | `UNAL`, `IIAP` | Token en mayúsculas | Baja: requiere contexto o catálogo |
| Sigla mixta | `UdeA`, `QuanTIC` | Paréntesis o prefijo | Media |
| Variante de nombre | `Nacionalde`, `Diaz`/`Díaz` | Normalización + alias | Alta si es variante conocida |
| Sede | `... Sede Bogotá` | Separar institución y sede | Alta |
| Cola administrativa | `... Participantes Nombre:` | Cortar en delimitador | Alta |
| Bloque de proyecto | `Tipo de proyecto: ... Inicio:` | Parsear bloque | Alta |
| Abreviatura bibliográfica | `v.`, `p.`, `fasc.` | Contexto bibliográfico | Alta como abreviatura, no como entidad |
| Taxón | `(ANNONACEAE)` | Sufijo taxonómico | Alta como taxón, no como acrónimo |

---

## 5. Estrategia de normalización

### 5.1 Principios

1. **La fuente no se reescribe.** Se conserva el texto original para citas y trazabilidad; la normalización es una capa de búsqueda.
2. **La identidad de personas es `cod_rh`.** Nunca se fusionan dos personas por nombre.
3. **Los alias se aceptan con evidencia.** Un alias tiene fuente, confianza y fecha.
4. **Lo desconocido no se inventa.** Si no hay expansión validada, el acrónimo se conserva como token.
5. **La ambigüedad se declara.** Si un alias apunta a dos entidades, no se resuelve sin contexto.
6. **El proceso es incremental.** Debe funcionar con 17.029 registros y con lotes nuevos.

### 5.2 Niveles

| Nivel | Qué hace | Dónde se usa |
|---|---|---|
| Texto | Unicode, tildes, mayúsculas, espacios, puntuación | `fold_text`, `normalize_key` |
| Búsqueda | Tokenización, FTS, sinónimos, alias | Índice de evidencia y consultas |
| Identidad | `cod_rh` para personas; grupo canónico para grupos | Metadatos y payload |
| Entidad | Alias de institución/proyecto con confianza | Diccionario versionado |
| Presentación | Texto original en la respuesta | Citas y fuentes |

### 5.3 Reglas de extracción y validación

| Caso | Extracción | Validación | Acción |
|---|---|---|---|
| Acrónimo entre paréntesis | Ventana de hasta 8 palabras antes | Iniciales o catálogo; contexto | Alias de alta confianza si coincide |
| Acrónimo como prefijo | Ventana de hasta 8 palabras después | Iniciales o catálogo | Alias de alta confianza |
| Token en mayúsculas | Token aislado | Contexto, frecuencia, categoría | No usar solo; marcar para revisión |
| Sigla mixta | Paréntesis o prefijo | Contexto | Alias de confianza media |
| Variante de nombre | Normalización | Diferencia solo de caso/tilde/espacio | Misma clave, mismo `cod_rh` |
| Variante de institución | Normalización | Alias conocido o revisión | Alias con confianza |
| Sede | Separar antes de “Sede” | Catálogo de sedes | Institución + atributo sede |
| Cola administrativa | Cortar en delimitador | Lista de delimitadores | Descartar la cola |
| Proyecto | Bloque `Tipo de proyecto` | Título antes de `Inicio:` | Título candidato |
| Abreviatura | Punto final | Contexto | Diccionario aparte |
| Taxón | Sufijo taxonómico | Lista de sufijos | Excluir de acrónimos |

### 5.4 Resolución de acrónimos

Un acrónimo se resuelve solo si se cumple al menos una condición:

1. **Expansión explícita:** aparece entre paréntesis o después de dos puntos.
2. **Coincidencia de iniciales:** las letras del acrónimo coinciden con las iniciales de la expansión, ignorando conectores.
3. **Catálogo validado:** el alias está en el diccionario con fuente y confianza alta.
4. **Contexto institucional:** aparece junto a “Universidad”, “Instituto”, “Grupo”, “Centro”, etc.

Si hay más de una expansión, se marca `ambiguous` y no se elige automáticamente. Ejemplos reales:

- `HPLC`: “cromatografía líquida de alta eficiencia” vs “alta resolución”.
- `UNESP`: variantes de “Universidade Estadual Paulista”.
- `CCPE` / `CCGE`: “campos clonales a pequeña/gran escala”.

### 5.5 Diccionario de alias

Esquema propuesto:

```json
{
  "alias": "UNAL",
  "canonical": "Universidad Nacional de Colombia",
  "kind": "institution",
  "source": "parenthetical|prefix|catalog|manual",
  "confidence": "alta|media|baja",
  "evidence": "cod_rh o fragmento",
  "version": "aliases_v1"
}
```

Reglas:

- `kind`: `institution`, `group`, `project`, `person`, `concept`, `technique`, `taxon`, `bibliographic`.
- `confidence`: alta solo con expansión explícita o catálogo aprobado.
- `evidence`: `cod_rh`, URL o fragmento; nunca una afirmación sin fuente.
- `version`: permite reconstruir el índice y auditar cambios.
- Los alias de personas no se usan para fusionar; solo para buscar.

### 5.6 Pipeline para registros nuevos

```
CSV nuevo
  → normalizar texto (fold_text)
  → extraer candidatos (paréntesis, prefijo, mayúsculas, proyectos)
  → clasificar (institución, grupo, proyecto, concepto, taxón, bibliográfico)
  → validar (iniciales, catálogo, contexto)
  → alias en staging (no en producción sin revisión)
  → indexar texto original + clave normalizada
  → consulta: normalizar, expandir alias, buscar, fallback al original
```

El pipeline es **idempotente**: el mismo registro produce el mismo alias y la misma clave. Los alias nuevos se agregan a un archivo versionado; no se hardcodean en el código.

### 5.7 Consulta e indexación

- **Consulta:** normalizar la pregunta, expandir alias de alta confianza, buscar en FTS y en vectores; si no hay resultados, reintentar con el texto original.
- **Indexación:** guardar el texto original y una clave normalizada en el payload; el índice FTS ya usa `remove_diacritics 2`.
- **Grupos:** derivar alias del nombre con `group_aliases`; si el alias es ambiguo, no expandir sin contexto.
- **Instituciones:** usar el diccionario de alias; no aplicar fuzzy matching global.
- **Proyectos:** normalizar el título para búsqueda; no fusionar proyectos distintos por parecido.

---

## 6. Implementación actual y brechas

### 6.1 Lo que ya existe

| Componente | Estado |
|---|---|
| `core/normalization.py` | `fold_text`, `normalize_key`, extracción de acrónimos y abreviaturas, con pruebas |
| `AcronymNormalizer` | Acepta un mapeo inyectado; no hardcodea |
| `data/processed/acronym_aliases.json` | Catálogo inicial de 9 entradas (8 instituciones; dos grafías de CENICAFÉ) |
| `dependencies._get_acronym_aliases` | Carga el catálogo y lo aplica solo a consultas |
| `core/affiliations.py` | Deriva alias de grupos desde el nombre |
| Índice FTS5 | Tokenizador `unicode61 remove_diacritics 2` |
| `normalize_phrase` | Minúsculas, sin tildes, espacios simples |
| `DeterministicQueryAnalyzer` | Coincidencia de nombres y afiliaciones sin LLM |
| `NameDirectory` | Nombres canónicos desde metadatos |

### 6.2 Brechas

1. **El catálogo inicial es pequeño.** La API ya inyecta 9 entradas de acrónimos institucionales de alta confianza, pero falta ampliarlo con revisión y con alias de grupos no ambiguos.
2. **No hay catálogo completo de instituciones.** El inventario muestra 30–54 variantes por universidad; la canonicalización es una fase posterior.
3. **No hay parser de proyectos.** El texto de proyectos se indexa, pero no se separa tipo/título.
4. **Los tokens en mayúsculas no se clasifican.** Mezclan nombres, códigos bibliográficos, taxones y acrónimos.
5. **El archivo de alias no incluye confianza por entrada.** Tiene versión y fuente global; falta el detalle por alias.
6. **El mapeo del arnés de evaluación sigue siendo manual** (`ACRONYM_MAPPING`), no derivado del catálogo.

---

## 7. Validación y métricas

### 7.1 Pruebas unitarias

`backend/tests/unit/test_normalization.py` cubre:

- tildes y mayúsculas;
- puntuación y espacios;
- acrónimo entre paréntesis;
- acrónimo como prefijo;
- mayúsculas y stopwords;
- abreviaturas con uno o varios puntos.

### 7.2 Verificación sobre el corpus

- 17.029 filas procesadas sin cargar el corpus en memoria.
- 17.019 nombres normalizados; 10 homónimos exactos; 1.640 claves parciales ambiguas.
- 397 grupos; 49 alias; 1 alias ambiguo.
- 70.718 bloques de proyecto; 10 usan “Nombre del proyecto”.
- 34.801 acrónimos; 3.738 ambiguos; 331 taxones filtrados.

### 7.3 Relación con las HU

| HU | Cómo contribuye |
|---|---|
| HU-04 | Identificación de investigadores y nombres parciales |
| HU-05 | Búsqueda temática y por afiliación |
| HU-09 | Acrónimos, abreviaturas y falsas equivalencias |
| HU-10 | Trazabilidad: el texto original y la fuente se conservan |

### 7.4 Métricas futuras

- Cobertura de acrónimos con expansión validada.
- Precisión de expansión (alias correctos / alias propuestos).
- Tasa de falsas equivalencias (debe ser 0 en aceptación).
- Cobertura de consultas con sigla en el conjunto B.
- Mejora de `Author Recall@10` en consultas con alias.

### 7.5 Reproducción

```powershell
# Análisis completo del corpus (streaming)
python scripts/analyze_normalization.py

# Pruebas de las funciones de normalización
python -m pytest backend/tests/unit/test_normalization.py -q
```

Salidas:

- `data/processed/normalization_inventory.json`: resumen, top 30 por categoría y hashes.
- `data/processed/normalization_inventory.csv`: top 300 de variantes, instituciones, proyectos, acrónimos y abreviaturas.
- `scripts/analyze_normalization.py --limit 1000`: corrida de humo sin cambiar la lógica.

El script no depende de la muestra de 1.000: procesa cualquier lote con el mismo contrato CSV y conserva solo contadores acotados.

---

## 8. Limitaciones

1. **Instituciones:** la extracción es heurística; 253.938 claves crudas incluyen colas y sedes. No se afirma que sean 253.938 instituciones.
2. **Proyectos:** los títulos son únicos y el tipo no siempre está explícito; la separación tipo/título requiere revisión en casos límite.
3. **Acrónimos:** las mayúsculas no son prueba de acrónimo; nombres, códigos y taxones comparten el patrón.
4. **Ambigüedad:** 3.738 acrónimos tienen más de una expansión inmediata; no se resuelven sin contexto.
5. **Abreviaturas:** la mayoría son bibliográficas; no deben entrar al diccionario de entidades.
6. **Cobertura:** el inventario es evidencia, no una lista exhaustiva de todas las variantes del corpus.

---

## 9. Recomendaciones

### Fase 1 — Normalización de consulta (bajo riesgo)

- Mantener `fold_text` y `normalize_key` como capa común.
- Ampliar el catálogo `acronym_aliases.json` con alias revisados; ya está inyectado en consulta.
- Expandir solo alias con evidencia; si no, conservar el token.
- No aplicar el catálogo al texto indexado: la fuente se conserva.

### Fase 2 — Instituciones y grupos

- Construir un catálogo de instituciones con alias de alta confianza a partir del top del inventario.
- Separar sede y cola administrativa.
- Revisar manualmente el alias ambiguo `FPI` y los casos de siglas repetidas.

### Fase 3 — Proyectos

- Implementar el parser `Tipo de proyecto → título → Inicio`.
- Indexar el título normalizado sin perder el original.
- No fusionar proyectos por similitud.

### Fase 4 — Evaluación

- Medir HU-09/V-F14 con los casos `B-X` y `B-D`.
- Verificar cero falsas equivalencias.
- Revisar que el corpus nuevo produzca los mismos alias y claves.

---

## 10. Referencias

- `docs/REGLAS_PROYECTO.md` — arquitectura, estilo y pruebas.
- `docs/REGLAS_DATOS_CSV.md` — contrato de datos.
- `docs/ANALISIS_ESTRUCTURA_CVLAC.md` — campos y valor de cada subítem.
- `docs/PLAN_VALIDACION.md` — HU-09, V-F14 y criterios de aceptación.
- `backend/app/core/normalization.py` — funciones puras y pruebas.
- `scripts/analyze_normalization.py` — análisis reproducible.
- `data/processed/normalization_inventory.json` y `.csv` — evidencia.
- `data/eval/acceptance/acceptance_manifest.json` — conjunto B y hashes.

---

**Fin del documento.**
