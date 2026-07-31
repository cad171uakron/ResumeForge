from __future__ import annotations

import re
from contextlib import asynccontextmanager
from io import BytesIO
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.formparsers import MultiPartParser

from .config import settings
from .database import Base, database_is_ready, engine, get_db
from .docx_export import generate_resume_docx
from .docx_security import (
    DOCX_MEDIA_TYPE,
    UploadTooLargeError,
    validate_docx_package,
)
from .errors import install_exception_handlers
from .experience_bank import (
    build_evidence_records,
    load_evidence_records,
    load_resume,
    persist_resume_and_bank,
)
from .job_analyzer import analyze_job
from .matching import generate_matches
from .middleware import (
    AllowedHostMiddleware,
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    RequestContextMiddleware,
    StructuredCORSMiddleware,
)
from .observability import configure_logging
from .resume_parser import parse_resume_docx
from .rewriting import (
    apply_approved_rewrites,
    approved_rewrites,
    generate_rewrites,
    validate_rewrites,
)
from .schemas import (
    EvidenceRecord,
    JobAnalyzeRequest,
    JobAnalyzeResponse,
    MatchesGenerateRequest,
    MatchesGenerateResponse,
    ParsedResume,
    ResumeExportRequest,
    ResumeParseResponse,
    RewritesGenerateRequest,
    RewritesGenerateResponse,
    RewritesValidateRequest,
    RewritesValidateResponse,
)
from .temporary_files import (
    StagedUpload,
    cleanup_abandoned_uploads,
    delete_staged_upload,
    stage_docx_upload,
)


logger = configure_logging(settings.log_level)

# Prevent Starlette from first creating an uncontrolled spool file. The route
# streams the bounded UploadFile into ResumeForge's randomized temporary area
# and guarantees deletion after parsing.
if not hasattr(MultiPartParser, "spool_max_size"):
    raise RuntimeError(
        "The installed Starlette version cannot enforce bounded uploads."
    )
MultiPartParser.spool_max_size = settings.max_request_bytes


def _cleanup_expired_uploads(event: str) -> None:
    try:
        removed = cleanup_abandoned_uploads(
            ttl_minutes=settings.temp_file_ttl_minutes
        )
    except OSError:
        logger.warning(
            "Temporary upload cleanup could not complete.",
            extra={
                "event": f"{event}_failed",
                "error_category": "temporary_file_error",
            },
        )
        return
    logger.info(
        "Temporary upload cleanup completed.",
        extra={"event": event, "files_removed": removed},
    )


@asynccontextmanager
async def lifespan(application: FastAPI):
    if settings.environment != "production":
        Base.metadata.create_all(bind=engine)
    _cleanup_expired_uploads("temporary_upload_startup_cleanup")
    logger.info(
        "ResumeForge API started.",
        extra={
            "event": "application_start",
            "environment": settings.environment,
            "version": settings.app_version,
            "database_backend": engine.dialect.name,
        },
    )
    try:
        yield
    finally:
        _cleanup_expired_uploads("temporary_upload_shutdown_cleanup")
        engine.dispose()
        logger.info(
            "ResumeForge API stopped.",
            extra={"event": "application_stop"},
        )

