from __future__ import annotations

import os

import django
import httpx
from django.core.asgi import get_asgi_application
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api.document_service import generate_pdf
from api.excel_service import replace_mol, suggestions
from api.schemas import ActForm, AssistantRequest


os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()
django_app = get_asgi_application()

app = FastAPI(title="MSP AKT API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/suggestions")
async def get_suggestions(
    q: str = "",
    kind: str = Query(default="all", pattern="^(all|equipment|employee)$"),
) -> list[dict[str, str]]:
    try:
        return suggestions(q, kind)  # type: ignore[arg-type]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/upload-mol")
async def upload_mol(file: UploadFile = File(...)) -> dict[str, str]:
    try:
        return await replace_mol(file)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/generate-act")
async def create_act(form: ActForm) -> FileResponse:
    try:
        pdf_path = generate_pdf(form)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileResponse(pdf_path, media_type="application/pdf", filename="akt-vnutrennego-peremeshcheniya.pdf")


@app.post("/api/assistant")
async def assistant(payload: AssistantRequest) -> dict[str, str]:
    llm_url = os.getenv("LLM_SERVICE_URL", "http://localhost:8001").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{llm_url}/answer", json=payload.model_dump())
            response.raise_for_status()
            return response.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM service unavailable: {exc}") from exc


application = app
application.mount("/", django_app)
