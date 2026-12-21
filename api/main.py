# CREATES THE APP AND REGISTERS ALL THE ROUTERS

# submodules
from routers import health, init, telemetry, verify, console
from config import CORS_ORIGINS
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# app instance
app = FastAPI()

# CORS: the browser only lets the websites in this list read the response
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

# copies every router's endpoints into the app
app.include_router(health.router)
app.include_router(init.router)
app.include_router(telemetry.router)
app.include_router(verify.router)

app.include_router(console.router)
