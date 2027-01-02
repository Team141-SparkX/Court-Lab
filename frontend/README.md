# CourtLab frontend

Start the [CourtLab backend](../backend/README.md), then run the frontend from the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://127.0.0.1:3000. The frontend uses http://127.0.0.1:8000 by default. For a different backend, set `VITE_API_ORIGIN` to its origin before starting Vite or building. Add the frontend origin to the backend's `FRONTEND_URL` setting if it differs from the default development origins.

Use **New analysis** to upload a single forehand MP4 and choose your hitting hand. The frontend checks the default 50 MB and 30 second limits. If the browser cannot read the duration, the server validates it during upload. For a new upload that successfully returns a video ID, the browser keeps the ID and hitting hand until the review opens or the pending upload is discarded. If waiting times out after three minutes, use **Retry analysis** to check the server status and resume.

In the forehand review, select a phase to seek, replay it or inspect a detected keyframe in the video. **Biomechanical measurements** shows the saved camera-view statistics and their coverage. **Detailed coaching feedback** shows the remaining observations, supporting evidence and limitations. Contact uses an estimated movement window. Keyframes use the recording's timestamps and the existing video player.

Session history and pending uploads use browser storage. Reopening or resuming a review requires the source recording and saved analysis to remain available on the same backend. The API returns the pose overlay and experimental pattern only when available. Reference similarity requires a value from the backend, which currently returns a null score for this workflow.

Run the focused tests and create a production bundle from `frontend`.

```powershell
npm.cmd test
npm.cmd run build
```

## Personalised coaching

Your personalised coaching groups strengths, possible improvements and neutral observations beside a practice focus and linked drills. Jump to the first supporting frame and expand Supporting measurement for technical evidence. Recording tips remain separate. Older responses use the original observation text. See the [API guide](../docs/submission-4/FRONTEND_API_GUIDE.md).
