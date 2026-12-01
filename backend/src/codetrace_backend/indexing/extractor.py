import ast
import sys
from collections import Counter

from .schemas import IndexedFile

EXTRACTOR_VERSION = f"python-{sys.version_info.major}.{sys.version_info.minor}-ast-2"
MAX_SYMBOLS = 500
MAX_IMPORTS = 500
MAX_REFERENCES = 1000
MAX_NODES = 100000
MAX_NAME = 256
MAX_TERMS = 256


def extract(source: str, path: str, digest: str, byte_count: int, check) -> dict:
    value = dict(
        path=path,
        content_hash=digest,
        extractor_version=EXTRACTOR_VERSION,
        status="indexed",
        byte_count=byte_count,
        line_count=len(source.splitlines()),
        symbols=[],
        imports=[],
        references=[],
        limitations=[],
    )
    try:
        tree = ast.parse(source, filename="<indexed Python>")
        stack = [(tree, None)]
        visited = 0
        terms = Counter()
        limited = set()

        def append(field, row, maximum):
            if len(value.get(field, [])) >= maximum or any(
                isinstance(v, str) and len(v) > MAX_NAME for v in row.values()
            ):
                limited.add(field)
            else:
                value[field].append(row)

        while stack:
            check()
            node, scope = stack.pop()
            visited += 1
            if visited > MAX_NODES:
                limited.add("AST nodes")
                break
            identifiers = []
            if isinstance(node, ast.Name):
                identifiers = [node.id]
            elif isinstance(node, ast.Attribute):
                identifiers = [node.attr]
            elif isinstance(node, ast.arg):
                identifiers = [node.arg]
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                identifiers = [node.name]
            elif isinstance(node, ast.alias):
                identifiers = node.name.split(".")[:32] + ([node.asname] if node.asname else [])
            for identifier in identifiers:
                term = identifier.casefold()
                if identifier.isidentifier() and len(term) <= 64:
                    terms[term] += 1
                else:
                    limited.add("identifier terms")
            child_scope = scope
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qualified = f"{scope}.{node.name}" if scope else node.name
                append(
                    "symbols",
                    dict(
                        name=node.name,
                        qualified_name=qualified,
                        parent=scope,
                        kind="class"
                        if isinstance(node, ast.ClassDef)
                        else "async_function"
                        if isinstance(node, ast.AsyncFunctionDef)
                        else "function",
                        line_start=min([node.lineno, *(n.lineno for n in node.decorator_list)]),
                        definition_line=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                    ),
                    MAX_SYMBOLS,
                )
                child_scope = qualified if len(qualified) <= MAX_NAME else scope
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    append(
                        "imports",
                        dict(
                            module=alias.name
                            if isinstance(node, ast.Import)
                            else node.module or "",
                            name=None if isinstance(node, ast.Import) else alias.name,
                            alias=alias.asname,
                            level=getattr(node, "level", 0),
                            scope=scope,
                            line_start=node.lineno,
                            line_end=node.end_lineno or node.lineno,
                        ),
                        MAX_IMPORTS,
                    )
            elif isinstance(node, ast.Call):
                parts, target = [], node.func
                while isinstance(target, ast.Attribute) and len(parts) < 32:
                    parts.append(target.attr)
                    target = target.value
                if isinstance(target, ast.Name):
                    parts.append(target.id)
                    append(
                        "references",
                        dict(
                            name=".".join(reversed(parts)),
                            scope=scope,
                            line=node.lineno,
                            relationship="syntactic_call_candidate",
                        ),
                        MAX_REFERENCES,
                    )
            body = (
                set(node.body)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                else set()
            )
            for child in reversed(list(ast.iter_child_nodes(node))):
                # Only definition bodies enter the new named container.
                nested = child_scope if child in body else scope
                stack.append((child, nested))
        if len(terms) > MAX_TERMS:
            limited.add("identifier terms")
        value["terms"] = [
            dict(term=term, frequency=min(count, MAX_NODES))
            for term, count in sorted(terms.items(), key=lambda pair: (-pair[1], pair[0]))[
                :MAX_TERMS
            ]
        ]
        if limited:
            value["limitations"].append("Extraction truncated: " + ", ".join(sorted(limited)) + ".")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        value.update(
            status="parse_error",
            symbols=[],
            imports=[],
            references=[],
            limitations=[
                "Python syntax could not be parsed within the supported parser bounds. Diff-only review remains available."
            ],
        )
    for field in ("symbols", "imports", "references", "terms"):
        value[f"{field}_count"] = len(value.get(field, []))
    return IndexedFile.model_validate(value).model_dump(mode="json")
