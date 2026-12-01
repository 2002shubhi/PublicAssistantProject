from fastapi import APIRouter, HTTPException

from ..models import Scheme, SchemeStatus
from ..repository import get_scheme, load_schemes

router = APIRouter(tags=["schemes"])


@router.get("/schemes", response_model=list[Scheme])
def list_schemes(category: str | None = None, status: SchemeStatus | None = None) -> list[Scheme]:
    schemes = load_schemes()
    if category:
        schemes = [scheme for scheme in schemes if scheme.category == category]
    if status:
        schemes = [scheme for scheme in schemes if scheme.status == status]
    return schemes


@router.get("/schemes/{scheme_id}", response_model=Scheme)
def scheme_detail(scheme_id: str) -> Scheme:
    scheme = get_scheme(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return scheme
