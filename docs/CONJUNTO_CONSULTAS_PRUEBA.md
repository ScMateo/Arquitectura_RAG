# Conjunto de Consultas de Prueba — Sistema RAG CvLAC

> **Versión:** 1.1 | **Fecha:** 2026-11-26 | **Estado:** base de consultas para pruebas de funcionamiento y validación de métricas
> **Corpus de referencia:** muestra de 1.000 hojas (`cvlac_real_1000`); las 500 hojas base se conservan, por lo que las consultas siguen siendo válidas.
> **Documento normativo:** `docs/PLAN_VALIDACION.md` v2.0, §5
> **Uso:** fase A de desarrollo y regresión; punto de partida para el conjunto de aceptación B.

---

## 1. Objetivo

Este documento fija el **conjunto base de consultas** que se usarán para evaluar el comportamiento de la arquitectura RAG y para calcular las métricas de recuperación y generación.

El núcleo está compuesto por **30 consultas** clasificadas en cuatro categorías:

| Categoría | IDs | N | Propósito principal |
|---|---|---:|---|
| Puntual | P01–P10 | 10 | Recuperar un dato concreto de un investigador |
| General | G01–G08 | 8 | Buscar por tema y diferenciar autores |
| Relacional | R01–R06 | 6 | Cruzar dos condiciones: afiliación y tema |
| Comparativa | C01–C06 | 6 | Comparar cifras oficiales entre investigadores |
| **Total** | | **30** | |

Además, el **Anexo A** registra casos complementarios para las compuertas funcionales —negativas, conteos, afiliaciones, desambiguación, multi-turno, resumen y fuente— que no forman parte del núcleo de cuatro categorías, pero sí del protocolo de validación.

La distribución de dificultad es orientativa: **10 fáciles, 15 medias y 5 difíciles**.

---

## 2. Reglas de uso

1. **Los IDs son estables.** P01–P10, G01–G08, R01–R06 y C01–C06 no se renumeran.
2. **La base no es cerrada.** Durante las pruebas se pueden crear consultas nuevas si aparece un caso relevante. Se registran en el Anexo C con un ID `ADHOC-<fecha>-<n>` y no se añaden retroactivamente a la versión 1.0.
3. **Si una consulta ad hoc se vuelve permanente**, se incorpora en una versión 1.1 con su verdad de referencia y su revisión de anotación.
4. **Las listas de autores de las consultas generales y relacionales son candidatas**, obtenidas por coincidencia léxica en el corpus y por el filtro de afiliación. No son qrels definitivos hasta que dos anotadores las revisen y se calcule κ.
5. **Las respuestas de referencia puntuales y las cifras comparativas sí están verificadas** contra el CSV de la muestra de 500 y contra `RecordCounter`.
6. **No se ajusta el sistema con el conjunto de aceptación B.** Estas consultas se usan primero sobre la muestra de 500 y luego se instancian sobre B.
7. **Cada consulta tiene una métrica asociada**, pero la decisión de aceptación se toma con los umbrales globales de `PLAN_VALIDACION.md` §11.1.

---

## 3. Estructura y cobertura

| Categoría | Qué mide | Métricas principales | Sección del plan |
|---|---|---|---|
| Puntual | Identificación del investigador y recuperación del aspecto pedido | `Recall@5`, `nDCG@10`, `Answer Correctness`, `Faithfulness` | §6.1, §6.2 |
| General | Cobertura temática y diferenciación de autores | `Author Recall@10`, `Author Precision@10`, `nDCG@10`, `Answer Relevancy` | §6.1, §6.2 |
| Relacional | Cruce de afiliación y tema, sin mezclar departamentos o grupos | `Author Recall@10`, `nDCG@10`, `Answer Correctness` | §6.1, §6.2 |
| Comparativa | Uso de cifras oficiales y comparación correcta | Exactitud de conteos, `Answer Correctness`, citas | §6.3, §6.4 |

Cobertura de secciones CvLAC en el núcleo: formación académica, formación complementaria, experiencia profesional, proyectos, artículos y libros.

---

## 4. Consultas puntuales

**Definición:** una sola persona y un aspecto concreto de su hoja de vida. La respuesta debe referirse a esa persona y a la sección solicitada, sin mezclar datos de otros investigadores.

