# CourtLab scope and limitations

Team 141 | SparkX 2026 | Submission 4

## Current implementation

The FastAPI backend includes API information, health checks, configurable CORS and a multipart upload route at `POST /api/v1/videos/upload`. Startup requires `python-multipart`.

Uploads require a non-empty file with an .mp4 extension (case-insensitive), the video/mp4 media type and an ftyp marker at byte offset four. This basic signature check cannot establish whether a file contains playable video. Full decoding and duration validation are planned for Commit 05.

The default limit is 50 MB (50 x 1024 x 1024 bytes). Set `MAX_VIDEO_SIZE_MB` to change it. The limit applies while copying the parsed upload. The multipart parser can spool data before this check, so public deployment also needs a request size limit.

Videos remain on local disk as UUID-named MP4 files in `backend/uploads/`. Relative `UPLOAD_DIR` values resolve from `backend/`. Keep custom storage outside publicly served folders and Git tracking. This storage is temporary in purpose, but successful uploads have no automatic expiry. Define retention and implement cleanup before public deployment.

## Planned MVP

CourtLab will analyse recorded videos of one player performing tennis forehands. The plan is to use a pretrained pose estimation model to measure body movement and apply rules to those measurements to generate technique feedback. Other strokes, multi-player analysis and live video are outside the MVP scope.

## Technical limitations

Automated analysis and technique feedback are pending. Recording conditions and pose estimation failures have yet to be evaluated. Accuracy has not been evaluated.

## Sample data

No sample footage is included in this milestone. Record the source, permission to use and intended purpose of any footage added later.

## Simulated integrations

No integrations are simulated in this milestone. Document any future simulations and explain how their behaviour differs from the intended integration.
