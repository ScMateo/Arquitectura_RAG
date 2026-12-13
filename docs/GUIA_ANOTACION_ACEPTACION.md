# Guía de anotación del conjunto de aceptación B

> **Objetivo:** construir la verdad de referencia de los 60 casos de aceptación
> sobre el conjunto B, de forma independiente de la muestra de desarrollo A.
> **Conjunto B:** 200 investigadores base + 20 de suplemento de homónimos
> (3 controles de A, documentados). El base no comparte `cod_rh` con A.
> **Regla de oro:** no se ajusta el sistema con B. Si se cambia un prompt,
> umbral o configuración después de ver B, la corrida de aceptación se invalida.

---

## 1. Roles

| Rol | Responsabilidad |
|---|---|
| **A1** | Anota de forma independiente autores relevantes, secciones y hechos clave |
| **A2** | Segunda pasada independiente (test-retest) o segundo anotador humano si existe |
| **A3** | Adjudica discrepancias y firma la versión final de los qrels |
| **Evaluador** | Ejecuta el sistema, guarda respuestas y calcula métricas; no anota |

El plan original exige **dos anotadores humanos independientes** y un tercero
para adjudicar. Si solo hay una persona, no se puede calcular el κ humano-humano
del §5.4. En ese caso se aplica el protocolo de la sección 1.1 y se declara la
limitación en el informe de aceptación.

### 1.1 Protocolo con un solo anotador

Cuando solo hay una persona disponible:

1. **A1** anota los 60 casos en una primera pasada.
2. Se espera al menos **48 horas**.
3. **A1** vuelve a anotar, sin mirar la primera pasada, un **30 % aleatorio**
   de los casos, incluyendo el **100 % de negativas y comparativas**.
4. Se calcula el **κ intra-anotador** entre la primera y la segunda pasada.
   El objetivo es **κ ≥ 0,80**; si es menor, se revisa la rúbrica y se repite
   el 20 %.
5. **A3** (el evaluador) revisa las discrepancias y firma la versión final.
6. El informe declara: “una sola persona anotadora; no se dispone de κ
   humano-humano; se reporta κ intra-anotador y se limita la inferencia”.
7. Si el director exige κ humano-humano, será necesario incorporar una segunda
   persona para el 30 % doble-anotado y el 100 % de negativas/comparativas.

Este protocolo **no es equivalente** a dos anotadores independientes. Es una
adaptación documentada, no un cumplimiento estricto del §5.4.

> **No se debe documentar como “dos evaluadores”.** Es una sola persona con dos
> pasadas separadas en el tiempo. Si el requisito institucional exige dos
> personas, hace falta una segunda persona para el 30 % doble-anotado y el
> 100 % de negativas/comparativas; el test-retest no sustituye el κ
> humano-humano.

## 2. Materiales

| Archivo | Contenido |
|---|---|
| `data/eval/acceptance/real_sample_acceptance_200.csv` | Corpus base B (200) |
| `data/eval/acceptance/acceptance_supplement.csv` | Suplemento de homónimos (20) |
| `data/eval/acceptance/acceptance_all.csv` | Base + suplemento (219, para indexar) |
| `data/eval/acceptance/acceptance_manifest.json` | `cod_rh`, banderas, hashes y composición |
| `data/eval/acceptance/representativeness.json` | TVD y mínimos de representatividad |
| `data/eval/acceptance/homonym_pairs.csv` | Pares de homónimos y marca `en_A` |
| `data/eval/acceptance/ambiguous_names.csv` | Claves parciales ambiguas de B |
| `data/eval/cases_acceptance.draft.jsonl` | Borrador de los 60 casos (se entrega aparte) |
| `data/eval/annotation/qrels_A1.csv` | Plantilla de anotación de A1 |
| `data/eval/annotation/qrels_A2.csv` | Plantilla de la segunda pasada (test-retest) |
| `data/eval/annotation/correcciones.csv` | Correcciones de consulta, referencia o hechos |
| `data/eval/annotation/adjudicacion.csv` | Decisiones de A3 |

## 3. Composición de los 60 casos

