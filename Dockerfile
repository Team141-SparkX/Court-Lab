FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG VITE_API_ORIGIN
RUN npm run build

# The trusted classifier checks platform.python_version(), including the patch.
FROM python:3.12.10-slim-bookworm
WORKDIR /srv/backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
    OPENCV_FOR_THREADS_NUM=1 OPENCV_FFMPEG_THREADS=1 MALLOC_ARENA_MAX=2 COURTLAB_ENCODER_THREADS=1 \
    APP_ENV=production FRONTEND_URL=https://courtlab.invalid RETENTION_SECONDS=3600 \
    ML_ENABLED=true ML_MODEL_PATH=/srv/ml/artifacts/models/forehand_classifier.joblib \
    POSE_MODEL_PATH=/srv/backend/models/pose_landmarker_lite.task
RUN apt-get update && apt-get install -y --no-install-recommends \
    libegl1 libgles2 libgl1 libglib2.0-0 libgomp1 libportaudio2 libsm6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 courtlab \
    && install -d -m 700 -o courtlab runtime
COPY backend/requirements-deploy.txt ./
RUN pip install --no-cache-dir --only-binary=:all: -r requirements-deploy.txt && pip check
COPY backend/models/pose_landmarker_lite.task models/
RUN echo "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a  models/pose_landmarker_lite.task" | sha256sum -c -
COPY ml/ /srv/ml/
COPY backend/app/ app/
COPY --from=ui /ui/dist/ static/
USER courtlab
RUN python -c "from app.main import app; from app.services.prediction_service import available; from app.computer_vision.overlay_encoder import find_encoder; find_encoder(); assert available(app.state.settings)[0].model_id == 'thetis-forehand-c3837a880299'"
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-access-log"]