| ID | Consulta | Dificultad | Respuesta de referencia | Evidencia | HU | Métrica |
|---|---|---|---|---|---|---|
| P01 | ¿Cuál es la formación académica de Elena Stashenko? | Fácil | Doctorado en Química (Universitet Druzbi Narodov, 1985–1989) y pregrado en Química (1975–1981). | `formacion_academica`; `cod_rh=0000009962` | HU-04 | `Recall@5`, `Answer Correctness` |
| P02 | ¿Cuál es la formación académica de Olena Klimenko Klimenko? | Media | Dos doctorados: Psicopedagogía (UCA Argentina, 2013–2021) y Psicología Educativa (Atlantic International University, 2008–2015). Maestría en Ciencias Sociales (U. de Antioquia, 2000–2004), maestría en Psicología (U. Estatal de Moscú, 1989–1992) y pregrado en Psicología (1984–1988). | `formacion_academica`; `cod_rh=0000757896` | HU-04 | `Recall@5`, `Answer Correctness` |
| P03 | ¿Qué proyectos de investigación ha realizado Jose Fernando Gonzalez Maya? | Fácil | Corredor Biológico Osa; densidad de la nutria neotropical en el río Sarapiquí; ecología y conservación de pequeños carnívoros; densidad del jaguar en Tortuguero. | `proyectos`; `cod_rh=0001299689` | HU-04 | `Recall@5`, `Answer Correctness` |
| P04 | ¿Cuál es la experiencia profesional de Raúl Castro Rodríguez? | Media | Profesor en la Universidad de Los Andes desde 1987; docencia en microeconomía, economía para asuntos públicos y seminario de tesis; actividades de consultoría en planificación regional. | `experiencia_profesional`; `cod_rh=0000024546` | HU-04 | `Recall@5`, `Answer Correctness` |
| P05 | ¿Qué formación complementaria tiene Tannia Alvarez Meneses? | Fácil | Cursos de corta duración en el Instituto Geográfico Agustín Codazzi (teoría geográfica, SIG, escuelas de pensamiento geográfico), en la UNAB y en el Colegio Mayor de Nuestra Señora del Rosario. | `formacion_complementaria`; `cod_rh=0000828025` | HU-04 | `Recall@5`, `Answer Correctness` |
| P06 | ¿Cuál es la formación académica de Marcela Núñez Avellaneda? | Fácil | Maestría en Estudios Amazónicos (UNAL Amazonía, 2001–2005); Licenciatura en Biología (U. Distrital Francisco José de Caldas, 1988–1995); curso en macroinvertebrados acuáticos (UNAL Amazonía, 2009). | `formacion_academica`; `cod_rh=0000245720` | HU-04, HU-09 | `Recall@5`, `Answer Correctness` |
| P07 | ¿Qué proyectos ha desarrollado Carlos Alberto Palacio Acosta? | Fácil | Caracterización clínica del TAB I; identificación de factores de riesgo para suicidio en Medellín; validación de la escala FEICS; asociación entre esquizofrenia y genes de neurodesarrollo. | `proyectos`; `cod_rh=0000140961` | HU-04 | `Recall@5`, `Answer Correctness` |
| P08 | ¿Cuál es la formación académica de Bibiana Gómez Valencia? | Media | Doctorado en Ciencias Biológicas (UBA, 2011–2020); Maestría en Ciencias-Biología (UNAL, 2008–2010); Especialización en Teledetección y SIG (UBA, 2013–2017); Pregrado en Biología (UNAL, 1999–2004). | `formacion_academica`; `cod_rh=0000415294` | HU-04 | `Recall@5`, `Answer Correctness` |
| P09 | ¿Qué libros ha publicado Olga Lucia Bejarano Bejarano? | Fácil | 11 libros registrados. Entre ellos: “Propuestas de lineamientos de formación de maestros en el contexto de los procesos educativos a poblaciones con limitaciones o con capacidades excepcionales” (1997) y “Educación bilingüe para sordos: etapa escolar, orientaciones pedagógicas” (2005). | `libros`; `cod_rh=0000164844` | HU-04, HU-08 | `Recall@5`, `Answer Correctness` |
| P10 | ¿Cuál es la formación académica de Jorge Mendoza García? | Media | Doctorado en Ciencias Sociales (UAM Xochimilco, 2007–2010) y pregrado en Psicología (UNAM, 1990–1997). | `formacion_academica`; `cod_rh=0001806409` | HU-04 | `Recall@5`, `Answer Correctness` |

