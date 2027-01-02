# React integration guide

Start the [backend](../../backend/README.md) with one worker. API origin is http://127.0.0.1:8000. Swagger and OpenAPI are at /docs and /openapi.json. Development CORS allows http://127.0.0.1:3000, http://localhost:5173 and http://127.0.0.1:5173 plus FRONTEND_URL in the root .env. Use an origin without a path.

## Requests

All routes below start with /api/v1. V means /videos/{video_id}. Use the UUID from upload.

| Method | Route | Use |
|---|---|---|
| POST | /videos/upload | Multipart file, video/mp4. Default 50 MB and 30 seconds. Returns 201 |
| POST | V/analyze | JSON handedness left or right. Returns 202 |
| GET | V/status | Poll every 750 ms. Progress is an estimated milestone |
| GET | V/results/summary | Dashboard and playback URLs |
| GET | V/results | Summary plus keyframes, measurement statistics, rule evidence and timings |
| GET | V/feedback | All retained observations, withheld reasons and practice ideas |
| GET | V/prediction | Saved optional movement pattern |
| GET | /ml/status | disabled, model_unavailable or available |
| GET | V/original and V/overlay | Inline MP4 with range seeking. Overlay is silent |

For Swagger, expand upload, click Try it out, choose a single forehand MP4 and execute. Copy video_id into analyze, enter {"handedness":"right"} or left and execute. Poll status with the same ID. Fetch summary first, then details as needed. Open playback URLs relative to the API origin. The uploaded original retains its codec. Use H.264 MP4 for broad browser support.

Completed, partial and insufficient_data all have readable results. Keep partial evidence visible. For insufficient_data show recording advice. For failed, show message and allow a new analyze request. Uploaded means analysis has not started. A duplicate returns 409 with {"detail":"Analysis already running for this video."}. Resume polling. Retry 429 after a delay. Missing videos return 404, invalid UUIDs and hands return 422 with a detail array. Results before completion or after source changes return 409. Upload errors include 400, 413 and 415. Never display a null score as zero.

## Dashboard types and example

```ts
type Hand = "left" | "right"
type Terminal = "completed" | "partial" | "insufficient_data"
interface Progress {
  video_id: string
  handedness: Hand | null
  status: Terminal | "failed" | "processing" | "queued" | "uploaded"
  current_stage: string
  message: string
  progress: number
}
interface Boundary { frame_index: number; timestamp_ms: number }
type Phase = "preparation" | "backswing" | "forward_swing" | "estimated_contact" | "follow_through" | "recovery"
interface Interval {
  name: Phase | "unclassified"; start: Boundary; end: Boundary
  duration_ms: number; reliability: number; reason: string
}
interface Observation {
  cue?: {
    classification: 'strength' | 'improvement' | 'observation'
    title: string; noticed: string; why: string; action: string; limitation: string
    drill_id: string; priority: number
  } | null
  id: string; category: string; title: string; observation: string; explanation: string
  phases: Phase[]; start: Boundary; end: Boundary; reliability: number
  metric: string; value: number; unit: string; warnings: string[]
}
interface Practice {
  id: string; name: string; purpose: string; steps: string[]; category: string; rules: string[]
}
interface Highlights {
  primary_observations: Observation[]
  practice_suggestions: Practice[]
  recording_improvements: string[]
}
interface Feedback extends Highlights { observations: Observation[]; withheld: Record<string,string[]> }
interface Prediction {
  status: "disabled" | "model_unavailable" | "incompatible_input" | "insufficient_data" |
          "beginner_pattern" | "expert_pattern"
  experimental: true; model_id: string | null; message: string; warnings: string[]
}
interface Dashboard {
  video_id: string; handedness: Hand; status: Terminal
  video: { width: number; height: number; fps: number; duration_seconds: number
           frame_count: number; is_decodable: boolean; original_url: string; overlay_url: string | null }
  pose: { analysed_frames: number; detected_frames: number; coverage: number }
  phases: Interval[]; contact_window: Interval | null
  feedback: Highlights; classification: Prediction
  scoring: { status: string; overall_similarity: number | null }
  warnings: string[]; limitations: string[]
}

const originUrl = "http://127.0.0.1:8000"
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(originUrl + "/api/v1" + path, init)
  const data = await res.json()
  if (!res.ok) throw new Error(JSON.stringify(data.detail))
  return data
}
async function analyze(file: File, handedness: Hand, update: (p: Progress) => void) {
  const body = new FormData()
  body.append("file", file)
  const upload = await request<{video_id: string}>("/videos/upload", {method:"POST", body})
  const base = "/videos/" + upload.video_id
  let p = await request<Progress>(base + "/analyze", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({handedness})
  })
  update(p)
  while (p.status === "queued" || p.status === "processing") {
    await new Promise(resolve => setTimeout(resolve,750))
    p = await request<Progress>(base + "/status")
    update(p)
  }
  if (p.status === "failed") throw new Error(p.message)
  return request<Dashboard>(base + "/results/summary")
}
function replay(video: HTMLVideoElement, result: Dashboard, point: Boundary) {
  video.src = originUrl + (result.video.overlay_url ?? result.video.original_url)
  video.onloadedmetadata = () => { video.currentTime = point.timestamp_ms / 1000 }
}
```

Use observation.start or interval.start for seeking. Frame indices start at zero. Coverage and reliability are fractions. Show the experimental message only for supported patterns. A pattern is independent of coaching. Use the Results schema in Swagger for the extended evaluation and statistics. Per-frame arrays remain paged at V/measurements/frames and V/pose/landmarks.

## Personalised coaching

Summary, results and feedback retain their original fields. Use the parent observation ID, phases, start/end milliseconds, value, unit and reliability. Render cue text if present, otherwise use the original observation. Priority starts at 1. Match drill_id to practice_suggestions[].id and use the first purpose as focus. Keep recording_improvements separate.
