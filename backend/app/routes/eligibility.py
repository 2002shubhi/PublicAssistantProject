from fastapi import APIRouter, HTTPException

from ..models import ApplicantProfile, EligibilityResult, ScreenRequest
from ..repository import get_scheme, load_schemes
from ..services import evaluate_scheme

router = APIRouter(tags=["eligibility"])


@router.post("/screen", response_model=list[EligibilityResult])
def screen(request: ScreenRequest) -> list[EligibilityResult]:
    schemes = load_schemes()
    if request.categories:
        schemes = [scheme for scheme in schemes if scheme.category in request.categories]
    return [evaluate_scheme(scheme, request.profile, request.language) for scheme in schemes]


@router.post("/schemes/{scheme_id}/evaluate", response_model=EligibilityResult)
def evaluate_single_scheme(scheme_id: str, profile: ApplicantProfile) -> EligibilityResult:
    scheme = get_scheme(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
    return evaluate_scheme(scheme, profile)
