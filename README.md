# CourtLab — SparkX '26 Submission 2

**Team:** Team 141  
**Project:** CourtLab  
**Round:** Submission 2 - UI/UX Prototype

## Project Overview

CourtLab is a proposed AI-powered tennis performance analysis platform designed to help tennis players and coaches review forehand technique using recorded videos, pose-based analysis and performance insights.

The prototype demonstrates a desktop-first user experience, focusing on usability, accessibility, clear performance feedback and error recovery.

## Figma Access

| Deliverable | Access |
|---|---|
| Interactive prototype | [Open Figma prototype](https://www.figma.com/proto/m1O6JKnoxvWlchAhd60daI/CourtLab-%E2%80%94-Performance-Analysis-MVP?node-id=0-1&p=f&t=DRLmTgToFkjGNWyw-0&scaling=min-zoom&content-scaling=fixed&page-id=0%3A1&starting-point-node-id=7%3A625&show-proto-sidebar=1&fuid=1463561650597041194) |
| Figma design | [View Figma design](https://www.figma.com/design/m1O6JKnoxvWlchAhd60daI/CourtLab-%E2%80%94-Performance-Analysis-MVP?node-id=0-1&t=VQGwGXk3QX0OqgdZ-1) |


## Core User Flow

1. Sign in or access the dashboard.
2. Start a new forehand analysis.
3. Upload and review a recording.
4. Validate the recording and handle unsuitable input.
5. Run the simulated pose-based analysis.
6. Review performance scores, technique feedback and recommendations.
7. Return to the dashboard or review previous sessions.

## Prototype Scope

The interactive Figma prototype demonstrates the main user journey, forehand analysis phases, performance insights, session history, progress tracking, session comparison, biomechanics analysis, training recommendations and error recovery.

Video processing, authentication, performance measurements and data storage are simulated for this submission. The prototype does not represent a validated machine learning system.

## Usability Testing

Informal peer usability testing was conducted with university students. Formal validation with tennis players and coaches has not yet been conducted.

## AI Usage

AI-assisted tools were used to support prototype design, user flow development. Further details are included in the submission report.

## Repository Structure

```text
docs/submission-2/
├── README.md
├── SparkX26_S2_141.pdf
├── walkthrough/
└── prototype-export/
```

## Submission Information

Prepared for SparkX '26 by Team 141.

## Local Docker demo

With Docker Desktop in Linux mode and the five trusted local artifacts described in [Deployment](docs/submission-4/DEPLOYMENT.md), run from the repository root.

```powershell
docker info
docker build --platform linux/amd64 -t courtlab .
docker run --rm -p 127.0.0.1:8080:8000 courtlab
```

Open http://127.0.0.1:8080. Sessions are temporary. Keep the image private. Both [local Docker tests](docs/submission-4/DEPLOYMENT.md#constrained-docker-results) passed at 512 MiB and 0.5 CPU. The second reached the memory limit. Hosted Render performance remains unverified.
