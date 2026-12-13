"""Constants centralizadas (S: evita números mágicos).

Referencia REGLAS_PROYECTO.md §6.2 y HU-07-4.
"""

# HU-07 Criterio 4: historial mínimo de 5 interacciones; se adopta 10 por margen.
MAX_HISTORY = 10

# Respuesta canónica cuando no hay contexto que responder (cortocircuito sin LLM).
INSUFFICIENT_ANSWER = "No hay información suficiente en las hojas de vida para responder."

# Palabras funcionales (stopwords) descartadas al extraer términos de contenido
# de una consulta, para el re-ranking por cobertura temática (sin LLM).
QUERY_STOPWORDS = frozenset({
    "que", "quien", "quienes", "cual", "cuales", "como", "cuando", "donde",
    "hay", "existe", "existen", "trabajan", "trabaja", "tienen", "tiene",
    "experiencia", "investigadores", "investigador", "algun", "alguna",
    "algunos", "algunas", "ningun", "ninguna", "ademas", "tambien", "sobre",
    "entre", "para", "con", "del", "los", "las", "una", "unos", "unas",
})

# Límite máximo de tamaño de una unidad lógica (fallback de segmentación).
CHUNK_SIZE = 1500

# Límites de recuperación/listados. Se ajustan por configuración, no por
# investigador, para que sigan funcionando al crecer el corpus.
GENERAL_RETRIEVAL_LIMIT = 500
AFFILIATION_THEME_MAX_MEMBERS = 100
MAX_THEME_LISTED = 60
MAX_AFFILIATION_THEME_LISTED = 30
DEFAULT_CONTEXT_CHUNKS = 15
# El contexto que se envía al LLM se limita por separado de top_k_final: la
# recuperación conserva 15 fragmentos para métricas, pero redactar con 8 reduce
# tokens sin perder los hechos que sustentan la respuesta.
GENERATION_CONTEXT_CHUNKS = 8

# Sinónimos de temas para la búsqueda híbrida. Se aplican a la consulta de
# recuperación, no al prompt: el contexto y los tokens no aumentan. Las claves
# van sin acentos porque la consulta se compara con ``fold_text``.
QUERY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "aprendizaje automatico": ("machine learning", "deep learning"),
    "inteligencia artificial": ("artificial intelligence", "machine learning"),
    "ciencia de datos": ("data science",),
    "procesamiento de lenguaje natural": ("natural language processing",),
    "vision por computador": ("computer vision",),
    "cambio climatico": ("climate change",),
    "salud publica": ("public health",),
    "salud mental": ("mental health",),
    "biodiversidad": ("biodiversity",),
    "biotecnologia": ("biotechnology",),
    "cancer": ("cancer",),
}

# Prioridad de secciones CvLAC para re-ranking (REQUISITOS_RECUPERACION.md).
# Menor valor = mayor prioridad en el contexto enviado al modelo.
SECTION_PRIORITY: dict[str, int] = {
    "identificacion": 1,
    "formacion_academica": 1,
    "experiencia_profesional": 1,
    "articulos": 1,
    "proyectos": 1,
    "identificadores_autor": 2,
    "software": 2,
    "productos_tecnologicos": 2,
    "formacion_complementaria": 3,
    "trabajos_dirigidos": 3,
    "evento_cientifico": 3,
    "libros": 3,
    "capitulos_libro": 3,
    "procesos_tecnicas": 3,
    "asesorias": 4,
    "redes_conocimiento": 4,
    "patentes": 4,
    "insumos_politica": 4,
    "desarrollos_web": 4,
    "manuales_guias": 4,
    "redes_sociales": 5,
    "par_evaluador": 5,
}

