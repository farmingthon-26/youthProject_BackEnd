from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import form, match, policies, policy_detail, preview, recommend

app = FastAPI(
    title="26청춘 API",
    description="26청춘 프로젝트 백엔드 API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(policies.router)
app.include_router(match.router)
app.include_router(form.router)
app.include_router(recommend.router)
app.include_router(preview.router)
app.include_router(policy_detail.router)


@app.get("/health", tags=["Health"], summary="서버 연결 확인")
def health_check():
    return {"status": "ok"}
