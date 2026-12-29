# CourtLab AI usage

Team 141 | SparkX 2026 | Submission 4

The team used ChatGPT and OpenAI Codex to assist with requirements analysis, technology evaluation and architecture planning. The tools also helped prepare the project structure, configure Git ignore rules and check the local development environment.

AI assistance included generating configuration and documentation files and verifying the directory structure, Git exclusions and Python version. The team is responsible for reviewing and testing all AI-generated work before accepting it.

## Commit 02 - FastAPI and health endpoint

OpenAI Codex helped configure backend dependencies, initialise FastAPI, implement the root and health endpoints and write automated tests. Codex investigated blocked package downloads and installed FastAPI and HTTPX from local caches. All eight test functions passed when run directly with TestClient. The pytest run and live Uvicorn verification remained pending because those packages were unavailable.

The developer subsequently installed the remaining dependencies manually, verified that all eight tests passed under pytest and confirmed successful Uvicorn startup.

## Commit 03 - Centralised configuration and CORS

OpenAI Codex helped integrate Pydantic Settings, validate environment values and frontend origins, configure FastAPI CORS middleware and write configuration and browser preflight tests. Codex verified the eight existing tests before editing, investigated package installation failures and checked Python compilation. The updated suite could not start because network restrictions prevented installation of pydantic-settings.

After the developer manually installed pydantic-settings, Codex verified version 2.16.4 and updated the dependency pin. The dependency check found no conflicts. All 45 pytest cases passed, including the eight original tests. Pytest reported an AnyIO deprecation warning and a cache permission warning. Codex also started Uvicorn locally, checked the API and documentation routes, verified CORS responses and preflight behaviour for allowed and unauthorised origins, and shut down the test server.

The developer later encountered Windows temporary directory permission errors in three tests. Codex configured a separate workspace for each pytest run and a cache under `backend/.pytest-tmp/`. Codex verified the temporary path and cleanup on Windows and reran all 45 tests successfully. Only the AnyIO deprecation warning remained.

## Commit 04 - Video uploads

OpenAI Codex implemented the multipart upload route, Pydantic response model, filename and MP4 checks, configurable size limit and chunked UUID-based storage. Codex generated tests using synthetic bytes and temporary directories, including interrupted writes and filename collisions.

Initial verification was blocked by a missing multipart package. After the developer installed python-multipart, Codex verified and pinned version 0.0.37 in the existing environment. The dependency check passed. Codex fixed a Windows environment variable length error by assigning short pytest IDs to upload rejection cases. All 45 previous and 25 new tests passed with the real multipart parser. Starlette emitted one AnyIO deprecation warning.

Codex ran Uvicorn locally and checked the root, health, Swagger UI, ReDoc and Videos OpenAPI registration. Live multipart requests with synthetic bytes verified distinct UUID filenames, exact file contents, the configured size boundary, rejection cleanup and a storage error without path disclosure. Codex checked Git exclusions and shut down the server. Temporary test files were removed.
