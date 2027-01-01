FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 NUMBA_NUM_THREADS=2 \
    VAULTIQ_RISK_MODEL_DIR=/models
WORKDIR /srv/risk_service
COPY risk_service/requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY contracts/schemas/ ../contracts/schemas/
COPY risk_service/feature_schema_v1.json ./
COPY risk_service/models/train_models.py ./models/
COPY risk_service/preprocessing/prepare_features.py ./preprocessing/
COPY risk_service/risk_engine/*.py risk_service/risk_engine/policy.json ./risk_engine/
COPY risk_service/explainability/*.py ./explainability/
COPY risk_service/risk_api/*.py ./risk_api/
USER 65532:65532
RUN python -c "from risk_api.main import app; from risk_engine.engine import validator; validator('request'); validator('response'); assert app"
EXPOSE 8001
CMD ["python", "-m", "uvicorn", "risk_api.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