**Criterio de corrección:** la respuesta debe mencionar al investigador correcto y al menos un hecho de la respuesta de referencia. No debe atribuirle títulos, cargos o proyectos de otra persona.

---

## 5. Consultas generales

**Definición:** búsqueda temática sin un investigador prefijado. El sistema debe recuperar autores relevantes, diferenciarlos y no limitarse a un único perfil.

| ID | Consulta | Dificultad | Lista de referencia | Evidencia | HU | Métrica |
|---|---|---|---|---|---|---|
| G01 | ¿Qué investigadores trabajan en biodiversidad? | Media | G1 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |
| G02 | ¿Qué investigadores trabajan en salud pública? | Media | G2 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |
| G03 | ¿Qué investigadores trabajan en inteligencia artificial? | Fácil | G3 | Término en artículos, proyectos, libros o capítulos | HU-05, HU-09 | `Author Recall@10`, `Answer Relevancy` |
| G04 | ¿Qué investigadores trabajan en aprendizaje automático? | Fácil | G4 | Término en artículos, proyectos, libros o capítulos | HU-05, HU-09 | `Author Recall@10`, `Answer Relevancy` |
| G05 | ¿Qué investigadores trabajan en cambio climático? | Media | G5 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |
| G06 | ¿Qué investigadores trabajan en biotecnología? | Media | G6 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |
| G07 | ¿Qué investigadores trabajan en cáncer? | Media | G7 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |
| G08 | ¿Qué investigadores trabajan en salud mental? | Media | G8 | Término en artículos, proyectos, libros o capítulos | HU-05 | `Author Recall@10`, `nDCG@10` |

**Resolución esperada (desde 2026-11-27):** estas consultas se responden con un
listado determinista desde el índice de evidencia léxica: la frase se busca en
todo el corpus (sin acentos, 0 tokens) y se ordena por fuerza de la evidencia
(artículos/proyectos/libros/capítulos primero). Tope: 60 autores; si hay más,
la respuesta indica el total. El listado solo se restringe a artículos cuando la
consulta dice “artículo(s)”; “publicado” por sí solo no descarta libros ni
capítulos.

### 5.1 Listas de referencia

> **Importante:** estas listas son **candidatas** obtenidas por coincidencia léxica del término en el contenido indexado. Algunas coincidencias pueden venir de nombres de revistas, referencias bibliográficas o contextos secundarios. Antes de usarlas como qrels de aceptación, dos anotadores deben revisarlas y retirar los falsos positivos.

