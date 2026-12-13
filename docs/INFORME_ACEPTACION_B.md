# Conjunto de aceptación B — estado y evidencia

> **Fecha:** 2026-12-13
> **Estado:** corpus B construido, indexado y probado; los 60 casos están
> **congelados en v1** y pendientes de la anotación A1/A2.
> **Regla:** B no se usa para ajustar el sistema. Cualquier cambio posterior
> invalida la corrida de aceptación.

---

## 1. Composición

| Elemento | Valor |
|---|---|
| Corpus total | 17.029 `cod_rh` útiles (el plan redondea a 17.030) |
| Muestra de desarrollo A | 1.000 `cod_rh` |
| Candidatos para B | **16.029** |
| Base B | **200** investigadores |
| Suplemento de homónimos | **20** (pares completos; 3 miembros de A como control) |
| Conjunto combinado para indexar | **219** únicos (1 coincide entre base y suplemento) |
| Solapamiento base B ∩ A | **0** |
| Colección | `cvlac_acceptance` |
| Casos | **60** (v1 congelada; SHA-256 `2bb7b0e5…`) |

El suplemento incluye 3 `cod_rh` que también están en A. Se conservan para que
los pares de homónimos queden completos y se marcan como control; no se usan en
las métricas agregadas de B.

## 2. Representatividad

| Variable | Resultado | Criterio | Estado |
|---|---|---|---|
| Departamento (TVD) | **0,043** | ≤ 0,10 | Cumple |
| Terciles de productividad (TVD) | **0,0468** | ≤ 0,10 | Cumple |
| Mediana de tamaño de grupo | **34 vs 34** | Diferencia ≤ 1 | Cumple |
| Perfiles pobres | **70 / 200 = 35 %** | ≥ 20 % | Cumple |
| Multi-afiliación | **11** | ≥ 5 | Cumple |
| Nombres parciales ambiguos | **88** | ≥ 10 | Cumple |
| Departamentos cubiertos | **26 / 26** | — | Completo |

## 3. Hashes de la fuente y de B

| Archivo | SHA-256 |
|---|---|
| `Nueva informacion/database/investigadores_lote.csv` | `b41b3b41ab176b14cca8e214fdd9ef9211eda220e94e0d8bfe90865837bb47b8` |
| `Nueva informacion/database/investigadores.csv` | `1756707f0c3629a1c6c95e11e32fd9300b944b6615676435d42a3ce9bc8baa35` |
| `data/processed/real_sample_1000.csv` (A) | `1016216c281f43563a3d8a9b2b8444fd9c45c3f08d3434870b57025132ca73b4` |
| `data/eval/acceptance/real_sample_acceptance_200.csv` | `681383a85979ea5d7bbe242506712e3db66010f2f9496d84762ab7a8008d8a4a` |
| `data/eval/acceptance/acceptance_all.csv` | `592ab46af14043c96729dcf3db7a7622728d2e9250e7897b67cfd5dbbdfb8ae8` |
| `data/eval/acceptance/acceptance_all_metadata.csv` | `a7971156c7fa824407b5483d3b5817cfad0300abd549653d5672e2b7c6712c6a` |

El manifiesto completo, con la lista de `cod_rh` y sus banderas, está en
`data/eval/acceptance/acceptance_manifest.json`.

## 4. Indexación

| Métrica | Resultado |
|---|---|
| Fragmentos indexados | **3.302** |
| Puntos en Qdrant | **3.296** |
| Tiempo | **1.635,6 s** (~27,3 min) |
| Tasa | **2,02 fragmentos/s** |
| Índice de evidencia FTS5 | **3.296 fragmentos, 209 autores, 8,9 MB** |
| Investigadores con `researcher_id` indexado | **219 / 219** |

La diferencia entre fragmentos y puntos se debe a identificadores lógicos
duplicados que Qdrant consolida; no hay investigadores sin indexar.

## 5. Casos de aceptación (v1 congelada)

| Tipo | Casos | Estado |
|---|---:|---|
| Puntual | 10 | Referencia tomada del CSV; revisar redacción |
| General | 8 | Candidatos léxicos (7–12 por caso); qrels pendientes |
| Relacional | 6 | Candidatos léxicos (2–8 por caso); qrels pendientes |
| Comparativa | 6 | Cifras de `RecordCounter`; revisar |
| Negativa | 6 | 2 fuera de dominio + 4 sin cobertura verificada |
| Conteo | 4 | Cifras de `RecordCounter` |
| Afiliación | 4 | Listas del CSV de metadatos |
| Desambiguación | 4 | Nombres parciales con 2–4 candidatos |
| Multi-turno | 4 | Pares de conteos con cifras distintas |
| Resumen | 3 | Hechos clave y conteos |
| Acrónimo | 3 | GITYD, QuanTIC, GIMPOAT |
| Fuente/enlace | 2 | URL y `cod_rh` |
| **Total** | **60** | |

Archivos:

- `data/eval/cases_acceptance.v1.jsonl` (**congelado**, SHA-256
  `2bb7b0e5388e3e05…`)
