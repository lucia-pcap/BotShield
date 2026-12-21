"""Stores the API's evaluations in PostgreSQL."""

from pathlib import Path

import psycopg # PostgreSQL driver for Python
from psycopg.types.json import Jsonb

import config


class DatabaseNotConfigured(Exception):
    """The connection needed to store an evaluation is missing."""


def get_db_password() -> str:
    """Reads the password from Docker Secrets."""
    secret_path = Path("/run/secrets/db_password")

    if secret_path.is_file():
        try:
            return secret_path.read_text(encoding="utf-8").rstrip("\r\n")
        except OSError as exc:
            raise DatabaseNotConfigured(
                "Could not read the PostgreSQL secret"
            ) from exc

    # fallback for the local environment and the existing tests
    return config.DB_PASSWORD


def save_decision(telemetry: dict, trust_score: float, decision: str, explanation: str):
    password = get_db_password()

    if not config.DB_HOST or not password:
        raise DatabaseNotConfigured("PostgreSQL connection is not configured")

    with psycopg.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=password,
        connect_timeout=5,
        options="-c statement_timeout=5000",
    ) as conn:
        # committed when leaving the block; if it fails, the transaction is rolled back
        conn.execute(
            """
            INSERT INTO public.ai_decision_events
                (telemetry, trust_score, decision, explanation)
            VALUES (%s, %s, %s, %s)
            """,
            (Jsonb(telemetry), trust_score, decision, explanation),
        )

def save_telemetry(telemetry: dict):
    """
    Stores the whole SDK JSON in the training table.

    Params:
        telemetry: the JSON exactly as the SDK sent it (including fields Pydantic does not know)

    Raises:
        DatabaseNotConfigured: if the PostgreSQL host or password is missing
        psycopg.Error: if the connection or the INSERT fails
    """
    # password from the Docker secret or, locally, from the environment variable
    password = get_db_password()

    # without a host or a password there is no point in trying to connect
    if not config.DB_HOST or not password:
        raise DatabaseNotConfigured("PostgreSQL connection is not configured")

    # at most 5 s to connect and 5 s for the INSERT: a login never hangs
    with psycopg.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=password,
        connect_timeout=5,
        options="-c statement_timeout=5000",
    ) as conn:
        # commits when leaving the block; on an exception, rolls back
        # PostgreSQL fills id and received_at by itself
        # psycopg substitutes %s safely (no f-strings -> no SQL injection)
        conn.execute(
            "INSERT INTO public.ai_training_telemetry_events (telemetry) VALUES (%s)",
            (Jsonb(telemetry),),   # one-element tuple: the comma is required
        )
