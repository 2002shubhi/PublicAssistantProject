import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routes import chat, eligibility, schemes, speech, whatsapp

app = FastAPI(title="Rajasthan Assistant Nerd", version="0.1.0")
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(schemes.router, prefix="/api")
app.include_router(eligibility.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(speech.router, prefix="/api")
app.include_router(whatsapp.router, prefix="/api")  # refuses everything until its settings are filled in


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