| Tipo | N | Qué se anota |
|---|---:|---|
| Puntual | 10 | Investigador, sección y hechos atómicos |
| General | 8 | Autores relevantes para un tema |
| Relacional | 6 | Autores que cumplen dos condiciones |
| Comparativa | 6 | Cifras oficiales y ganador |
| Negativa | 6 | Ausencia verificada y motivo |
| Conteo | 4 | Cifra exacta y fuente |
| Afiliación | 4 | Lista exacta de integrantes |
| Desambiguación | 4 | Candidatos y `cod_rh` correctos |
| Multi-turno | 4 | Respuesta esperada por turno |
| Resumen | 3 | Hechos que deben aparecer y hechos prohibidos |
| Acrónimo | 3 | Denominación completa y equivalencia |
| Fuente/enlace | 2 | URL y `cod_rh` |
| **Total** | **60** | |

## 4. Esquema de un caso

Cada línea de `cases_acceptance.jsonl` debe tener:

```json
{
  "id": "B-P01",
  "tipo": "puntual",
  "consulta": "¿Cuál es la formación académica de [investigador]?",
  "dificultad": "facil|media|dificil",
  "split": "aceptacion",
  "autores_objetivo": ["Nombre exacto"],
  "cod_rh": ["0000000000"],
  "secciones_esperadas": ["formacion_academica"],
  "autores_relevantes": ["Nombre exacto"],
  "hechos_clave": ["Doctorado en ...", "1985-1989"],
  "respuesta_referencia": "Texto breve con los hechos y la fuente.",
  "fuentes_esperadas": ["https://...cod_rh=..."],
  "motivo_negativa": null,
  "turnos": [],
  "anotadores": ["A1", "A2"],
  "kappa": null,
  "version_corpus": "acceptance_b_v1@sha256:...",
  "version_qrels": "qrels_v1"
}
```

Campos obligatorios: `id`, `tipo`, `consulta`, `dificultad`, `split`,
`autores_relevantes`, `hechos_clave`, `respuesta_referencia`, `version_corpus`.
Para negativas, `autores_relevantes = []` y `motivo_negativa` debe ser
`fuera_de_dominio` o `sin_cobertura`. Para multi-turno, `turnos` contiene la
secuencia y la respuesta esperada de cada turno.

> **Excepción del borrador:** en los casos generales y relacionales,
> `autores_relevantes` queda vacío y la lista léxica vive en `candidatos`. Al
> terminar la anotación, `autores_relevantes` se llena con los candidatos
> marcados como relevantes y `qrels_estado` pasa de `pendiente` a `anotado`.

## 5. Reglas por tipo

### Puntual
- La respuesta de referencia se copia de la sección del CSV, no del sistema.
- Los hechos clave son atómicos: título, institución, año, cargo.
- Si la sección está vacía, el caso debe declararlo y no inventar.

### General
- La lista de autores relevantes se construye con la unión de:
  1. búsqueda léxica sobre el corpus B,
  2. búsqueda densa top-50,
  3. búsqueda híbrida top-50.
- Dos anotadores marcan cada autor como `relevante` o `no_relevante`.
- Un autor es relevante si tiene al menos un fragmento que responde al tema,
  no si solo menciona la palabra de pasada.
- Se registra la sección de evidencia y una cita breve.

### Relacional
- Se aplican las dos condiciones: afiliación **y** tema.
- No se acepta un autor que cumpla solo una.
- La lista se revisa contra el CSV de metadatos y el texto de la hoja.

### Comparativa
- Las cifras se calculan con `RecordCounter` sobre la hoja completa; no se
  cuentan los fragmentos recuperados.
- Se anotan las dos cifras y el ganador.
- Si las cifras son cercanas, se revisa dos veces.

### Negativa
- `fuera_de_dominio`: la pregunta no pertenece a CvLAC (p. ej., capital de Francia).
- `sin_cobertura`: el tema es del dominio pero ningún investigador de B lo trata.
- La ausencia se verifica con búsqueda exhaustiva en todo el corpus, no solo en B.
- Si aparece un autor relevante, el caso se reclasifica como positivo.

### Conteo
- La cifra se obtiene de `RecordCounter` y se contrasta con el campo original.
- Se revisa el 100 % de los conteos.
- La respuesta de referencia incluye la cifra y la hoja de vida.

### Afiliación
- La lista se obtiene del índice inverso del CSV de metadatos.
- Se contrasta con `investigadores.csv`.
- Se anota el número exacto y la lista completa.

### Desambiguación
- Se usan nombres parciales que coinciden con más de un `cod_rh`.
- Se anotan todos los candidatos y sus enlaces.
- No se acepta atribuir la hoja a una sola persona si hay ambigüedad.
- Los homónimos exactos del suplemento se marcan como `control_A` si un miembro
  está en A; no se mezclan con las métricas agregadas.

