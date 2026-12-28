"""Base de conhecimento de cada empresa: documentos publicados pelo RH, chunking e indexação."""

import hashlib
import logging
from pathlib import Path

import psycopg

from . import config, db, guard, llm

log = logging.getLogger("assistant.knowledge")


def content_hash(title: str, content: str) -> str:
    return hashlib.sha256(f"{title}\n{content}".encode()).hexdigest()


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    """Separa o front matter (só o campo title é lido) do corpo do documento."""
    title = fallback_title
    body = text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def chunk(title: str, content: str) -> list[str]:
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in content.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif not line.startswith("# "):
            sections[-1][1].append(line)

    chunks = []
    for section, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        header = f"# {title} | {section}" if section else f"# {title}"
        current = ""
        for paragraph in body.split("\n\n"):
            if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
                chunks.append(f"{header}\n{current.strip()}")
                current = ""
            current += paragraph + "\n\n"
        if current.strip():
            chunks.append(f"{header}\n{current.strip()}")
    return chunks


def publish_document(tenant_id: str, doc_id: str, title: str, content: str) -> dict:
    """Publica ou atualiza o documento e os derivados dele numa transação só."""
    with db.connect() as conn, conn.transaction():
        _lock_tenant(conn, tenant_id)
        _upsert(conn, tenant_id, doc_id, title, content)
        return reindex(conn, tenant_id)


def revoke_document(tenant_id: str, doc_id: str) -> dict | None:
    """Remove o documento e tudo o que foi derivado dele. Devolve None se o documento não existe."""
    with db.connect() as conn, conn.transaction():
        _lock_tenant(conn, tenant_id)
        deleted = conn.execute("DELETE FROM documents WHERE tenant_id = %s AND doc_id = %s",
                               (tenant_id, doc_id)).rowcount
        return reindex(conn, tenant_id) if deleted else None


def _lock_tenant(conn: psycopg.Connection, tenant_id: str) -> None:
    """Uma mudança por vez em cada empresa: a linha da versão serve de trava até o fim da transação."""
    conn.execute("INSERT INTO knowledge_versions (tenant_id, version) VALUES (%s, 0) ON CONFLICT DO NOTHING",
                 (tenant_id,))
    conn.execute("SELECT 1 FROM knowledge_versions WHERE tenant_id = %s FOR UPDATE", (tenant_id,))


def _upsert(conn: psycopg.Connection, tenant_id: str, doc_id: str, title: str, content: str) -> None:
    conn.execute(
        "INSERT INTO documents (tenant_id, doc_id, title, content, content_hash) VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (tenant_id, doc_id) DO UPDATE SET title = EXCLUDED.title, content = EXCLUDED.content, "
        "content_hash = EXCLUDED.content_hash, updated_at = NOW()",
        (tenant_id, doc_id, title, content, content_hash(title, content)),
    )


def current_version(tenant_id: str) -> int:
    with db.connect() as conn:
        row = conn.execute("SELECT version FROM knowledge_versions WHERE tenant_id = %s", (tenant_id,)).fetchone()
    return row[0] if row else 0


def list_documents(tenant_id: str) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT doc_id, title, updated_at FROM documents WHERE tenant_id = %s ORDER BY doc_id",
                            (tenant_id,)).fetchall()
    return [{"doc_id": r[0], "title": r[1], "updated_at": r[2].isoformat()} for r in rows]


def reindex(conn: psycopg.Connection, tenant_id: str) -> dict:
    """Leva o índice da empresa ao estado dos documentos: indexa o que mudou e apaga o que deixou de existir.

    Idempotente: sem mudança, não toca em nada. Com mudança, avança a versão da base e descarta as
    respostas guardadas, que são derivadas dela.
    """
    documents = conn.execute("SELECT doc_id, title, content, content_hash FROM documents WHERE tenant_id = %s",
                             (tenant_id,)).fetchall()
    indexed = dict(conn.execute("SELECT DISTINCT doc_id, doc_hash FROM chunks WHERE tenant_id = %s",
                                (tenant_id,)).fetchall())

    summary = {"indexed": [], "unchanged": [], "withheld": {},
               "removed": sorted(set(indexed) - {d[0] for d in documents})}
    for doc_id in summary["removed"]:
        conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
    for doc_id, title, content, doc_hash in documents:
        if indexed.get(doc_id) == doc_hash:
            summary["unchanged"].append(doc_id)
            continue
        # O documento fica guardado como o RH publicou; o que vai para o índice é só a versão saneada.
        safe_title, safe_content, withheld = guard.sanitize(title, content)
        if withheld:
            summary["withheld"][doc_id] = withheld
        pieces = chunk(safe_title, safe_content)
        vectors = llm.embed(pieces) if pieces else []
        conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
        for ordinal, (text, vector) in enumerate(zip(pieces, vectors)):
            conn.execute(
                "INSERT INTO chunks (tenant_id, doc_id, doc_hash, ordinal, title, content, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                (tenant_id, doc_id, doc_hash, ordinal, safe_title, text, db.vector_literal(vector)),
            )
        summary["indexed"].append(doc_id)

    if summary["indexed"] or summary["removed"]:
        conn.execute("UPDATE knowledge_versions SET version = version + 1 WHERE tenant_id = %s", (tenant_id,))
        conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
        conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))
    log.info("reindex tenant=%s indexed=%s removed=%s withheld=%s", tenant_id, summary["indexed"],
             summary["removed"], {d: len(w) for d, w in summary["withheld"].items()})
    return summary


def seed() -> None:
    """Carrega a base inicial de cada empresa quando o banco está vazio."""
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] > 0:
            return
    base = Path(config.KNOWLEDGE_BASE_DIR)
    for tenant_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        tenant_id = tenant_dir.name
        with db.connect() as conn, conn.transaction():
            _lock_tenant(conn, tenant_id)
            for path in sorted(tenant_dir.glob("*.md")):
                title, body = parse_markdown(path.read_text(encoding="utf-8"), path.stem)
                _upsert(conn, tenant_id, path.stem, title, body)
            reindex(conn, tenant_id)
