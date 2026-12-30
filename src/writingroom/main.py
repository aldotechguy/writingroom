from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from writingroom.db import Base, engine, get_db
from writingroom.routers import auth, profiles, projects


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="WritingRoom API", version="0.1.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(projects.router)


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
