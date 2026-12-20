from fastapi import APIRouter, HTTPException, Request
from backend.orchestrator.runner import Query as QueryRequest
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.orchestrator.runner import Runner

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


runner = Runner()





@router.post("/run")
@limiter.limit("20/minute")
def run_pipeline(request: Request, body: QueryRequest):
    try:
        result = runner.run(body.query)
        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail="Could not complete query")