# Fuerza de la evidencia por sección para los listados temáticos deterministas.
# Menor valor = evidencia más directa de que el investigador trabaja en el tema:
#   1. Producción verificable (artículos, proyectos, libros, capítulos).
#   2. Otros productos y actividades de investigación.
#   3. Contexto (formación, experiencia, eventos): menciones incidentales.
# Así un curso de "salud pública" no compite con un artículo sobre el tema.
EVIDENCE_SECTION_RANK: dict[str, int] = {
    "articulos": 1,
    "proyectos": 1,
    "libros": 1,
    "capitulos_libro": 1,
    "software": 2,
    "productos_tecnologicos": 2,
    "patentes": 2,
    "insumos_politica": 2,
    "procesos_tecnicas": 2,
    "desarrollos_web": 2,
    "manuales_guias": 2,
    "trabajos_dirigidos": 2,
    "identificacion": 3,
    "formacion_academica": 3,
    "formacion_complementaria": 3,
    "experiencia_profesional": 3,
    "evento_cientifico": 3,
    "asesorias": 3,
    "redes_conocimiento": 3,
    "redes_sociales": 3,
    "identificadores_autor": 3,
    "par_evaluador": 3,
}

# Secciones que cuentan como evidencia directa de trabajo en un tema. Los
# listados temáticos las usan primero y solo caen al resto si no hay ninguna.
PRODUCTIVE_SECTIONS: tuple[str, ...] = (
    "articulos",
    "proyectos",
    "libros",
    "capitulos_libro",
)

# Palabras clave que indican la sección solicitada por una consulta específica,
# en orden de especificidad (las frases más largas primero). Permiten que el
# re-ranking priorice la sección realmente preguntada (REQUISITOS_RECUPERACION.md).
SECTION_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "formacion_complementaria",
        ("formación complementaria", "formacion complementaria", "curso", "diplomado", "seminario"),
    ),
    (
        "formacion_academica",
        ("formación académica", "formacion academica", "formación", "formacion", "académica", "academica", "pregrado", "maestría", "maestria", "doctorado", "título"),
    ),
    (
        "experiencia_profesional",
        ("experiencia profesional", "experiencia", "cargo", "empleo", "trabajó", "trabajo en"),
    ),
    ("identificadores_autor", ("orcid", "identificador")),
    ("articulos", ("artículo", "articulo", "publicación", "publicacion", "publicado")),
    ("proyectos", ("proyecto",)),
    ("trabajos_dirigidos", ("trabajo dirigido", "trabajos dirigidos", "tesis")),
    ("evento_cientifico", ("evento", "congreso", "ponencia")),
    ("capitulos_libro", ("capítulo de libro", "capitulo de libro", "capítulo", "capitulo")),
    ("libros", ("libro",)),
    ("software", ("software",)),
    ("productos_tecnologicos", ("producto tecnológico", "producto tecnologico", "productos tecnológicos")),
    ("procesos_tecnicas", ("proceso", "técnica", "tecnica")),
    ("asesorias", ("asesoría", "asesoria")),
    ("redes_conocimiento", ("red de conocimiento", "redes de conocimiento")),
    ("patentes", ("patente",)),
    ("insumos_politica", ("insumo", "política pública", "politica publica")),
    ("desarrollos_web", ("desarrollo web", "aplicación web", "aplicacion web")),
    ("manuales_guias", ("manual", "guía", "guia")),
    ("redes_sociales", ("red social", "redes sociales")),
    ("par_evaluador", ("par evaluador", "evaluador")),
)

# Palabras clave genéricas: identifican una sección solo si no hay una mención
# más específica. Por ejemplo, "publicado" no debe convertir una pregunta sobre
# libros en una búsqueda de artículos, y "formación" no debe competir con
# "formación complementaria". Esto se resuelve por datos, no por investigador.
SECTION_WEAK_KEYWORDS: dict[str, frozenset[str]] = {
    "formacion_academica": frozenset({"formación", "formacion"}),
    "experiencia_profesional": frozenset({"experiencia"}),
    "articulos": frozenset({"publicado"}),
}
