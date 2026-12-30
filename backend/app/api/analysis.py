from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import FileResponse

from app.schemas.analysis import Dashboard, Feedback, ModelStatus, Prediction, Progress, Results
from app.schemas.phase import PhaseRequest
from app.services import analysis_service as service, prediction_service

router = APIRouter(tags=["Forehand analysis"])
VIDEO = "/videos/{video_id}"


@router.post(VIDEO+"/analyze",status_code=202,responses={409:{"description":"Already running"},429:{"description":"Busy"}})
def analyze(video_id: UUID, body: PhaseRequest, request: Request, tasks: BackgroundTasks) -> Progress:
    """Queue one intended forehand. Poll status until terminal. Repeat to retry or change hand."""
    state = request.app.state
    item = service.queue(video_id,body.handedness,state)
    tasks.add_task(service.run,video_id,body.handedness,state)
    return item


@router.get(VIDEO+"/status")
def status(video_id: UUID, request: Request) -> Progress:
    """Milestone estimates. Completed, partial and insufficient_data all have results."""
    return service.status(video_id,request.app.state)


@router.get(VIDEO+"/results")
def results(video_id: UUID, request: Request) -> Results:
    """All rules, phase evidence, measurement statistics and feedback for the latest analysis."""
    return service.read(video_id,request.app.state)


@router.get(VIDEO+"/results/summary")
def summary(video_id: UUID, request: Request) -> Dashboard:
    """Dashboard with inline playback URLs and seekable observations."""
    return Dashboard(**results(video_id,request).model_dump())


@router.get(VIDEO+"/feedback")
def feedback(video_id: UUID, request: Request) -> Feedback:
    """Evidence-backed descriptions and optional practice ideas."""
    return results(video_id,request).feedback


@router.get(VIDEO+"/prediction")
def prediction(video_id: UUID, request: Request) -> Prediction:
    """Experimental movement group only. No probability or technique rating."""
    return results(video_id,request).classification


@router.get("/ml/status")
def model_status(request: Request) -> ModelStatus:
    """Check optional local classifier availability."""
    return prediction_service.available(request.app.state.settings)[0]


@router.get(VIDEO+"/original",response_class=FileResponse,
            responses={200:{"content":{"video/mp4":{}}},206:{"description":"Requested byte range"}})
def play_original(video_id: UUID, request: Request):
    """Original MP4 with browser range support."""
    return FileResponse(service.original(video_id,request.app.state.settings),media_type="video/mp4",
                        headers={"Cache-Control":"private, no-store"})
