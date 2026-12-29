# CourtLab scope and limitations

Team 141 | SparkX 2026 | Submission 4

## Current implementation

The FastAPI backend includes API information, health checks, configurable CORS and a multipart upload route at `POST /api/v1/videos/upload`. Startup requires `python-multipart`.

Uploads require a non-empty file with an .mp4 extension (case-insensitive), the video/mp4 media type and an ftyp marker at byte offset four. OpenCV must open the file, decode its first frame and report valid dimensions, frame count and FPS. Codec support depends on the installed OpenCV build. Later frames may still be corrupt. GET `/api/v1/videos/{video_id}/metadata` repeats these checks on the stored file.

The duration limit defaults to 30 seconds (`MAX_VIDEO_DURATION_SECONDS`). CourtLab compares the unrounded estimate (frame count divided by FPS) with the limit and accepts equality. The internal frame iterator yields zero-based frame indices, estimated milliseconds (index times 1000 divided by FPS) and BGR arrays. Both duration and timestamps can be inaccurate for variable-frame-rate recordings. A failed frame read ends iteration, so reaching the end of the iterator does not prove complete video integrity.

The default limit is 50 MB (50 x 1024 x 1024 bytes). Set `MAX_VIDEO_SIZE_MB` to change it. The limit applies while copying the parsed upload. The multipart parser can spool data before this check, so public deployment also needs a request size limit.

Videos remain on local disk as UUID-named MP4 files in `backend/uploads/`. Relative `UPLOAD_DIR` values resolve from `backend/`. Keep custom storage outside publicly served folders and Git tracking. This storage is temporary in purpose, but successful uploads have no automatic expiry. Define retention and implement cleanup before public deployment.

## Planned MVP

CourtLab will analyse recorded videos of one player performing tennis forehands. The plan is to use a pretrained pose estimation model to measure body movement and apply rules to those measurements to generate technique feedback. Other strokes, multi-player analysis and live video are outside the MVP scope.

## Technical limitations

MediaPipe integration, automated tennis analysis and technique feedback are pending. Recording conditions and pose estimation failures have yet to be evaluated. Accuracy has not been evaluated.

## Sample data

No sample footage is included in this milestone. Record the source, permission to use and intended purpose of any footage added later.

## Simulated integrations

No integrations are simulated in this milestone. Document any future simulations and explain how their behaviour differs from the intended integration.
