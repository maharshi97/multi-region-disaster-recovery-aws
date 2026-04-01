"""FastAPI application for fintech transaction processing with multi-region DR support."""

import uuid
import time
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from decimal import Decimal

import structlog
import redis
from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import (
    Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
)
from sqlalchemy.orm import Session

from config import get_settings, Settings
from models import (
    Transaction, TransactionStatus, TransactionType, HealthRecord,
    get_engine, get_read_engine, get_session_factory, Base
)

logger = structlog.get_logger()

# ---------- Prometheus Metrics ----------
REQUEST_COUNT = Counter(
    "http_requests_total", "Total HTTP requests",
    ["method", "endpoint", "status", "region"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency",
    ["method", "endpoint", "region"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]
)
TRANSACTION_COUNT = Counter(
    "transactions_total", "Total transactions processed",
    ["type", "status", "region"]
)
TRANSACTION_AMOUNT = Histogram(
    "transaction_amount_dollars", "Transaction amounts",
    ["type", "region"],
    buckets=[10, 50, 100, 500, 1000, 5000, 10000, 50000, 100000]
)
ACTIVE_CONNECTIONS = Gauge(
    "active_db_connections", "Active database connections", ["region"]
)
REGION_HEALTH = Gauge(
    "region_health_status", "Region health status (1=healthy, 0=unhealthy)",
    ["region", "service"]
)
FAILOVER_COUNT = Counter(
    "failover_events_total", "Total failover events", ["from_region", "to_region"]
)

# ---------- Global state ----------
settings = get_settings()
engine = None
read_engine = None
session_factory = None
read_session_factory = None
redis_client = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and tear down application resources."""
    global engine, read_engine, session_factory, read_session_factory, redis_client

    logger.info("starting_application", region=settings.aws_region, env=settings.environment)

    engine = get_engine()
    Base.metadata.create_all(engine)
    session_factory = get_session_factory(engine)

    try:
        read_engine = get_read_engine()
        read_session_factory = get_session_factory(read_engine)
    except Exception:
        logger.warning("read_replica_unavailable", msg="Falling back to primary for reads")
        read_session_factory = session_factory

    try:
        redis_client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password or None,
            db=settings.redis_db,
            ssl=settings.redis_ssl,
            decode_responses=True,
            socket_connect_timeout=5,
        )
        redis_client.ping()
        logger.info("redis_connected")
    except Exception:
        logger.warning("redis_unavailable", msg="Cache disabled")
        redis_client = None

    REGION_HEALTH.labels(region=settings.aws_region, service="api").set(1)
    yield

    logger.info("shutting_down_application")
    if engine:
        engine.dispose()
    if read_engine and read_engine != engine:
        read_engine.dispose()


app = FastAPI(
    title="Fintech Transaction API",
    description="Multi-region disaster recovery fintech transaction processing API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Dependencies ----------
def get_db() -> Session:
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def get_read_db() -> Session:
    db = read_session_factory()
    try:
        yield db
    finally:
        db.close()


# ---------- Request / Response Models ----------
class TransactionCreate(BaseModel):
    transaction_type: TransactionType
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="USD", max_length=3)
    source_account: str = Field(max_length=64)
    destination_account: str = Field(max_length=64)
    description: str | None = None
    idempotency_key: str = Field(max_length=128)


class TransactionResponse(BaseModel):
    id: str
    reference_id: str
    transaction_type: str
    status: str
    amount: str
    currency: str
    source_account: str
    destination_account: str
    region: str
    created_at: str | None
    completed_at: str | None

    class Config:
        from_attributes = True


class HealthResponse(BaseModel):
    status: str
    region: str
    timestamp: str
    services: dict


# ---------- Middleware ----------
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start

    endpoint = request.url.path
    method = request.method
    region = settings.aws_region

    REQUEST_COUNT.labels(
        method=method, endpoint=endpoint,
        status=response.status_code, region=region
    ).inc()
    REQUEST_LATENCY.labels(
        method=method, endpoint=endpoint, region=region
    ).observe(duration)

    response.headers["X-Region"] = region
    response.headers["X-Request-Duration"] = f"{duration:.4f}"
    return response


# ---------- Health Endpoints ----------
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Comprehensive health check for Route53 health checker and load balancers."""
    services = {}
    overall_healthy = True

    # Check database
    try:
        db = session_factory()
        db.execute("SELECT 1")
        db.close()
        services["database"] = {"status": "healthy", "type": "aurora-global"}
        REGION_HEALTH.labels(region=settings.aws_region, service="database").set(1)
    except Exception as e:
        services["database"] = {"status": "unhealthy", "error": str(e)}
        REGION_HEALTH.labels(region=settings.aws_region, service="database").set(0)
        overall_healthy = False

    # Check Redis
    try:
        if redis_client:
            redis_client.ping()
            services["cache"] = {"status": "healthy", "type": "elasticache-global"}
            REGION_HEALTH.labels(region=settings.aws_region, service="cache").set(1)
        else:
            services["cache"] = {"status": "degraded", "msg": "cache disabled"}
    except Exception as e:
        services["cache"] = {"status": "unhealthy", "error": str(e)}
        REGION_HEALTH.labels(region=settings.aws_region, service="cache").set(0)

    status = "healthy" if overall_healthy else "unhealthy"
    status_code = 200 if overall_healthy else 503

    if not overall_healthy:
        raise HTTPException(status_code=503, detail={
            "status": status,
            "region": settings.aws_region,
            "services": services,
        })

    return HealthResponse(
        status=status,
        region=settings.aws_region,
        timestamp=datetime.now(timezone.utc).isoformat(),
        services=services,
    )


@app.get("/health/ready")
async def readiness_check():
    """Kubernetes readiness probe."""
    try:
        db = session_factory()
        db.execute("SELECT 1")
        db.close()
        return {"ready": True, "region": settings.aws_region}
    except Exception:
        raise HTTPException(status_code=503, detail="Database not ready")


@app.get("/health/live")
async def liveness_check():
    """Kubernetes liveness probe."""
    return {"alive": True, "region": settings.aws_region}


# ---------- Transaction Endpoints ----------
@app.post("/api/v1/transactions", response_model=TransactionResponse, status_code=201)
async def create_transaction(txn: TransactionCreate, db: Session = Depends(get_db)):
    """Create a new financial transaction with idempotency support."""
    # Check idempotency - return existing transaction if key matches
    if redis_client:
        cached = redis_client.get(f"idempotency:{txn.idempotency_key}")
        if cached:
            existing = db.query(Transaction).filter(
                Transaction.idempotency_key == txn.idempotency_key
            ).first()
            if existing:
                return _to_response(existing)

    # Check DB-level idempotency as fallback
    existing = db.query(Transaction).filter(
        Transaction.idempotency_key == txn.idempotency_key
    ).first()
    if existing:
        return _to_response(existing)

    reference_id = f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:12].upper()}"

    transaction = Transaction(
        reference_id=reference_id,
        transaction_type=txn.transaction_type,
        status=TransactionStatus.PROCESSING,
        amount=txn.amount,
        currency=txn.currency,
        source_account=txn.source_account,
        destination_account=txn.destination_account,
        description=txn.description,
        region=settings.aws_region,
        idempotency_key=txn.idempotency_key,
    )

    try:
        db.add(transaction)
        db.commit()
        db.refresh(transaction)

        # Simulate transaction processing
        transaction.status = TransactionStatus.COMPLETED
        transaction.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(transaction)

        # Cache idempotency key
        if redis_client:
            redis_client.setex(
                f"idempotency:{txn.idempotency_key}",
                3600,
                str(transaction.id),
            )

        TRANSACTION_COUNT.labels(
            type=txn.transaction_type.value,
            status="completed",
            region=settings.aws_region,
        ).inc()
        TRANSACTION_AMOUNT.labels(
            type=txn.transaction_type.value,
            region=settings.aws_region,
        ).observe(float(txn.amount))

        logger.info(
            "transaction_created",
            reference_id=reference_id,
            amount=str(txn.amount),
            region=settings.aws_region,
        )

        return _to_response(transaction)

    except Exception as e:
        db.rollback()
        TRANSACTION_COUNT.labels(
            type=txn.transaction_type.value,
            status="failed",
            region=settings.aws_region,
        ).inc()
        logger.error("transaction_failed", error=str(e), region=settings.aws_region)
        raise HTTPException(status_code=500, detail="Transaction processing failed")


