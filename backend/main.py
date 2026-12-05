"""FastAPI entrypoint for the AI-Assisted Disaster Recovery Console."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from config import (
    AWS_ACCESS_KEY_ID,
    AWS_DEFAULT_REGION,
    AWS_ENDPOINT_URL,
    AWS_SECRET_ACCESS_KEY,
)
from dr_service import (
    DisasterRecoveryService,
    NoBackupAvailableError,
    ServiceUnavailableError,
)
from s3_client import LoggedS3Client

s3_client = LoggedS3Client(
    endpoint_url=AWS_ENDPOINT_URL,
    access_key=AWS_ACCESS_KEY_ID,
    secret_key=AWS_SECRET_ACCESS_KEY,
    region_name=AWS_DEFAULT_REGION,
)
dr_service = DisasterRecoveryService(s3=s3_client)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize required Floci S3 buckets on server startup."""
    dr_service.initialize()
    yield


app = FastAPI(
    title="AI-Assisted Disaster Recovery Console",
    description="Local prototype demonstrating backup, simulated failure, and S3 restore via Floci.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow local React (Vite) dev server to call the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/records/generate")
def generate_records(count: int = Query(default=5, ge=1, le=500)):
    """Create N synthetic records in primary-records."""
    try:
        records = dr_service.generate_records(count)
        return {"created": len(records), "records": records}
    except ServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/records")
def list_records():
    """List records currently in primary-records (returns 503 if primary is FAILED)."""
    try:
        records = dr_service.list_primary_records()
        return {"count": len(records), "records": records}
    except ServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/backup/records")
def list_backup_records():
    """List records in the latest backup snapshot for the dashboard backup table."""
    return dr_service.list_latest_backup_records()


@app.post("/backup")
def take_backup():
    """Snapshot all primary records into backup-records with a manifest.json."""
    try:
        return dr_service.take_backup()
    except ServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/failure/simulate")
def simulate_failure():
    """SIMULATED FAILURE: mark primary FAILED and delete all objects in primary-records."""
    return dr_service.simulate_failure()


@app.post("/restore")
def restore():
    """Restore the latest snapshot into primary-records and report RTO and data loss."""
    try:
        return dr_service.restore()
    except NoBackupAvailableError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/status")
def get_status():
    """Return system state (HEALTHY, FAILED, RESTORING), counts, and last recovery report."""
    return dr_service.get_status()


@app.get("/logs")
def get_logs():
    """Return chronological audit log of every local AWS S3 API call."""
    logs = s3_client.get_logs()
    return {"count": len(logs), "logs": logs}


@app.post("/reset")
def reset_state():
    """Reset buckets and state for clean automated test runs or demo restarts."""
    return dr_service.reset_for_testing()