### Multi-turno
- Se anota la respuesta esperada de cada turno.
- El segundo turno debe resolver la correferencia sin cambiar de investigador.
- Se registra el historial mínimo necesario.

### Resumen
- Se anotan los hechos que **deben** aparecer y los que **no** deben aparecer.
- La fidelidad se mide contra esos hechos, no contra el estilo.
- No se copia la respuesta del sistema.

### Acrónimo
- Se anota la denominación completa registrada en el corpus.
- Se verifica que el acrónimo no se confunda con otro grupo o institución.

### Fuente/enlace
- Se anota la URL completa y el `cod_rh`.
- Se comprueba que la URL responde y que el `cod_rh` coincide.

## 6. Correcciones de los casos deterministas

Para no editar el JSONL a mano, usa `data/eval/annotation/correcciones.csv`:

```csv
case_id,campo,valor_nuevo,comentario
B-P01,hechos_clave,"Doctorado en Química; 1985-1989","El extracto crudo se reemplaza por hechos atómicos"
B-K01,respuesta_referencia,"48 artículos","Verificado contra RecordCounter"
```

`campo` puede ser `consulta`, `respuesta_referencia`, `hechos_clave`,
`fuentes_esperadas` o `seccion`. El evaluador aplica estas correcciones al
borrador antes de la corrida final.

## 7. qrels y acuerdo

Para cada caso general o relacional, cada anotador llena:

```csv
case_id,autor,cod_rh,relevante,seccion_evidencia,hecho_clave,comentario
```

Reglas:
- `relevante` = 1 o 0.
- `seccion_evidencia` = sección CvLAC donde está la evidencia.
- `hecho_clave` = cita breve que justifica la relevancia.
- No se deja una fila vacía; si no hay evidencia, `relevante=0`.

Acuerdo:
- Se doble-anota el **100 % de negativas y comparativas** y al menos el **30 %
  del total**.
- Se calcula **kappa de Cohen** por tipo y global.
- Se exige **κ ≥ 0,70**.
- Si κ < 0,70, se revisa la rúbrica y se re-anota el 20 %.
- A3 adjudica las discrepancias y registra el motivo.

## 8. Verificación de negativas

1. Buscar el término en todo el corpus, no solo en B.
2. Revisar sinónimos y variantes ortográficas.
3. Si hay un autor con evidencia, reclasificar como positivo.
4. Registrar el término, la búsqueda y el resultado.
5. No usar una negativa si el término aparece en el corpus aunque sea en otra
   sección.

## 9. Respuesta de referencia

- Se redacta con los hechos y la fuente.
- No se copia la respuesta del sistema.
- No se incluyen datos que no estén en la hoja.
- Si el caso es negativo, la referencia es el rechazo canónico.
- Se revisa que las cifras coincidan con `RecordCounter`.

## 10. Lista de verificación antes de firmar

- [ ] Los 60 casos tienen `id`, tipo, consulta y referencia.
- [ ] Cada caso positivo tiene al menos un hecho clave y una fuente.
- [ ] Cada negativa tiene motivo y verificación de ausencia.
- [ ] Los conteos están revisados al 100 %.
- [ ] Las afiliaciones se contrastaron con el CSV.
- [ ] Los enlaces tienen `cod_rh` correcto.
- [ ] Los casos de B no comparten investigadores con A, salvo los controles
      de homónimos documentados.
- [ ] Se doble-anotó al menos el 30 % y el 100 % de negativas/comparativas.
- [ ] κ ≥ 0,70 o existe plan de re-anotación.
- [ ] La versión del corpus y de los qrels está registrada.

## 11. Qué no se debe hacer

- No mirar la respuesta del sistema antes de anotar.
- No cambiar el sistema después de ver B.
- No usar la respuesta del sistema como referencia.
- No contar solo los fragmentos recuperados para una cifra.
- No aceptar un autor por una coincidencia léxica sin evidencia.
- No mezclar los controles de A con las métricas agregadas de B.

## 12. Tiempo estimado

| Actividad | Tiempo |
|---|---:|
| Lectura de la guía y del manifiesto | 30 min |
| Anotación A1 de los 60 casos | 6–8 h |
| Anotación A2 de los 60 casos | 6–8 h |
| Adjudicación y cálculo de κ | 2–3 h |
| Correcciones y firma | 1–2 h |

La anotación se puede repartir en varias sesiones; lo importante es que A1 y A2
trabajen por separado y que A3 resuelva después.

---

**Fin de la guía.**
