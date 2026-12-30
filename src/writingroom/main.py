from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from writingroom.config import settings
from writingroom.db import Base, engine, get_db
from writingroom.routers import auth, community, invites, profiles, projects, reader, subscriptions

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    import asyncio

    from sqlalchemy.exc import OperationalError

    for attempt in range(3):
        try:
            Base.metadata.create_all(bind=engine)
            break
        except OperationalError:
            if attempt == 2:
                raise
            await asyncio.sleep(1.0)
    yield


app = FastAPI(title="WritingRoom API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(projects.router)
app.include_router(invites.router)
app.include_router(reader.router)
app.include_router(subscriptions.router)
app.include_router(community.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
