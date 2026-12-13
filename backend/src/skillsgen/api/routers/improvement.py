from fastapi import APIRouter, HTTPException

from skillsgen.api.deps import MethodologyDep, SessionDep, TenantDep, UserDep
from skillsgen.improvement import BestPracticeResult, check_best_practices
from skillsgen.improvement.service import latest_review
from skillsgen.llm import LLMError
from skillsgen.llmconfig import build_llm_client, load_llm_config

router = APIRouter(prefix="/api/improvement", tags=["improvement"])


@router.get("/best-practices", response_model=BestPracticeResult | None)
def get_best_practices(session: SessionDep) -> BestPracticeResult | None:
    """The last comparison, if any."""
    return latest_review(session)


@router.post("/best-practices/check", response_model=BestPracticeResult)
def post_best_practices_check(
    session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> BestPracticeResult:
    """Read the skill authoring guide now and compare it with the methodology (only when asked)."""
    client = build_llm_client(load_llm_config(session))
    try:
        return check_best_practices(session, tenant, m, client, user)
    except LLMError as exc:
        raise HTTPException(502, f"Modello linguistico non disponibile: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # network errors reading the guide
        raise HTTPException(502, f"Guida non raggiungibile: {exc}") from exc
