import json
import re

from ..errors import ServiceError
from .extractor import EXTRACTOR_VERSION


def query_terms(query: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"[^\W\d]\w*", query.casefold(), re.UNICODE)))[:8]


class IndexSearch:
    def __init__(self, store):
        self.store = store

    def search(self, repository_id: str, query: str, kind="all", limit=20, offset=0) -> dict:
        self.store.database.get(repository_id)
        query = query.strip()
        if not query:
            raise ServiceError("VALIDATION_ERROR", "Enter a nonempty search query.", 422)
        folded, terms = query.casefold(), query_terms(query)
        sql, params = [], []
        if kind in {"all", "filename"}:
            sql.append("""SELECT path, content_hash, 'filename' AS kind, NULL AS detail,
                CASE WHEN cf(path)=? THEN 110 ELSE 45 END AS score, '' AS matched
                FROM indexed_files WHERE repository_id=? AND instr(cf(path),?)>0""")
            params.extend([folded, repository_id, folded])
        if kind in {"all", "symbol"}:
            sql.append("""SELECT s.path, f.content_hash, 'symbol' AS kind, s.payload_json AS detail,
                CASE WHEN cf(s.qualified_name)=? OR cf(s.name)=? THEN 120 ELSE 65 END AS score, '' AS matched
                FROM indexed_symbols s JOIN indexed_files f USING(repository_id,path)
                WHERE s.repository_id=? AND (instr(cf(s.qualified_name),?)>0 OR instr(cf(s.name),?)>0)""")
            params.extend([folded, folded, repository_id, folded, folded])
        if kind in {"all", "lexical"} and terms:
            placeholders = ",".join("?" for _ in terms)
            sql.append(f"""SELECT t.path, f.content_hash, 'lexical' AS kind, NULL AS detail,
                20*count(*)+sum(min(t.frequency,4)) AS score, group_concat(t.term,' ') AS matched
                FROM indexed_terms t JOIN indexed_files f USING(repository_id,path)
                WHERE t.repository_id=? AND t.term IN ({placeholders}) GROUP BY t.path""")
            params.extend([repository_id, *terms])
        limitations = [
            "Ranked historical metadata; source freshness is checked only when opening an excerpt. Identifier search excludes comments and literal strings; scores are heuristics, not relevance probabilities."
        ]
        with self.store.database.connection() as connection:
            connection.execute("BEGIN")
            connection.create_function("cf", 1, lambda value: value.casefold(), deterministic=True)
            generation = connection.execute(
                "SELECT generation_id FROM repository_indexes WHERE repository_id=?",
                (repository_id,),
            ).fetchone()
            if connection.execute(
                "SELECT 1 FROM indexed_files WHERE repository_id=? AND extractor_version<>? LIMIT 1",
                (repository_id, EXTRACTOR_VERSION),
            ).fetchone():
                limitations.append(
                    "Refresh the index to populate current identifier terms; older file/symbol metadata remains searchable."
                )
            items, total = [], 0
            if sql:
                union = " UNION ALL ".join(sql)
                total = connection.execute(
                    "SELECT count(*) FROM (" + union + ")", params
                ).fetchone()[0]
                rows = connection.execute(
                    "SELECT * FROM ("
                    + union
                    + ") ORDER BY score DESC,path,kind,detail LIMIT ? OFFSET ?",
                    [*params, limit, offset],
                ).fetchall()
                for row in rows:
                    symbol = json.loads(row["detail"]) if row["detail"] else None
                    reason = (
                        "Filename contains the literal query."
                        if row["kind"] == "filename"
                        else "Definition name contains the literal query."
                        if symbol
                        else "Shared identifiers: " + ", ".join(sorted(row["matched"].split()))
                    )
                    items.append(
                        dict(
                            path=row["path"],
                            content_hash=row["content_hash"],
                            kind=row["kind"],
                            symbol=symbol["qualified_name"] if symbol else None,
                            line_start=symbol["line_start"] if symbol else None,
                            line_end=symbol["line_end"] if symbol else None,
                            score=row["score"],
                            reasons=[reason],
                        )
                    )
        return dict(
            repository_id=repository_id,
            generation_id=generation[0] if generation else None,
            query=query,
            kind=kind,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            freshness="not_checked",
            limitations=limitations,
        )