@app.get("/api/v1/transactions/{reference_id}", response_model=TransactionResponse)
async def get_transaction(reference_id: str, db: Session = Depends(get_read_db)):
    """Retrieve a transaction by reference ID (read from replica)."""
    transaction = db.query(Transaction).filter(
        Transaction.reference_id == reference_id
    ).first()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return _to_response(transaction)


@app.get("/api/v1/transactions", response_model=list[TransactionResponse])
async def list_transactions(
    status: TransactionStatus | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_read_db),
):
    """List transactions with optional status filter (read from replica)."""
    query = db.query(Transaction).order_by(Transaction.created_at.desc())
    if status:
        query = query.filter(Transaction.status == status)
    transactions = query.offset(offset).limit(min(limit, 100)).all()
    return [_to_response(t) for t in transactions]


@app.get("/api/v1/transactions/region/{region}", response_model=list[TransactionResponse])
async def list_transactions_by_region(
    region: str,
    limit: int = 50,
    db: Session = Depends(get_read_db),
):
    """List transactions originated in a specific region."""
    transactions = (
        db.query(Transaction)
        .filter(Transaction.region == region)
        .order_by(Transaction.created_at.desc())
        .limit(min(limit, 100))
        .all()
    )
    return [_to_response(t) for t in transactions]


# ---------- Metrics ----------
@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ---------- Region Info ----------
@app.get("/api/v1/region")
async def get_region_info():
    """Return the current serving region and failover configuration."""
    return {
        "current_region": settings.aws_region,
        "primary_region": settings.aws_primary_region,
        "secondary_region": settings.aws_secondary_region,
        "tertiary_region": settings.aws_tertiary_region,
        "environment": settings.environment,
        "is_primary": settings.aws_region == settings.aws_primary_region,
    }


# ---------- Helpers ----------
def _to_response(txn: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=str(txn.id),
        reference_id=txn.reference_id,
        transaction_type=txn.transaction_type.value,
        status=txn.status.value,
        amount=str(txn.amount),
        currency=txn.currency,
        source_account=txn.source_account,
        destination_account=txn.destination_account,
        region=txn.region,
        created_at=txn.created_at.isoformat() if txn.created_at else None,
        completed_at=txn.completed_at.isoformat() if txn.completed_at else None,
    )
