# CourtLab frontend

Start the [CourtLab backend](../backend/README.md), then run the frontend from the repository root.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open http://127.0.0.1:5173. The frontend uses http://127.0.0.1:8000 by default. For a different backend, set `VITE_API_ORIGIN` to its origin before starting Vite or building. Add the frontend origin to the backend's `FRONTEND_URL` setting if it differs from the default development origins.

Use **New analysis** to upload a single forehand as an MP4 and choose your hitting hand. In the review, select a stroke phase or a technique observation to jump to that point in the recording. Session history is saved in the browser. Reopening a review requires the source recording and analysis to still be available on the same backend.

Run `npm.cmd run build` from `frontend` to create a production bundle in `dist`.
