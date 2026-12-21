"""Read-only admin queries for the analyst console; separate from the SDK keys."""
import logging
import secrets
from datetime import datetime
from typing import Literal

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
import config
from db import DatabaseNotConfigured, get_db_password

router = APIRouter(prefix="/v1/console", tags=["console"])
logger = logging.getLogger(__name__)


def require_console_key(authorization: str = Header(default="")):
    key = config.CONSOLE_API_KEY
    if not key:
        raise HTTPException(503, "Console is not configured on the server")
    if not secrets.compare_digest(authorization.encode(), f"Bearer {key}".encode()):
        raise HTTPException(401, "Invalid console key")


@router.get("/decisions", dependencies=[Depends(require_console_key)])
def decisions(
    response: Response,
    decision: Literal["allow", "verify", "block", "abstain"] | None = None,
    q: str = Query(default="", max_length=200),
    start: datetime | None = None,
    end: datetime | None = None,
    min_score: float = Query(default=0, ge=0, le=1),
    max_score: float = Query(default=1, ge=0, le=1),
    page: int = Query(default=1, ge=1, le=100000),
    page_size: int = Query(default=25, ge=1, le=100),
):
    response.headers["Cache-Control"] = "no-store"
    if any(value is not None and value.utcoffset() is None for value in (start, end)):
        raise HTTPException(422, "Dates must include a time zone")
    if min_score > max_score or (start and end and start > end):
        raise HTTPException(422, "Invalid filter range")
    conditions, params = [], []
    for clause, value in [
        ("decision = %s", decision), ("evaluated_at >= %s", start),
        ("evaluated_at <= %s", end),
    ]:
        if value is not None:
            conditions.append(clause)
            params.append(value)
    if min_score != 0 or max_score != 1:
        conditions.append("trust_score BETWEEN %s AND %s")
        params.extend([min_score, max_score])
    if q:
        conditions.append("(id::text = %s OR strpos(lower(coalesce(telemetry->>'sid', '')), lower(%s)) > 0 OR strpos(lower(explanation), lower(%s)) > 0)")
        params.extend([q, q, q])
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    try:
        password = get_db_password()
        if not config.DB_HOST or not password:
            raise DatabaseNotConfigured()
        with psycopg.connect(
            host=config.DB_HOST, port=config.DB_PORT, dbname=config.DB_NAME,
            user=config.DB_USER, password=password, connect_timeout=5,
            options="-c statement_timeout=5000", row_factory=dict_row,
        ) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            stats = conn.execute("""SELECT count(*) AS total, avg(trust_score) AS avg_score,
                count(*) FILTER (WHERE decision = 'allow') AS allow,
                count(*) FILTER (WHERE decision = 'verify') AS verify,
                count(*) FILTER (WHERE decision = 'block') AS block,
                count(*) FILTER (WHERE decision = 'abstain') AS abstain
                FROM public.ai_decision_events""" + where, params).fetchone()
            rows = conn.execute("""SELECT id::text AS id, evaluated_at, trust_score, decision,
                explanation, telemetry FROM public.ai_decision_events""" + where +
                " ORDER BY evaluated_at DESC, id DESC LIMIT %s OFFSET %s",
                [*params, page_size, (page - 1) * page_size]).fetchall()
        return {"items": rows, "stats": stats, "page": page, "page_size": page_size}
    except (DatabaseNotConfigured, psycopg.Error):
        logger.exception("Error querying the decisions")
        raise HTTPException(503, "Decisions cannot be queried right now") from None