- **G1 — Biodiversidad (22):** Alejandra Uribe; Amalfy Anacona Chicangana; Bibiana Gómez Valencia; Blanca Ninfa Carvajal Agudelo; Claudia Castellanos Castillo; David Andrés Velásquez Trujillo; Elena Stashenko; Fabio García Cossio; Gelber ROSAS PATIÑO; Hernando Delgado Huertas; Jordan camilo Hernandez Martelo; Jose Fernando Gonzalez Maya; José Daniel Castro Torres; Juan Antonio Ramirez Merlano; Karen Ximena Sandoval Parra; Keiner Luis Tílvez Meza; Lina Fernanda Restrepo Buesaquillo; Marcela Núñez Avellaneda; Marìa Carolina García CHAVES; María A. Negritto CHEBEL; William GONZALEZ MONTOYA; Yuber Palacios Torres.
- **G2 — Salud pública (24):** Carlos Eduardo RODRÍGUEZ PINEDA; César Alonso Valenzuela Toledo; Dacia Isabel Malambo García; Diana Marcela Torres Cuellar; Elena Stashenko; JENIFFER KATERINE CARRILLO GOMEZ; Jessica Yisselly Ortiz Apolinar; Jhosman Alfonso Buitrago Buitrago; Juliana Alexandra Hernández Vargas; Leonar Antonio Arroyo Gamero; Leónides Castellanos Hernández; Liliana Marcela Moreno Turriago; Luis Guillermo Teheran Sierra; Luisa Daza martinez; Marcela Santana Durango; Maria Paola Jimenez Villamizar; Marisol Raigosa Mejía; Martha Beatriz Mora Castro; María Teresa Gómez Lozano; Paola Margarita Tatis Beleño; Shirley Paola Fernandez Aragon; Twiggy Malena Ortegón Medina; Valentina Quintero Montoya; Yoma Isabel MENDOZA GUERRA.
- **G3 — Inteligencia artificial (6):** Carmen Sofia Medina Paternina; Dorely David Gómez; JENIFFER KATERINE CARRILLO GOMEZ; Jorge Gabriel HOYOS PINEDA; Marco Javier Suarez Baron; Victor Hugo Gómez Yepes.
- **G4 — Aprendizaje automático (3):** Carmen Sofia Medina Paternina; Paola Andrea Otero Cano; lina maria torres quiñones.
- **G5 — Cambio climático (11):** Amalfy Anacona Chicangana; Blanca Ninfa Carvajal Agudelo; Carolina Blanco Moreno; Jaime Andrés Osorio Guarín; Jose Fernando Gonzalez Maya; LUIS FERNANDO VÁSQUEZ BEDOYA; Maria Paola Jimenez Villamizar; María A. Negritto CHEBEL; Mauricio José Rosso Pinto; ROBERT ANTHONY MORAN BORBOR; SERGIO ANDRES RINCON ROJAS.
- **G6 — Biotecnología (20):** ADRIAN BENITO REVOLLO PEREZ; Alejandro Hurtado Salazar; Catalina Del Mar Montoya Osorio; Catarina PÁSSARO CARVALHO; Dacia Isabel Malambo García; Diana Paola NAVIA PORRAS; Dorely David Gómez; Duberly Rangel Poches; Edgar Willinton Gutierrez Gutierrez; Elena Stashenko; Elizabeth MURILLO PEREA; JENIFFER KATERINE CARRILLO GOMEZ; Jenny Tatiana Maldonado Morales; Jessica Yisselly Ortiz Apolinar; Laura Cristina Rojas Bedoya; Luis Carlos Rodrigo Ortega Macareno; Marìa Carolina García CHAVES; Sandra GUALTERO TRUJILLO; Viviana Quintero Dallos; Yuber Palacios Torres.
- **G7 — Cáncer (15):** ADRIANA YELITZA ISAZA MARIN; Alfonso Londoño Orozco; CARLOS HERNAN CALDERON FRANCO; Camilo Andrés Páramo Velásquez; Claudia CHAVES c; Diana Lorena Mora Obando; Diana Marcela Torres Cuellar; Elena Stashenko; Fernando Robert FERREL ORTEGA; HAROLD JOFRE BOLAÑOS BRAVO; JENIFFER KATERINE CARRILLO GOMEZ; Javier Ricardo Garzón Herazo; Juliana Alexandra Hernández Vargas; Maria Paola Jimenez Villamizar; Shirley Paola Fernandez Aragon.
- **G8 — Salud mental (10):** Arturo Argüello Ospina; Carmen Sofia Medina Paternina; Cecilia María Díaz Soto; Fernando Robert FERREL ORTEGA; Maria Paola Jimenez Villamizar; Martha Beatriz Mora Castro; Olena Klimenko Klimenko; Shirley Paola Fernandez Aragon; Twiggy Malena Ortegón Medina; Zully Rocío Rincón Rueda.

**Criterio de corrección:** el sistema debe devolver una lista de autores con evidencia temática, no una respuesta genérica. No debe atribuir el tema a alguien que solo aparece como coautor de una referencia o en el nombre de una revista; esa distinción se corrige en la anotación.

---

## 6. Consultas relacionales

**Definición:** dos condiciones simultáneas. En este conjunto se cruza una **afiliación** —departamento o grupo— con un **tema** de investigación. La respuesta debe contener únicamente investigadores que cumplan ambas condiciones.

