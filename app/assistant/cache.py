"""Cache de respostas: exato (por chave) e semântico (pgvector).

A resposta depende da empresa, da versão da base de conhecimento, do modelo e da pergunta, e os dois
caches separam por tudo isso. Pergunta pessoal não passa por aqui: quem decide é main.answer.
"""

import hashlib
import json
import re

from psycopg.types.json import Jsonb

from . import config, db, telemetry


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(tenant_id: str, kb_version: int, question: str) -> str:
    parts = [tenant_id, kb_version, config.CHAT_MODEL, normalize(question)]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def record_bypass(reason: str) -> None:
    """Deixa no trace que o cache foi pulado de propósito, e por quê."""
    with telemetry.span("cache.bypass", {"app.cache.bypass_reason": reason}):
        pass


def get_exact(tenant_id: str, kb_version: int, question: str) -> dict | None:
    with telemetry.span("cache.exact") as span:
        with db.connect() as conn:
            row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                               (exact_key(tenant_id, kb_version, question),)).fetchone()
        span.set_attribute("app.cache.hit", row is not None)
    return row[0] if row else None


def put_exact(tenant_id: str, kb_version: int, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, question, response) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(tenant_id, kb_version, question), tenant_id, question, Jsonb(response)),
        )


def get_semantic(tenant_id: str, kb_version: int, embedding: list[float]) -> dict | None:
    vector = db.vector_literal(embedding)
    with telemetry.span("cache.semantic") as span:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
                "WHERE tenant_id = %s AND kb_version = %s AND model = %s "
                "ORDER BY embedding <=> %s::vector LIMIT 1",
                (vector, tenant_id, kb_version, config.CHAT_MODEL, vector),
            ).fetchone()
        hit = row is not None and row[1] >= config.SEMANTIC_CACHE_THRESHOLD
        span.set_attribute("app.cache.hit", hit)
        if row is not None:
            span.set_attribute("app.cache.similarity", float(row[1]))
    return row[0] if hit else None


def put_semantic(tenant_id: str, kb_version: int, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, kb_version, model, question, embedding, response) "
            "VALUES (%s, %s, %s, %s, %s::vector, %s)",
            (tenant_id, kb_version, config.CHAT_MODEL, question, db.vector_literal(embedding), Jsonb(response)),
        )