app = FastAPI(
    title="ResumeForge API",
    version=settings.app_version,
    description="Deterministic, evidence-grounded resume tailoring.",
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

install_exception_handlers(app, logger)

# Middleware is added from innermost to outermost. Request context remains
# outermost so rejected requests and error responses still receive an ID and
# structured request log.
app.add_middleware(
    AllowedHostMiddleware,
    allowed_hosts=settings.allowed_hosts,
)
app.add_middleware(
    BodySizeLimitMiddleware,
    max_bytes=settings.max_request_bytes,
)
app.add_middleware(
    RateLimitMiddleware,
    requests=settings.rate_limit_requests,
    window_seconds=settings.rate_limit_window_seconds,
    max_clients=settings.rate_limit_max_clients,
)
app.add_middleware(
    StructuredCORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Content-Type", "X-Request-ID"],
    expose_headers=[
        "Content-Disposition",
        "Retry-After",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-Request-ID",
    ],
)
app.add_middleware(
    RequestContextMiddleware,
    logger=logger,
    hsts_enabled=settings.environment == "production",
)


def _resolve_resume(
    db: Session,
    *,
    supplied: ParsedResume | None,
    resume_id: str | None,
) -> ParsedResume:
    if resume_id:
        if supplied is not None and supplied.id != resume_id:
            raise HTTPException(
                status_code=422,
                detail="resume_id does not match the supplied resume.id.",
            )
        stored = load_resume(db, resume_id)
        if stored is None:
            raise HTTPException(status_code=404, detail="Resume not found.")
        return stored
    if supplied is not None:
        return supplied
    raise HTTPException(status_code=422, detail="A resume source is required.")


def _resolve_evidence(
    db: Session,
    *,
    supplied: list[EvidenceRecord] | None,
    resume_id: str | None,
    experience_bank_id: str | None,
    resume: ParsedResume | None,
) -> list[EvidenceRecord]:
    if experience_bank_id or resume_id:
        stored = load_evidence_records(
            db,
            resume_id=resume_id,
            experience_bank_id=experience_bank_id,
        )
        if stored:
            expected_resume_id = resume_id or (resume.id if resume else None)
            if expected_resume_id and any(
                record.resume_id != expected_resume_id for record in stored
            ):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "The experience bank does not belong to the supplied resume."
                    ),
                )
            return stored
        if experience_bank_id:
            raise HTTPException(status_code=404, detail="Experience bank not found.")
        if resume_id:
            raise HTTPException(status_code=404, detail="Resume evidence not found.")
    if resume is not None:
        _, generated = build_evidence_records(resume)
        return generated
    if supplied is not None:
        return supplied
    raise HTTPException(status_code=422, detail="An evidence source is required.")


@app.get("/health/live", summary="Check process liveness")
def liveness_check() -> dict[str, str]:
    return {
        "status": "ok",
        "version": settings.app_version,
    }


@app.get(
    "/health/ready",
    summary="Check application and database readiness",
)
@app.get("/api/health", include_in_schema=False)
def readiness_check(db: Session = Depends(get_db)) -> dict[str, str]:
    if not database_is_ready(db):
        logger.error(
            "Database readiness check failed.",
            extra={
                "event": "health_check_failed",
                "error_category": "database_unavailable",
            },
        )
        raise HTTPException(
            status_code=503,
            detail="Database readiness check failed.",
        )
    return {
        "status": "ok",
        "database": "ok",
        "version": settings.app_version,
    }


@app.post(
    "/api/resumes/parse",
    response_model=ResumeParseResponse,
    summary="Parse and persist a master DOCX resume",
)
async def parse_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ResumeParseResponse:
    filename = file.filename or "resume.docx"
    staged_upload: StagedUpload | None = None
    try:
        if not filename.casefold().endswith(".docx"):
            raise HTTPException(
                status_code=415,
                detail="ResumeForge accepts files with a .docx extension only.",
            )
        media_type = (file.content_type or "").split(";", 1)[0].strip().casefold()
        if media_type != DOCX_MEDIA_TYPE:
            raise HTTPException(
                status_code=415,
                detail=(
                    "ResumeForge accepts the official DOCX MIME type only: "
                    f"{DOCX_MEDIA_TYPE}."
                ),
            )
        _cleanup_expired_uploads("temporary_upload_request_cleanup")
        staged_upload = await stage_docx_upload(
            file,
            max_bytes=settings.max_upload_bytes,
        )
        content = staged_upload.path.read_bytes()
        validate_docx_package(content, settings)
        resume = parse_resume_docx(
            content,
            filename,
            max_bytes=settings.max_upload_bytes,
        )
        experience_bank_id, records = persist_resume_and_bank(db, resume)
    except UploadTooLargeError as exc:
        db.rollback()
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        if staged_upload is not None:
            try:
                delete_staged_upload(staged_upload.path)
            except OSError:
                logger.warning(
                    "Temporary upload deletion could not complete.",
                    extra={
                        "event": "temporary_upload_delete_failed",
                        "error_category": "temporary_file_error",
                    },
                )
        await file.close()
    return ResumeParseResponse(
        resume_id=resume.id,
        experience_bank_id=experience_bank_id,
        resume=resume,
        evidence_records=records,
    )


@app.post(
    "/api/jobs/analyze",
    response_model=JobAnalyzeResponse,
    summary="Extract a structured job analysis",
)
def analyze_job_description(request: JobAnalyzeRequest) -> JobAnalyzeResponse:
    return JobAnalyzeResponse(analysis=analyze_job(request))