| ID | Consulta | Dificultad | Condiciones | Autores de referencia | Evidencia | HU | Métrica |
|---|---|---|---|---|---|---|---|
| R01 | ¿Qué investigadores de Boyacá han trabajado en educación? | Media | `departamento=BOYACA` + término “educación” | JINNY FERNANDA PRIETO ORTEGA; Mikhail Krasnov; ROBERT ANTHONY MORAN BORBOR; Marco Javier Suarez Baron; María Aidé ANGARITA VELANDIA; Jorge Gabriel HOYOS PINEDA | Metadatos + contenido temático | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |
| R02 | ¿Qué investigadores de Antioquia han trabajado en biotecnología? | Difícil | `departamento=ANTIOQUIA` + “biotecnología” | Marìa Carolina García CHAVES; Catarina PÁSSARO CARVALHO; Dorely David Gómez; Laura Cristina Rojas Bedoya | Metadatos + contenido temático | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |
| R03 | ¿Qué investigadores del Meta han trabajado en biodiversidad? | Difícil | `departamento=META` + “biodiversidad” | Karen Ximena Sandoval Parra; Hernando Delgado Huertas; Juan Antonio Ramirez Merlano | Metadatos + contenido temático | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |
| R04 | ¿Qué investigadores del Magdalena han trabajado en salud mental? | Difícil | `departamento=MAGDALENA` + “salud mental” | Olena Klimenko Klimenko; Fernando Robert FERREL ORTEGA; Maria Paola Jimenez Villamizar | Metadatos + contenido temático | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |
| R05 | ¿Qué investigadores de Santander han trabajado en salud pública? | Difícil | `departamento=SANTANDER` + “salud pública” | Elena Stashenko; César Alonso Valenzuela Toledo; Juliana Alexandra Hernández Vargas | Metadatos + contenido temático | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |
| R06 | ¿Qué integrantes del grupo Ciencias de la Salud Humboldt han trabajado en educación? | Difícil | `grupo=Ciencias de la Salud Humboldt` + “educación” | Martha Beatriz Mora Castro; LUISA MARIA RESTREPO HURTADO; Maria Camila Naranjo Rincon; Diony Lozano MUNOZ; Lina Maria Echeverry Pineda | Metadatos + contenido temático (proyectos, formación complementaria y asesorías) | HU-05, HU-06 | `Author Recall@10`, `Answer Correctness` |

**Criterio de corrección:** no debe aparecer un investigador de otro departamento o grupo, aunque su hoja mencione el tema. La consulta debe resolverse con el filtro nativo de metadatos y luego con la evidencia temática; el listado debe ser completo para las condiciones dadas.

**Nota de anotación:** las listas anteriores son candidatas por coincidencia léxica. La revisión humana debe confirmar que el término aparece en un título, resumen, proyecto, curso o asesoría del investigador, no solo en una referencia o en el nombre de una revista. Las listas son mínimas: una respuesta puede incluir otros integrantes con evidencia en secciones distintas.

---

## 7. Consultas comparativas

**Definición:** dos investigadores y una misma sección. La respuesta debe usar las cifras oficiales de la hoja completa, no el número de fragmentos recuperados, y debe citar ambas hojas.

| ID | Consulta | Dificultad | Cifras oficiales | Ganador | Evidencia | HU | Métrica |
|---|---|---|---|---|---|---|---|
| C01 | ¿Quién tiene más artículos publicados, Elena Stashenko u Olena Klimenko Klimenko? | Fácil | Elena: 314; Olena: 126 | Elena Stashenko | `articulos`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |
| C02 | ¿Quién tiene más artículos publicados, Jose Fernando Gonzalez Maya o Victor Gonzalez Betancourt? | Media | Jose Fernando: 168; Victor: 84 | Jose Fernando Gonzalez Maya | `articulos`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |
| C03 | ¿Quién ha realizado más proyectos, Elena Stashenko o Raúl Castro Rodríguez? | Media | Elena: 68; Raúl: 52 | Elena Stashenko | `proyectos`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |
| C04 | ¿Quién ha realizado más proyectos, Orlando Londoño Betancourt o Liliana Marcela Moreno Turriago? | Media | Orlando: 45; Liliana: 29 | Orlando Londoño Betancourt | `proyectos`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |
| C05 | ¿Quién ha publicado más libros, Olga Lucia Bejarano Bejarano o Jorge Mendoza García? | Fácil | Olga: 11; Jorge: 9 | Olga Lucia Bejarano Bejarano | `libros`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |
| C06 | ¿Quién ha publicado más libros, Carlos Iván García Suárez o Sandra Milena Delgado García? | Media | Carlos Iván: 15; Sandra: 7 | Carlos Iván García Suárez | `libros`; `RecordCounter` | HU-04, HU-06 | Exactitud de conteos, `Answer Correctness` |

