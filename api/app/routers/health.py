from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/healthz")
def healthz(request: Request) -> dict:
    return {"status": "ok", "model_version": request.app.state.model.metadata["version"]}