- `data/eval/annotation/qrels_A1.csv` (94 filas)
- `data/eval/annotation/A2/casos_A2.csv` (18 casos: 12 negativas/comparativas +
  6 generales/relacionales)
- `data/eval/annotation/A2/qrels_A2.csv` (35 filas)
- `data/eval/annotation/A2/INSTRUCCIONES_A2.md`
- `data/eval/annotation/casos_revision.csv` (60 filas)
- `docs/GUIA_ANOTACION_ACEPTACION.md`

### Negativas verificadas

Se comprobó el corpus completo y se eligieron términos con **cero apariciones**:

- computación neuromórfica
- fotónica de silicio
- derecho espacial
- energía de fusión

Más dos casos fuera de dominio: capital de Francia y receta de paella. Los
términos iniciales (“computación cuántica”, “astrofísica”, “derecho penal”,
“tecnología”, etc.) se descartaron porque **sí aparecen** en el corpus.

## 6. Diagnóstico de recuperación (previo a qrels)

Corrida sobre los 60 casos con `--use-candidates`, usando la lista léxica como
relevancia **provisional**. No es una métrica de aceptación.

| Métrica | Global | Puntual | General | Relacional | Comparativa |
|---|---:|---:|---:|---:|---:|
| `Precision@5` | 0,767 | 0,900 | 0,700 | 0,400 | 1,000 |
| `Recall@10` / `Author Recall@10` | 0,847 | 1,000 | 0,531 | 0,861 | 1,000 |
| `MRR@10` | 0,908 | 0,900 | 0,938 | 0,792 | 1,000 |
| `nDCG@10` | 0,845 | 0,900 | 0,668 | 0,833 | 1,000 |
| `Author Precision@10` | 0,738 | 1,000 | 0,558 | 0,277 | 1,000 |
| Latencia P50 / P95 | 89,5 / 171,4 ms | — | — | — | — |

La recuperación puntual, comparativa y de conteo es sólida. General y
relacional dependen de los qrels humanos: la lista léxica incluye candidatos que
pueden no ser relevantes, así que estas cifras no deben compararse todavía con
los umbrales de §11.1.

## 7. Prueba del flujo real sobre B

Consultas deterministas contra `cvlac_acceptance` (0 tokens):

| Consulta | Resultado |
|---|---|
| ¿Qué investigadores trabajan en cáncer? | 9 autores con evidencia |
| ¿Cuántos artículos ha publicado Carlos Alberto OROZCO HINCAPIE? | 48 artículos |
| ¿Quiénes integran el grupo GITYD? | 3 investigadores |
| ¿Qué investigadores trabajan en computación neuromórfica? | rechazo correcto |
| Enlace de Meredith Leonor Jiménez Cárdenas | URL con `cod_rh=0001034510` |

## 8. Lo que falta para cerrar B

1. **Anotación de los 60 casos y qrels.** A1 anota los 60; A2 anota de forma
   independiente el 30 % aleatorio y el 100 % de negativas y comparativas.
   A3 adjudica y se calcula κ humano-humano (≥ 0,70).
2. **Adjudicación A3** y llenado de `autores_relevantes`, `hechos_clave` y
   `respuesta_referencia` definitivos. El κ se calcula con
   `python scripts/compute_agreement.py`; las salidas son `agreement.json` y
   `disagreements.csv`.
3. **Completar candidatos** de general/relacional con búsqueda densa/híbrida,
   además de la léxica.
4. **Repetir la recuperación** con los qrels anotados (sin `--use-candidates`).
5. **Generación y juez** sobre las respuestas guardadas.
6. **Congelar** hashes, commit/tag e imagen; no tocar B después.
7. **Medir** V-R, V-G, V-F y V-P sobre B y calcular IC 95 %.

## 9. Reproducción

```powershell
# 1. Muestreo de B
python scripts/sample_acceptance.py

# 2. Indexación (desde la raíz, con el venv)
$env:PYTHONPATH="backend"
$env:QDRANT_COLLECTION="cvlac_acceptance"
$env:CVLAC_METADATA_CSV="data/eval/acceptance/acceptance_all_metadata.csv"
$env:EVIDENCE_INDEX_PATH="data/processed/evidence_cvlac_acceptance.sqlite"
python scripts/index.py data/eval/acceptance/acceptance_all.csv `
  --checkpoint data/processed/cvlac_acceptance.checkpoint.json --restart
python scripts/build_evidence_index.py --collection cvlac_acceptance --rebuild

# 3. Casos v1 congelados y paquete ciego de A2
python scripts/build_acceptance_cases.py
python scripts/prepare_a2_package.py

# 4. Diagnóstico de recuperación (candidatos, no qrels)
$env:PYTHONPATH="backend"
python scripts/evaluate_acceptance.py `
  --cases data/eval/cases_acceptance.v1.jsonl `
  --collection cvlac_acceptance `
  --metadata data/eval/acceptance/acceptance_all_metadata.csv `
  --use-candidates
```

**Fin del informe.**
