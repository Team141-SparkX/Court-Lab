from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app.computer_vision.technique_scoring import registry
from app.schemas.phase import Hand
from app.schemas.reference_profile import ProfileID, PublicProfile
from app.schemas.scoring import Registry, ScoreRequest, ScoreResult, Summary
from app.services import reference_profile_service as profiles, scoring_service as service

router = APIRouter(tags=["Reference Similarity Score"], responses={
    404: {"description": "Missing profile, analysis or score"},
    409: {"description": "Stale input, active generation or conflicting reference catalog"},
    500: {"description": "Invalid stored data or storage failure"},
})
PATH = "/videos/{video_id}/scores"


@router.get("/reference-profiles")
def reference_profiles(request: Request) -> list[PublicProfile]:
    """List installed real reference profiles. An empty catalog is valid."""
    return [p.public() for p, _ in profiles.discover(request.app.state.settings).values()]


@router.get("/reference-profiles/{profile_id}")
def reference_profile(profile_id: ProfileID, request: Request) -> PublicProfile:
    """Get public compatibility metadata without private provenance."""
    return profiles.lookup(request.app.state.settings, profile_id)[0].public()


@router.get("/scoring/rules")
def scoring_rules(request: Request) -> Registry:
    """Inspect provisional category weights, comparison rules and exclusions."""
    return Registry(version=registry.VERSION, policy=request.app.state.settings.scoring_policy,
                    normalisation=registry.NORMALISATION, measurement_algorithm=registry.MEASUREMENT,
                    rules=registry.RULES)


@router.post(PATH)
def generate_score(video_id: UUID, request: Request, body: ScoreRequest | None = None) -> ScoreResult:
    """Compare saved observations using declared recording conditions. Omit profile for reference_required."""
    state = request.app.state
    with state.scoring_lock:
        if video_id in state.scoring_jobs:
            raise HTTPException(409, "Scoring already in progress.")
        state.scoring_jobs.add(video_id)
    try:
        return service.generate(video_id, state.settings, body or ScoreRequest())
    finally:
        with state.scoring_lock:
            state.scoring_jobs.remove(video_id)


@router.get(PATH)
def get_score(video_id: UUID, request: Request, reference_profile_id: ProfileID | None = None,
              handedness: Hand | None = None) -> ScoreResult:
    """Retrieve a saved comparison for the specified profile and hand."""
    return service.read(video_id, request.app.state.settings, handedness, reference_profile_id)


@router.get(PATH + "/summary")
def score_summary(video_id: UUID, request: Request, reference_profile_id: ProfileID | None = None,
                  handedness: Hand | None = None) -> Summary:
    """Return category availability, coverage and overall results without frame lists."""
    return get_score(video_id, request, reference_profile_id, handedness).summary()
