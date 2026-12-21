# CHECKS THAT THE API IS STILL UP

from fastapi import APIRouter

router = APIRouter()

@router.get("/healthz")
def status():
    return {"status": "ok"}