@app.post(
    "/api/matches/generate",
    response_model=MatchesGenerateResponse,
    summary="Match job requirements to verified evidence",
)
def match_requirements(
    request: MatchesGenerateRequest,
    db: Session = Depends(get_db),
) -> MatchesGenerateResponse:
    evidence_records = _resolve_evidence(
        db,
        supplied=request.evidence_records,
        resume_id=request.resume_id,
        experience_bank_id=request.experience_bank_id,
        resume=request.resume,
    )
    return generate_matches(request.job_analysis, evidence_records)


@app.post(
    "/api/rewrites/generate",
    response_model=RewritesGenerateResponse,
    summary="Generate evidence-referenced proposed changes",
)
def propose_rewrites(
    request: RewritesGenerateRequest,
    db: Session = Depends(get_db),
) -> RewritesGenerateResponse:
    resume = _resolve_resume(
        db, supplied=request.resume, resume_id=request.resume_id
    )
    evidence_records = _resolve_evidence(
        db,
        supplied=request.evidence_records,
        resume_id=request.resume_id,
        experience_bank_id=request.experience_bank_id,
        resume=resume,
    )
    return generate_rewrites(
        resume, request.job_analysis, request.matches, evidence_records
    )


@app.post(
    "/api/rewrites/validate",
    response_model=RewritesValidateResponse,
    summary="Validate proposed factual claims against evidence",
)
def validate_proposed_rewrites(
    request: RewritesValidateRequest,
    db: Session = Depends(get_db),
) -> RewritesValidateResponse:
    resume = None
    if request.resume is not None or request.resume_id is not None:
        resume = _resolve_resume(
            db, supplied=request.resume, resume_id=request.resume_id
        )
    evidence_records = _resolve_evidence(
        db,
        supplied=request.evidence_records,
        resume_id=request.resume_id,
        experience_bank_id=request.experience_bank_id,
        resume=resume,
    )
    results, rewrites = validate_rewrites(request.rewrites, evidence_records)
    tailored_resume = (
        apply_approved_rewrites(resume, rewrites) if resume is not None else None
    )
    return RewritesValidateResponse(
        valid=all(result.valid for result in results),
        results=results,
        rewrites=rewrites,
        tailored_resume=tailored_resume,
    )


def _safe_export_filename(request: ResumeExportRequest, resume: ParsedResume) -> str:
    requested = request.filename
    if not requested:
        parts = [resume.contact_info.full_name or "Resume"]
        if request.job_analysis and request.job_analysis.job_title:
            parts.append(request.job_analysis.job_title)
        requested = "_".join(parts)
    requested = re.sub(r"[^A-Za-z0-9._ -]+", "", requested).strip(" .")
    requested = re.sub(r"\s+", "_", requested) or "Resume"
    stem = requested[:-5] if requested.casefold().endswith(".docx") else requested
    stem = stem[:175].rstrip(" ._") or "Resume"
    return f"{stem}.docx"


@app.post(
    "/api/resumes/export",
    summary="Generate an editable DOCX from approved structured changes",
    response_class=StreamingResponse,
)
def export_resume(
    request: ResumeExportRequest,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    resume = _resolve_resume(
        db, supplied=request.resume, resume_id=request.resume_id
    )
    known_ids = {rewrite.id for rewrite in request.rewrites}
    unknown_approvals = [
        rewrite_id
        for rewrite_id in request.approved_rewrite_ids
        if rewrite_id not in known_ids
    ]
    if unknown_approvals:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Approved rewrite IDs were not supplied in rewrites.",
                "rewrite_ids": unknown_approvals,
            },
        )

    selected = approved_rewrites(
        request.rewrites, request.approved_rewrite_ids
    )
    evidence_records = _resolve_evidence(
        db,
        supplied=None,
        resume_id=request.resume_id,
        experience_bank_id=None,
        resume=resume,
    )
    results, validated_selected = validate_rewrites(
        selected, evidence_records
    )
    invalid = [result for result in results if not result.valid]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "One or more approved changes contain unsupported claims.",
                "validation_errors": [
                    result.model_dump() for result in invalid
                ],
            },
        )

    tailored = apply_approved_rewrites(
        resume,
        validated_selected,
        [rewrite.id for rewrite in validated_selected],
    )
    content = generate_resume_docx(tailored)
    filename = _safe_export_filename(request, tailored)
    encoded_filename = quote(filename)
    return StreamingResponse(
        BytesIO(content),
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"; '
                f"filename*=UTF-8''{encoded_filename}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )
