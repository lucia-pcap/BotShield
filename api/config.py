# API CONSTANTS AND SECRETS (READ FROM ENVIRONMENT VARIABLES)

import os

DB_HOST = os.environ.get("DB_HOST", "")
DB_PORT = int(os.environ.get("DB_PORT", "5432"))
DB_NAME = os.environ.get("DB_NAME", "botshield")
DB_USER = os.environ.get("DB_USER", "bs")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

# secret used to sign the JWTs; the default value is only for development and tests
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-only-secret-change-me-32bytes!!")


# HMAC with SHA-256
JWT_ALGORITHM = "HS256"

INIT_TOKEN_TTL = 600 # seconds

# websites allowed to call the API from the browser (CORS), comma-separated.
# Not needed behind Traefik (same domain), only locally: web on 8080 and API on 8000
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "http://localhost:8080").split(",")

# bs_token lifetime: the client backend redeems it right after the login
BS_TOKEN_TTL = 120 # seconds

# API keys of the client backends allowed to call /v1/verify, comma-separated.
CLIENT_API_KEYS = os.environ.get("CLIENT_API_KEYS", "dev-only-api-key").split(",")

# RATE LIMIT: maximum number of requests within a time window
RATE_LIMIT_WINDOW = 60   # seconds
# per IP, /v1/init and /v1/telemetry together: a login is 2 requests, and one network (NAT) can hold many users
RATE_LIMIT_PER_IP = 60
# per sid: login attempts of the same session
RATE_LIMIT_PER_SID = 10

from pathlib import Path

# ML model: defaults to the trained model in the repo (ml/artifacts); Docker overrides it with MODEL_PATH
_REPO = Path(__file__).resolve().parents[1]
MODEL_PATH = os.environ.get("MODEL_PATH", str(_REPO / "ml" / "artifacts" / "model.joblib"))

# admin-only key for the analyst console; when empty, console queries are disabled
CONSOLE_API_KEY = os.environ.get("CONSOLE_API_KEY", "")
