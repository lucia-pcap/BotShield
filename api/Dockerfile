FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/botshield/packages

WORKDIR /botshield/api

COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY packages/hg_features /botshield/packages/hg_features
COPY ml/artifacts /botshield/ml/artifacts
COPY api .

# -r = system user
# -u 10002 = user id we assign to it
# bs = user name (from BotShield)
RUN useradd -r -u 10002 bs

USER bs

EXPOSE 8080

# --forwarded-allow-ips "*": uvicorn trusts the X-Forwarded-For header and takes the client's real IP
# (without it, every request would seem to come from Traefik's IP and the per-IP rate limit
# would count them together). It is safe because the container publishes no port: it can only be
# reached through traefik_net, and Traefik overwrites the X-Forwarded-For sent by the browser.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--root-path", "/api", "--proxy-headers", "--forwarded-allow-ips", "*"]
