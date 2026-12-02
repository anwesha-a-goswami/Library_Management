from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from microservices.common import install_error_handlers
from .database import Base, engine
from .routers import router

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Auth & Membership Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)
app.include_router(router)
