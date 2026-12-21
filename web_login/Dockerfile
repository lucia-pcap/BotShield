FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# -r = system user
# -u 10002 = user id we assign to it
# bs = user name (from BotShield)
RUN useradd -r -u 10002 bs

# from here on, everything runs as user bs
USER bs

EXPOSE 8080

# uvicorn is the web server (like GlassFish)
# FastAPI is the application framework (like servlets)
# app:app -> opens app.py (I), finds the FastAPI object app (II)
#            and makes it listen for requests on the network
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]