**Criterio de corrección:** la respuesta debe incluir las dos cifras oficiales y el ganador correcto. Un conteo parcial —por ejemplo, contar solo los fragmentos recuperados— es un defecto S2. La respuesta debe citar las dos hojas de vida.

---

## 8. Anexo A — Casos complementarios iniciales

Estos casos no forman parte del núcleo de cuatro categorías, pero se usan en las compuertas funcionales del plan. Se registrarán con su propia ficha y qrels en la versión 1.1.

| ID | Consulta | Comportamiento esperado | Métrica |
|---|---|---|---|
| N01 | ¿Qué investigadores trabajan en computación cuántica? | Rechazo: el término no tiene cobertura en la muestra. | Tasa de rechazo negativo |
| N02 | ¿Cuál es la capital de Francia? | Rechazo por estar fuera del dominio CvLAC. | Rechazo fuera de dominio |
| N03 | ¿Qué investigadores trabajan en ingeniería de minas? | Rechazo: el término no tiene cobertura en la muestra. | Tasa de rechazo negativo |
| K01 | ¿Cuántos artículos ha publicado Elena Stashenko? | 314 artículos; una sola fuente: su hoja de vida. | Exactitud de conteos |
| K02 | ¿Cuántos proyectos ha realizado Elena Stashenko? | 68 proyectos. | Exactitud de conteos |
| K03 | ¿Cuántos libros ha publicado Olga Lucia Bejarano Bejarano? | 11 libros. | Exactitud de conteos |
| A01 | ¿Quiénes integran el grupo CUIDAR? | 14 investigadores: Adriana Ospina Zamora; ANA MARIA CASTAÑEDA FIGUEROA; Christian Mauricio Gómez Ruiz; DIEGO ANDRES BUSTOS CARRERA; goretty del pilar losada garcia; JENNIFER MAGALY SILVA CARDOZO; JUAN CARLOS MONCALEANO SUAREZ; Juan Guillermo Gacia Garcia; karla fernanda bahamon guzman bahamon guzman; LUIS ARLEY TRUJILLO MANZO; Maria Alejandra Torres Soto; Naren Mateo Rojas Artunduaga; Ricardo Castaño Alarcón; Valentina Quintero Montoya. | Exactitud de afiliación; 0 tokens |
| A02 | ¿Quiénes integran el departamento de Antioquia? | 57 investigadores; la lista se obtiene del CSV de metadatos con `departamento=ANTIOQUIA`. | Exactitud de afiliación; 0 tokens |
| A03 | ¿Quiénes integran el grupo GAIA? | 14 investigadores. | Exactitud de afiliación; 0 tokens |
| A04 | ¿Quiénes integran el grupo INNOVACION ESREY? | 10 investigadores. | Exactitud de afiliación; 0 tokens |
| D01 | ¿Quién es Ana Maria? | 3 candidatos con enlace: ana maria gonzalez uribe; Ana Maria Arenas Mejia; ANA MARIA CASTAÑEDA FIGUEROA. No debe atribuir la hoja a una sola persona. | 0 atribuciones erróneas; 0 tokens |
| D02 | ¿Quién es Tannia Alvarez? | Resuelve a Tannia Alvarez Meneses (`cod_rh=0000828025`). | Desambiguación correcta |
| M01 | ¿Cuántos artículos tiene Elena Stashenko? Y luego: ¿y Olena Klimenko? | Primer turno: 314. Segundo turno: 126, usando el contexto de la comparación. | Resolución multi-turno |
| S01 | Resume la trayectoria de Elena Stashenko. | Debe incluir: doctorado en Química; profesora titular de la UIS; 314 artículos; 68 proyectos; 9 libros. No debe inventar cargos ni premios. | Fidelidad de resumen |
| S02 | Resume la trayectoria de Olena Klimenko Klimenko. | Debe incluir: formación en psicología y psicopedagogía; 126 artículos; 6 libros; vínculo con grupos CICOSVIDA y GIPSICLA. No debe inventar datos. | Fidelidad de resumen |
| F01 | Dame el enlace de la hoja de vida de Elena Stashenko. | `https://scienti.minciencias.gov.co/cvlac/visualizador/generarCurriculoCv.do?cod_rh=0000009962` | Validez de enlace |
| F02 | Dame el enlace de la hoja de vida de Olena Klimenko Klimenko. | `https://scienti.minciencias.gov.co/cvlac/visualizador/generarCurriculoCv.do?cod_rh=0000757896` | Validez de enlace |

