"""SQLite FTS5 evidence index.

Índice léxico exacto sobre los fragmentos del corpus. Sustituye la búsqueda
vectorial cuando la consulta pide "todos los investigadores que mencionan X":
el top-k vectorial puede dejar fuera autores relevantes y su recuerdo depende
del tamaño del corpus, mientras que una búsqueda de frase en un índice
invertido es exhaustiva y su coste depende de las coincidencias.

Se construye desde los payloads ya indexados en Qdrant (sin re-embeber) y se
mantiene al día desde el ``Indexer`` cuando hay índice configurado.

Esquema:
    chunks       Un registro por fragmento, con los metadatos del payload.
    chunks_fts   Índice FTS5 external-content sobre ``chunks.body``. El
                 tokenizador ``unicode61 remove_diacritics 2`` hace que
                 "salud publica" encuentre "salud pública" (y viceversa).
    meta         Versión de esquema y colección de origen.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import uuid
from collections.abc import Iterable, Sequence
from contextlib import closing
from pathlib import Path

from ...core.affiliations import group_aliases
from ...core.constants import EVIDENCE_SECTION_RANK
from ...domain.entities.chunk import Chunk
from ...domain.value_objects.cvlac_url import CvLACUrl
from ...domain.value_objects.evidence_listing import EvidenceListing
from ...domain.value_objects.section import Section
from ..analysis.deterministic_analyzer import fold_text

logger = logging.getLogger(__name__)

SCHEMA_VERSION = "1"
_MIN_PHRASE_TOKEN_LENGTH = 2

_SCHEMA_TABLES = """
CREATE TABLE IF NOT EXISTS meta(
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks(
    id INTEGER PRIMARY KEY,
    point_id TEXT UNIQUE,
    author TEXT NOT NULL,
    author_fold TEXT NOT NULL,
    section TEXT NOT NULL,
    section_rank INTEGER NOT NULL,
    url TEXT NOT NULL,
    researcher_id TEXT NOT NULL,
    departamentos TEXT NOT NULL,
    grupos TEXT NOT NULL,
    scope TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_author ON chunks(author_fold);
CREATE INDEX IF NOT EXISTS chunks_section ON chunks(section);
"""

# El índice FTS5 es external-content: no se puede borrar con DELETE normal. El
# reset elimina los disparadores y la tabla virtual antes de vaciar ``chunks``.
_SCHEMA_FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    body,
    content='chunks',
    content_rowid='id',
    tokenize="unicode61 remove_diacritics 2"
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, body) VALUES (new.id, new.body);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, body)
    VALUES ('delete', old.id, old.body);
END;
CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, body)
    VALUES ('delete', old.id, old.body);
    INSERT INTO chunks_fts(rowid, body) VALUES (new.id, new.body);
END;
"""

_RESET_FTS = """
DROP TRIGGER IF EXISTS chunks_ai;
DROP TRIGGER IF EXISTS chunks_ad;
DROP TRIGGER IF EXISTS chunks_au;
DROP TABLE IF EXISTS chunks_fts;
"""

_INSERT = """
INSERT INTO chunks(
    point_id, body, author, author_fold, section, section_rank,
    url, researcher_id, departamentos, grupos, scope
) VALUES (?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(point_id) DO UPDATE SET
    body=excluded.body,
    author=excluded.author,
    author_fold=excluded.author_fold,
    section=excluded.section,
    section_rank=excluded.section_rank,
    url=excluded.url,
    researcher_id=excluded.researcher_id,
    departamentos=excluded.departamentos,
    grupos=excluded.grupos,
    scope=excluded.scope
"""


class EvidenceIndexError(RuntimeError):
    """El índice no existe, está incompleto o no es compatible."""


def normalize_phrase(phrase: str) -> str:
    """Normaliza una frase para el índice: sin acentos, minúsculas, 1 espacio."""
    return " ".join(fold_text(phrase or "").split())


def fts_query(phrases: Sequence[str]) -> str | None:
    """Construye una consulta FTS5 de frases (OR), o ``None`` si no hay nada."""
    clauses: list[str] = []
    for phrase in phrases:
        tokens = re.findall(r"[0-9a-z]+", normalize_phrase(phrase))
        tokens = [token for token in tokens if len(token) >= _MIN_PHRASE_TOKEN_LENGTH]
        if not tokens:
            continue
        clauses.append('"' + " ".join(tokens) + '"')
    if not clauses:
        return None
    return " OR ".join(dict.fromkeys(clauses))


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _scope_values(departamentos: Sequence[str], grupos: Sequence[str]) -> str:
    """Cadena ``|a|b|`` con afiliaciones y acrónimos normalizados.

    Incluye los acrónimos derivados del nombre del grupo ("(GAIA)"), porque es
    la forma habitual de preguntar por él; así el filtro por afiliación del
    índice coincide con el que resuelve los metadatos.
    """
    values: list[str] = [*departamentos, *grupos]
    for group in grupos:
        values.extend(group_aliases(group))
    folded = [normalize_phrase(value) for value in values]
    folded = [value for value in folded if value]
    return "|" + "|".join(dict.fromkeys(folded)) + "|" if folded else "|"


def chunk_identity(chunk: Chunk) -> str:
    """Id lógico determinista, igual al del almacén vectorial."""
    identity = chunk.researcher_id or chunk.author
    key = f"{identity}:{chunk.section.value}:{chunk.content}"
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, key))


