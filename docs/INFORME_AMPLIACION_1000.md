# Informe de Ampliación a 1.000 Registros — 2026-11-26

> **Objetivo:** ampliar la muestra de 500 a 1.000 hojas conservando la base validada.
> **Colección:** `cvlac_real_1000` (16.700 puntos).
> **Estado:** muestra generada, indexada y stack Docker apuntando a 1.000.
> **Actualizaci?n (2026-11-27):** las brechas de cobertura de esta muestra y
> los umbrales alcanzados se documentan en `docs/INFORME_AJUSTES_2026-11-27.md`.

> **Base de 500:** se conserva exactamente; las consultas ya validadas siguen siendo válidas.

---

## 1. Composición de la muestra

| Propiedad | Valor |
|---|---|
| Investigadores | 1.000 |
| `cod_rh` únicos | 1.000 |
| Base conservada | 500 |
| Nuevos | 500 |
| Filas de metadatos | 1.055 |
| Departamentos | 26 |
| Grupos de investigación | 315 |
| Multi-afiliación | 49 |
| Perfiles pobres (≤ 3 campos de contenido) | 369 (36,9 %) |
| Homónimos operativos | 0 en esta muestra |
| Caracteres de contenido | ≈ 19,1 M |
| Media / mediana por hoja | 19.121 / 6.447 caracteres |
| Mínimo / máximo | 119 / 799.621 caracteres |

Verificación de integridad:

- Las 500 filas originales son idénticas en `real_sample_1000.csv`.
- Los 500 nuevos son disjuntos de la base.
- La unión de base y nuevos es exactamente la muestra de 1.000.

Archivos:

- `data/processed/real_sample_1000.csv`
- `data/processed/real_sample_1000_metadata.csv`
- `data/processed/real_sample_1000_new.csv` (solo los nuevos, para indexación incremental)

---

## 2. Indexación

| Propiedad | Valor |
|---|---|
| Fragmentos base copiados | 8.577 |
| Fragmentos nuevos indexados | 8.123 |
| Total en `cvlac_real_1000` | **16.700** |
| Tiempo de los 500 nuevos | ≈ 2 h 14 min (8.041 s) |
| Velocidad observada | ≈ 1 fragmento/s |
| Consistencia | 16.700 = 8.577 base + 8.123 nuevos |
| Checkpoint | `data/processed/cvlac_real_1000_new.checkpoint.json` |

La base no se volvió a embeber: se copiaron sus vectores y payloads desde
`cvlac_real_500` con `scripts/copy_collection.py`. Solo se embebieron las 500
hojas nuevas con `scripts/extend_sample.py` + `scripts/index.py`.

El primer intento de indexación se detuvo al alcanzar el límite de 2 horas del
proceso, en la fila 326. Se reanudó desde el checkpoint y terminó sin pérdida de
puntos.

---

## 3. Stack Docker

`.env` quedó así:

```dotenv
QDRANT_COLLECTION=cvlac_real_1000
CVLAC_METADATA_CSV=data/processed/real_sample_1000_metadata.csv
VITE_CORPUS_LABEL=Muestra CvLAC · 1000 investigadores
```

Verificado:

- Qdrant, backend y frontend `healthy`.
- `/health` responde `{"status":"ok"}`.
- El frontend sirve la etiqueta “1000 investigadores”.
- Qdrant reporta 16.700 puntos.

---

## 4. Pruebas funcionales sobre 1.000

| Caso | Resultado | Tokens |
|---|---|---|
| Artículos de Elena Stashenko | **314** | 0 |
| Libros de Olga Bejarano | **11** | 0 |
| Grupo CUIDAR | **14 integrantes** | 0 |
| Departamento de Antioquia | **57 integrantes** | 0 |
| Grupo GAIA | **14 integrantes** | 0 |
| Grupo INNOVACION ESREY | **10 integrantes** | 0 |
| R06 grupo Humboldt + educación | **5 integrantes con evidencia** | 0 |
| G02 salud pública | lista determinista con 60 autores máximo | 0 |

Los conteos de afiliación cambiaron porque la muestra creció: Antioquia pasó de
28 a 57, CUIDAR de 8 a 14 y GAIA de 7 a 14. No es una regresión; es el efecto de
agregar 500 hojas nuevas al mismo corpus.

---

## 5. Cobertura de consultas generales y relacionales

Sobre las listas candidatas de la base de 500:

| Consulta | Cobertura | Estado |
|---|---:|---|
| G01 Biodiversidad | 17/22 (0,773) | Ligeramente bajo 0,80 |
| G02 Salud pública | 15/24 (0,625) | Bajo 0,80 |
| G03 Inteligencia artificial | 6/6 (1,000) | Cumple |
| G04 Aprendizaje automático | 3/3 (1,000) | Cumple |
| G05 Cambio climático | 11/11 (1,000) | Cumple |
| G06 Biotecnología | 16/20 (0,800) | Cumple en el límite |
| G07 Cáncer | 15/15 (1,000) | Cumple |
| G08 Salud mental | 9/10 (0,900) | Cumple |
| R01–R06 | 100 % de la lista mínima | Cumple |

**Interpretación:** al pasar a 1.000 aparecen más autores relevantes y la lista
de 60 se llena con investigadores nuevos. La cobertura contra la lista de 500
baja porque esa lista ya no es exhaustiva, no porque el sistema haya perdido
autores. Para una conclusión formal hay que anotar qrels sobre 1.000.

---

## 6. Rendimiento y tokens

Las consultas deterministas siguen en **0 tokens**:

- Conteos: 0,03–0,26 s.
- Comparaciones: 0,02–0,08 s.
- Afiliaciones: 0,02–0,04 s.
- Enlaces: 0,01–0,04 s.
- Relacionales: 0,1–1,3 s.
- Generales: 0,3–0,6 s.

La latencia de las consultas con generación depende de Groq y de la cuota. No se
volvió a ejecutar la batería completa de puntuales/resúmenes porque la cuota
gratuita ya se había agotado en la corrida anterior.

---

## 7. Verificación técnica

- `ruff`: correcto.
- `mypy`: correcto en 75 archivos de `backend/app`.
- `pytest`: suite completa en verde.
- Frontend: `lint`, `build` y 99 pruebas en verde.
- Docker: 3 servicios `healthy`; etiqueta de 1.000 verificada.

---

## 8. Pendientes

1. Anotar qrels sobre la muestra de 1.000 para medir cobertura real; las listas
   actuales son candidatas de la base de 500.
2. Revisar G02: con más autores relevantes, el top 60 puede dejar fuera nombres
   de la lista antigua. Definir si la respuesta debe ser top-N o exhaustiva.
3. Revalidar listados de libros y resúmenes cuando la cuota de Groq esté disponible.
4. Ejecutar el conjunto de aceptación B, usuarios y escala.

**Fin del informe.**
