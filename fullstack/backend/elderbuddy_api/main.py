import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import Base, engine
from .errors import ApiError, error_response, new_request_id
from .routers import auth, chat, family, memories, reminders

Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.APP_NAME, version="1.0.0", debug=settings.DEBUG)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or new_request_id()
    request.state.request_id = rid
    try:
        response = await call_next(request)
    except ApiError as exc:
        response = error_response(request, exc, rid)
    except Exception:
        response = JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {
                    "code": "INTERNAL",
                    "message": "服务器内部错误",
                    "request_id": rid,
                    "details": {},
                },
            },
        )
    response.headers["X-Request-ID"] = rid
    return response


@app.get("/health")
def health():
    return {"ok": True, "data": {"status": "healthy", "version": "1.0.0"}}


app.include_router(auth.router)
app.include_router(reminders.router)
app.include_router(memories.router)
app.include_router(family.router)
app.include_router(chat.router)
