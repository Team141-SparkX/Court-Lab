from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app.computer_vision.technique_evaluation import rules
from app.schemas.evaluation import (
    Evaluation, EvaluationRequest, EvaluationSummary, Phase, PhaseEvaluation, Registry,
)
from app.schemas.phase import Hand
from app.services import evaluation_service as service

router = APIRouter(tags=["Technique evaluation"])
PATH = "/videos/{video_id}/evaluation"
ERRORS = {404: {"description": "Missing saved input or result"},
          409: {"description": "Stale input, ambiguous hand or active job"},
          500: {"description": "Invalid stored data or storage failure"}}


@router.get("/evaluation/rules")
def evaluation_rules(request: Request) -> Registry:
    """List descriptive rules and active engineering limits."""
    return Registry(version=rules.VERSION, rules=rules.RULES, references=rules.REFERENCES,
                    policy=service.policy_for(request.app.state.settings))


@router.post(PATH, responses=ERRORS)
def generate_evaluation(video_id: UUID, request: Request, body: EvaluationRequest | None = None) -> Evaluation:
    """Evaluate saved data only. Supply handedness when both phase analyses exist."""
    state = request.app.state
    with state.evaluation_lock:
        if video_id in state.evaluation_jobs:
            raise HTTPException(409, "Evaluation already running.")
        state.evaluation_jobs.add(video_id)
    try:
        return service.generate(video_id, state.settings, body.handedness if body else None)
    finally:
        with state.evaluation_lock:
            state.evaluation_jobs.remove(video_id)


@router.get(PATH, responses=ERRORS)
def get_evaluation(video_id: UUID, request: Request, handedness: Hand | None = None) -> Evaluation:
    """Read all findings and original sample references. Example query: ?handedness=right."""
    return service.read(video_id, request.app.state.settings, handedness)


@router.get(PATH + "/summary", responses=ERRORS)
def get_summary(video_id: UUID, request: Request, handedness: Hand | None = None) -> EvaluationSummary:
    """Return availability counts and evidence reliability bins."""
    return EvaluationSummary(**get_evaluation(video_id, request, handedness).model_dump())


@router.get(PATH + "/phases/{phase}", responses=ERRORS)
def get_phase(video_id: UUID, phase: Phase, request: Request,
              handedness: Hand | None = None) -> PhaseEvaluation:
    """Filter by phase, including shared rules. An absent interval has a null summary."""
    result = get_evaluation(video_id, request, handedness)
    return PhaseEvaluation(video_id=video_id, handedness=result.handedness, phase=phase,
                           summary=result.phase_summaries.get(phase),
                           results=[r for r in result.results if phase in r.phases])