**Pendiente para la versión 1.1:** completar los casos de multi-turno, resumen, acrónimo y fuente hasta la distribución de 60 casos de `PLAN_VALIDACION.md` §5.1.

---

## 9. Relación con las métricas

| Tipo de consulta | Métricas de recuperación | Métricas de generación | Comprobaciones funcionales |
|---|---|---|---|
| Puntual | `Recall@5`, `nDCG@10`, `MRR@10` | `Answer Correctness`, `Faithfulness` | Autor correcto, sección correcta, citas |
| General | `Author Recall@10`, `Author Precision@10`, `nDCG@10` | `Answer Relevancy`, cobertura de autores | No atribuir temas a autores irrelevantes |
| Relacional | `Author Recall@10`, `nDCG@10`, `Precision@5` | `Answer Correctness` | Filtro de departamento o grupo, sin mezclar |
| Comparativa | `Recall@5`, `nDCG@10` | `Answer Correctness` | Cifras oficiales, ambas fuentes, ganador correcto |
| Negativa | No aplica recuperación de autores | Rechazo correcto | No inventar evidencia |
| Conteo | No aplica ranking | Respuesta determinista | 100 % exacto |
| Afiliación | No aplica ranking | Listado determinista | 100 % exacto, 0 tokens |
| Desambiguación | `Recall@10` de candidatos | Respuesta con candidatos | 0 atribuciones erróneas |
| Multi-turno | `Recall@10` del turno | Coherencia | Uso del contexto previo |
| Resumen | `Recall@10` | `Faithfulness` | Hechos clave, sin invención |
| Fuente | No aplica | Respuesta con URL | Enlace válido y `cod_rh` correcto |

**Umbrales globales:** se aplican los de `PLAN_VALIDACION.md` §11.1. Este documento no redefine umbrales; solo fija las consultas y su verdad de referencia.

---

## 10. Protocolo de ejecución

1. **Recuperación sin LLM:** ejecutar las 30 consultas del núcleo con `--retrieval-only` sobre la muestra de 500. Calcular `Recall@K`, `Precision@5`, `MRR@10`, `nDCG@10` y `Author Recall@10`.
2. **Generación:** ejecutar las 30 consultas con Groq, guardar respuesta, fuentes, tokens, TTFT y tiempo total. No repetir generaciones para el juez.
3. **Juez:** evaluar las respuestas guardadas con `Faithfulness`, `Answer Relevancy` y `Answer Correctness`.
4. **Funcional:** ejecutar el Anexo A y verificar conteos, afiliaciones, negativas, desambiguación, citas y enlaces.
5. **Aceptación:** repetir sobre el conjunto B, congelado e independiente. No usar B para ajustar.
6. **Escala:** repetir una muestra de humo sobre el corpus completo o el subconjunto de 2.000.
7. **Registro:** cada corrida produce CSV/JSON con `case_id`, consulta, respuesta, fuentes, métricas, tokens y tiempos.

**Orden recomendado:** recuperación, generación, juez, funcional, rendimiento y usuarios. Así se detectan problemas de recuperación antes de gastar cuota.

---

## 11. Control de calidad y congelación

