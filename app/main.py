from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.workflows.recovery import recover_workflows


@asynccontextmanager
async def lifespan(app: FastAPI):
    recover_workflows()  # finish whatever a crash or restart interrupted
    yield


app = FastAPI(title="OpsPilot", version="0.3.0", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok"}