def _row_from_chunk(chunk: Chunk) -> tuple:
    section = chunk.section.value
    return (
        chunk_identity(chunk),
        chunk.content,
        chunk.author,
        normalize_phrase(chunk.author),
        section,
        EVIDENCE_SECTION_RANK.get(section, 3),
        chunk.url.value,
        chunk.researcher_id,
        json.dumps(list(chunk.departamentos), ensure_ascii=False),
        json.dumps(list(chunk.grupos), ensure_ascii=False),
        _scope_values(chunk.departamentos, chunk.grupos),
    )


class SqliteEvidenceIndexBuilder:
    """Escritura del índice: reconstrucción completa o altas incrementales."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=OFF")
        self._conn.executescript(_SCHEMA_TABLES)
        self._conn.executescript(_SCHEMA_FTS)
        self._conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema', ?)",
            (SCHEMA_VERSION,),
        )
        self._buffer: list[tuple] = []
        self.added = 0

    def set_meta(self, key: str, value: str) -> None:
        """Guarda un metadato (por ejemplo, la colección de origen)."""
        self._conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value)
        )

    def reset(self) -> None:
        """Vacía el índice para reconstruirlo desde cero."""
        self._buffer.clear()
        # Orden importante: sin disparadores ni tabla FTS no se intenta borrar
        # del índice invertido filas que ya no están (FTS5 external-content
        # informa "database disk image is malformed" si se desincroniza).
        self._conn.executescript(_RESET_FTS)
        self._conn.execute("DELETE FROM chunks")
        self._conn.executescript(_SCHEMA_FTS)
        self._conn.commit()

    def add_chunks(self, chunks: Iterable[Chunk]) -> int:
        """Añade fragmentos de forma idempotente (mismo id lógico)."""
        count = 0
        for chunk in chunks:
            self._buffer.append(_row_from_chunk(chunk))
            count += 1
            if len(self._buffer) >= 512:
                self._flush()
        self._flush()
        self.added += count
        return count

    def _flush(self) -> None:
        if not self._buffer:
            return
        self._conn.executemany(_INSERT, self._buffer)
        self._conn.commit()
        self._buffer.clear()

    def finish(self) -> dict[str, int]:
        """Consolida el índice y devuelve estadísticas."""
        self._flush()
        total = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        authors = self._conn.execute(
            "SELECT COUNT(DISTINCT author_fold) FROM chunks"
        ).fetchone()[0]
        self._conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('optimize')")
        self._conn.commit()
        self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self._conn.commit()
        # Deja el archivo en modo rollback: un lector en un volumen de solo
        # lectura puede abrirlo sin necesitar el archivo -shm de WAL.
        self._conn.execute("PRAGMA journal_mode=DELETE")
        self._conn.commit()
        return {"chunks": int(total), "authors": int(authors)}

    def close(self) -> None:
        self._conn.close()


class SqliteEvidenceIndex:
    """Lectura del índice FTS5 (una conexión por consulta, solo lectura).

    Abrir la conexión en cada consulta evita dos problemas operativos: una
    reconstrucción del índice se ve en la siguiente consulta sin reiniciar el
    backend, y no quedan conexiones persistentes en los hilos del *pool*.
    """

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        if not self._path.is_file():
            raise EvidenceIndexError(f"No existe el índice de evidencia: {path}")
        try:
            with closing(self._open()) as conn:
                row = conn.execute(
                    "SELECT value FROM meta WHERE key='schema'"
                ).fetchone()
            if row is None or row[0] != SCHEMA_VERSION:
                raise EvidenceIndexError(
                    f"Esquema incompatible en {path}: {row[0] if row else 'vacío'}"
                )
        except sqlite3.Error as error:
            raise EvidenceIndexError(
                f"Índice de evidencia ilegible: {error}"
            ) from error

    def _open(self) -> sqlite3.Connection:
        """Abre una conexión de solo lectura (inmutable si no hay -shm)."""
        uri = f"file:{self._path.as_posix()}?mode=ro"
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(uri, uri=True)
            conn.execute("SELECT 1 FROM chunks LIMIT 1")
        except sqlite3.Error:
            # Volumen de solo lectura sin -shm: se abre como inmutable. Es
            # seguro porque el índice se reconstruye completo, no se edita
            # en caliente.
            if conn is not None:
                conn.close()
            conn = sqlite3.connect(f"{uri}&immutable=1", uri=True)
        conn.execute("PRAGMA query_only=ON")
        return conn

    def search_phrases(
        self,
        phrases: Sequence[str],
        sections: Sequence[Section] = (),
        affiliations: Sequence[str] = (),
        limit: int = 60,
    ) -> EvidenceListing:
        query = fts_query(phrases)
        if query is None or limit < 1:
            return EvidenceListing()

        conditions = ["chunks_fts MATCH ?"]
        params: list[object] = [query]
        if sections:
            placeholders = ",".join("?" for _ in sections)
            conditions.append(f"c.section IN ({placeholders})")
            params.extend(section.value for section in sections)
        for affiliation in affiliations:
            folded = normalize_phrase(affiliation)
            if not folded:
                continue
            conditions.append("c.scope LIKE ? ESCAPE '\\'")
            params.append(f"%|{_escape_like(folded)}|%")

        where = " AND ".join(conditions)
        sql = f"""
            WITH hits AS (
                SELECT c.id, c.author, c.author_fold, c.section, c.section_rank,
                       c.url, c.researcher_id, c.departamentos, c.grupos, c.body
                FROM chunks_fts f
                JOIN chunks c ON c.id = f.rowid
                WHERE {where}
            ),
            ranked AS (
                SELECT *,
                       ROW_NUMBER() OVER (
                           PARTITION BY author_fold
                           ORDER BY section_rank, length(body)
                       ) AS position,
                       COUNT(*) OVER (PARTITION BY author_fold) AS matches
                FROM hits
            )
            SELECT author, section, url, researcher_id, departamentos, grupos,
                   body, matches
            FROM ranked
            WHERE position = 1
            ORDER BY section_rank, matches DESC, author
            LIMIT ?
        """
        with closing(self._open()) as conn:
            rows = conn.execute(sql, [*params, limit]).fetchall()
            if not rows:
                return EvidenceListing()

            total = len(rows)
            if total >= limit:
                total = conn.execute(
                    f"SELECT COUNT(DISTINCT c.author_fold) FROM chunks_fts f "
                    f"JOIN chunks c ON c.id = f.rowid WHERE {where}",
                    params,
                ).fetchone()[0]

        chunks = tuple(
            Chunk(
                content=row[6],
                author=row[0],
                section=Section(row[1]),
                url=CvLACUrl(row[2]),
                score=float(row[7]),
                researcher_id=row[3] or "",
                departamentos=tuple(_load_list(row[4])),
                grupos=tuple(_load_list(row[5])),
            )
            for row in rows
        )
        found = frozenset(chunk.section.value for chunk in chunks)
        return EvidenceListing(chunks=chunks, total=int(total), sections=found)

    def count_phrases(
        self,
        phrases: Sequence[str],
        sections: Sequence[Section] = (),
        affiliations: Sequence[str] = (),
    ) -> int:
        """Autores distintos con evidencia de las frases (sin traer fragmentos)."""
        query = fts_query(phrases)
        if query is None:
            return 0
        conditions = ["chunks_fts MATCH ?"]
        params: list[object] = [query]
        if sections:
            placeholders = ",".join("?" for _ in sections)
            conditions.append(f"c.section IN ({placeholders})")
            params.extend(section.value for section in sections)
        for affiliation in affiliations:
            folded = normalize_phrase(affiliation)
            if not folded:
                continue
            conditions.append("c.scope LIKE ? ESCAPE '\\'")
            params.append(f"%|{_escape_like(folded)}|%")
        where = " AND ".join(conditions)
        with closing(self._open()) as conn:
            row = conn.execute(
                f"SELECT COUNT(DISTINCT c.author_fold) FROM chunks_fts f "
                f"JOIN chunks c ON c.id = f.rowid WHERE {where}",
                params,
            ).fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        """No-op: las conexiones se abren y cierran por consulta."""


def _load_list(value: str) -> list[str]:
    """Convierte el JSON almacenado en lista (tolerante a datos antiguos)."""
    if not value:
        return []
    try:
        data = json.loads(value)
    except ValueError:
        return []
    return [str(item) for item in data] if isinstance(data, list) else []