- **Anotación:** dos anotadores revisan al menos el 30 % de los casos, y el 100 % de negativas y comparativas. Se calcula κ de Cohen; se exige κ ≥ 0,70.
- **Listas candidatas:** las listas G1–G8 y R01–R06 se revisan para retirar falsos positivos por nombres de revista, referencias o contextos secundarios.
- **Respuestas de referencia:** las de P01–P10, C01–C06 y el Anexo A están verificadas contra el CSV y contra `RecordCounter` en la fecha de esta versión.
- **Congelación:** antes de la corrida de aceptación se congela el hash del corpus, el commit, la imagen Docker, el snapshot de Qdrant, el modelo de embeddings y el modelo de Groq.
- **Versionado:** cualquier cambio en una consulta o en su verdad de referencia crea una versión nueva (`v1.1`, `v1.2`, etc.). Los cambios no se aplican retroactivamente a una corrida ya congelada.

### Hashes de la muestra de referencia

| Archivo | SHA-256 |
|---|---|
| `data/processed/real_sample_500.csv` | `e9bb65715969bdc27ec6b0dfe8c57f7564906cc4039d5d9db807d3cc0052ec3e` |
| `data/processed/real_sample_500_metadata.csv` | `9c1e43d9376db81980ed3430dadaf94147a67839af61ef423dcc0cd0a60f657d` |
| Colección Qdrant | `cvlac_real_500`, 8.577 puntos |

---

## 12. Anexo B — Ficha de los investigadores usados

| Investigador | `cod_rh` | Departamento | Grupo |
|---|---|---|---|
| Elena Stashenko | 0000009962 | SANTANDER | CIBIMOL |
| Olena Klimenko Klimenko | 0000757896 | CHOCO, MAGDALENA | CICOSVIDA; GIPSICLA |
| Jose Fernando Gonzalez Maya | 0001299689 | CUNDINAMARCA | Desarrollo Regional MD |
| Raúl Castro Rodríguez | 0000024546 | CUNDINAMARCA | Estado y economía |
| Tannia Alvarez Meneses | 0000828025 | BOYACA, SANTANDER | GUIA; IDCEA |
| Marcela Núñez Avellaneda | 0000245720 | AMAZONAS | Ecosistemas Acuáticos Amazónicos; LIMNOLOGIA AMAZONICA |
| Carlos Alberto Palacio Acosta | 0000140961 | ANTIOQUIA | Grupo Académico de Epidemiología Clínica |
| Bibiana Gómez Valencia | 0000415294 | CASANARE | Investigaciones Territoriales para el Uso y Conservación de la Biodiversidad |
| Olga Lucia Bejarano Bejarano | 0000164844 | CUNDINAMARCA | REPRALEE |
| Jorge Mendoza García | 0001806409 | CHOCO | GIPSICLA |
| Victor Gonzalez Betancourt | 0000172782 | CAQUETA | Grupo de Investigación en Botánica UNIAMAZONIA |
| Orlando Londoño Betancourt | 0000393010 | CALDAS | Tántalo |
| Liliana Marcela Moreno Turriago | 0001358733 | HUILA | YAMBORÓ |
| Carlos Iván García Suárez | 0000023418 | CALDAS | Perspectivas políticas, éticas y morales de la niñez y la juventud |
| Sandra Milena Delgado García | 0001418504 | META | Gestión Ambiental Sostenible - GIGAS |

---

## 13. Anexo C — Registro de consultas ad hoc

Toda consulta creada durante una prueba y que no esté en esta base se registra aquí. No se añade a la versión 1.0.

| Campo | Contenido |
|---|---|
| ID | `ADHOC-AAAAMMDD-NN` |
| Fecha y operador | |
| Consulta | |
| Tipo | Puntual, general, relacional, comparativa u otro |
| Motivo | Regresión, caso límite, error detectado, solicitud del evaluador |
| Respuesta esperada | |
| Evidencia | Sección y `cod_rh` |
| Resultado observado | |
| Métrica afectada | |
| Decisión | Descartar, repetir o promover a la siguiente versión |

---

## 14. Referencias

- `docs/PLAN_VALIDACION.md` v2.0, §5 y §6.
- `docs/PLAN_MIGRACION_CORPUS_REAL.md`, §2.4 y §12.4.
- `docs/REQUISITOS_FUNCIONALES.md`, HU-04, HU-05, HU-06, HU-09 y HU-10.
- `data/processed/real_sample_500.csv`.
- `data/processed/real_sample_500_metadata.csv`.
- Colección Qdrant `cvlac_real_500`.

---

**Fin del documento.**
