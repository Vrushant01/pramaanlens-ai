"""FastAPI application entrypoint for PramaanLens AI (Phase 9A Auth & RBAC)."""
from __future__ import annotations

import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app.config import get_settings
from app.database import count_users, fetch_session_row, init_db, list_registry_records_masked
from app.models.schemas import (
    AdminCreateUserRequest,
    AdminResetPasswordRequest,
    AdminUpdateRoleRequest,
    AdminUpdateStatusRequest,
    AuditEventItem,
    BootstrapAdminRequest,
    ChangePasswordRequest,
    CrossDocumentCompareRequest,
    CrossDocumentCompareResponse,
    DemoActionRequest,
    DemoSampleItem,
    DocumentTypeOverrideRequest,
    HumanReviewItem,
    HumanReviewRequest,
    LoginRequest,
    ScreeningSessionResponse,
    ScreeningSummaryItem,
    UserPublicItem,
)
from app.modules.audit.logger import (
    get_audit_events,
    verify_audit_and_evidence_integrity,
    verify_evidence_for_session,
)
from app.modules.auth.dependencies import (
    AuthenticatedUser,
    assert_case_access,
    assert_non_public_demo,
    get_current_user,
    get_optional_user,
    is_restricted_public_demo,
    require_roles,
)
from app.modules.auth.service import (
    ROLE_ADMIN,
    ROLE_OFFICER,
    ROLE_REVIEWER,
    admin_create_user,
    admin_list_users,
    admin_reset_user_password,
    admin_set_user_role,
    admin_set_user_status,
    bootstrap_accounts_from_env,
    bootstrap_first_admin,
    change_user_password,
    get_public_demo_autofill,
    login_user,
    logout_session,
)
from app.modules.cases.service import (
    compare_sessions_cross_document,
    delete_screening_case,
    generate_session_pdf_report,
    get_demo_sample_asset,
    get_evidence_content,
    get_evidence_file,
    get_forensics_heatmap_content,
    get_forensics_heatmap_file,
    get_screening_case,
    list_screening_cases,
    load_demo_library_pack,
    override_document_type,
    process_document_upload,
    read_upload_bounded,
    reset_demo_workspace,
    run_demo_sample,
    submit_human_review,
    validate_upload_bytes,
)
from app.modules.demo.library import list_demo_samples
from app.modules.face.challenge import create_challenge, evaluate_challenge_frames
from app.modules.face.verifier import verify_face_models_integrity
from app.modules.ocr.engine import ocr_engine_status
from app.modules.ocr.quality import decode_image_bgr


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings()
    init_db()
    bootstrap_accounts_from_env()
    yield


settings = get_settings()
app = FastAPI(
    title=f"{settings.APP_DISPLAY_NAME} — {settings.APP_SUBTITLE}",
    version=settings.APP_VERSION,
    description=f"{settings.APP_TAGLINE} Clean-room document intelligence, forensics, face comparison, synthetic registry, and auditable reporting.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/healthz", status_code=204)
def healthz():
    return Response(status_code=204)


@app.get("/api/health")
def health(current_user: AuthenticatedUser | None = Depends(get_optional_user)):
    s = get_settings()
    face_status = verify_face_models_integrity()
    # Strip internal SHA manifest paths for unauthenticated callers
    public_face = {
        "available": face_status["available"],
        "status": face_status["status"],
    }
    if current_user is not None:
        public_face = face_status

    return {
        "status": "ok",
        "brand_name": s.APP_DISPLAY_NAME,
        "subtitle": s.APP_SUBTITLE,
        "tagline": s.APP_TAGLINE,
        "app": f"{s.APP_DISPLAY_NAME} — {s.APP_SUBTITLE}",
        "version": s.APP_VERSION,
        "phase": "PramaanLens AI",
        "demo_mode": s.DEMO_MODE,
        "uploads_enabled": os.getenv("PRAMAAN_HOSTED_SPECIMEN_ONLY", "0").strip().lower() not in ("1", "true", "yes"),
        "storage_backend": s.STORAGE_BACKEND,
        "auth": {
            "bootstrap_required": (count_users() == 0 and not s.DEMO_MODE),
            "authenticated": current_user is not None,
        },
        "ocr": ocr_engine_status(),
        "face_models": public_face,
        "modules": {
            "ocr": "active",
            "document_classification": "active (heuristic_ocr_structure)",
            "document_validation": "active (icao_9303_and_indian_rules)",
            "image_forensics": "active (ela_orb_metadata_roi_transparent)",
            "qr_barcode_analysis": "active (opencv_qr_barcode)",
            "synthetic_registry": "active (local_fictional_keyed_hash)",
            "cross_document_consistency": "active (explicit_pair_comparison)",
            "pdf_reporting": "active (reportlab_masked_export)",
            "demo_sample_library": "active (6_fictional_scenarios)",
            "face_verification": "active (yunet_sface)" if face_status["available"] else f"degraded ({face_status['status']})",
            "live_capture_challenge": "experimental (webcam_movement)",
            "risk_assessment": "active (explainable_heuristic)",
            "case_management": "active",
            "audit_logging": "active (sha256_hash_chain)",
            "authentication_rbac": "active (argon2id_session_csrf)",
        },
    }


# --- Phase 9A Authentication & Bootstrap Endpoints ---


@app.get("/api/auth/bootstrap-status")
def auth_bootstrap_status(current_user: AuthenticatedUser | None = Depends(get_optional_user)):
    s = get_settings()
    empty_db = count_users() == 0
    return {
        "bootstrap_required": (empty_db and not s.DEMO_MODE and s.ALLOW_WEB_BOOTSTRAP),
        "web_bootstrap_enabled": s.ALLOW_WEB_BOOTSTRAP,
        "cli_bootstrap_required": (empty_db and not s.DEMO_MODE and not s.ALLOW_WEB_BOOTSTRAP),
        "demo_mode": s.DEMO_MODE,
        "user_count": count_users(),
        "authenticated": current_user is not None,
        "public_demo": get_public_demo_autofill() if not empty_db else {"enabled": False},
    }


@app.post("/api/auth/bootstrap", response_model=UserPublicItem, status_code=201)
def auth_bootstrap_admin(payload: BootstrapAdminRequest):
    return bootstrap_first_admin(payload.username, payload.full_name, payload.password, from_web=True)


@app.post("/api/auth/login")
def auth_login(payload: LoginRequest, request: Request):
    s = get_settings()
    client_ip = request.client.host if request.client else "127.0.0.1"
    user_agent = request.headers.get("User-Agent")
    result = login_user(
        username=payload.username,
        password=payload.password,
        ip_address=client_ip,
        user_agent=user_agent,
    )
    resp = JSONResponse(
        content={
            "user": result["user"],
            "csrf_token": result["csrf_token"],
            "expires_at": result["expires_at"],
        }
    )
    resp.set_cookie(
        key=s.SESSION_COOKIE_NAME,
        value=result["session_token"],
        httponly=True,
        samesite="lax",
        secure=s.COOKIE_SECURE,
        max_age=s.SESSION_TTL_SECONDS,
        path="/",
    )
    resp.set_cookie(
        key=s.CSRF_COOKIE_NAME,
        value=result["csrf_token"],
        httponly=False,
        samesite="lax",
        secure=s.COOKIE_SECURE,
        max_age=s.SESSION_TTL_SECONDS,
        path="/",
    )
    return resp


@app.post("/api/auth/logout")
def auth_logout(user: AuthenticatedUser = Depends(get_current_user)):
    s = get_settings()
    logout_session(session_token_hash=user.session_token_hash, username=user.username)
    resp = JSONResponse(content={"status": "logged_out"})
    resp.delete_cookie(s.SESSION_COOKIE_NAME, path="/")
    resp.delete_cookie(s.CSRF_COOKIE_NAME, path="/")
    return resp


@app.get("/api/auth/me", response_model=UserPublicItem)
def auth_me(user: AuthenticatedUser = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "is_demo": user.is_demo,
    }


@app.post("/api/auth/change-password")
def auth_change_password(payload: ChangePasswordRequest, user: AuthenticatedUser = Depends(get_current_user)):
    if is_restricted_public_demo(user):
        raise HTTPException(
            status_code=403,
            detail="Public demonstration account cannot modify credentials.",
        )
    change_user_password(
        user_id=user.id,
        username=user.username,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_session_hash=user.session_token_hash,
    )
    return {"status": "password_changed"}


# --- Administrator User Management Endpoints ---


@app.get("/api/admin/users", response_model=list[UserPublicItem])
def list_users_endpoint(admin: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN))):
    return admin_list_users(public_demo_only=is_restricted_public_demo(admin))


@app.post("/api/admin/users", response_model=UserPublicItem, status_code=201)
def create_user_endpoint(
    payload: AdminCreateUserRequest,
    admin: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(admin, "Demo Administrator cannot create or modify user accounts.")
    return admin_create_user(
        actor_username=admin.username,
        username=payload.username,
        full_name=payload.full_name,
        role=payload.role,
        password=payload.password,
        is_active=payload.is_active,
    )


@app.patch("/api/admin/users/{user_id}/status", response_model=UserPublicItem)
def update_user_status_endpoint(
    user_id: str,
    payload: AdminUpdateStatusRequest,
    admin: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(admin, "Demo Administrator cannot activate or deactivate user accounts.")
    return admin_set_user_status(
        actor_id=admin.id,
        actor_username=admin.username,
        target_user_id=user_id,
        is_active=payload.is_active,
    )


@app.patch("/api/admin/users/{user_id}/role", response_model=UserPublicItem)
def update_user_role_endpoint(
    user_id: str,
    payload: AdminUpdateRoleRequest,
    admin: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(admin, "Demo Administrator cannot reassign user roles.")
    return admin_set_user_role(
        actor_id=admin.id,
        actor_username=admin.username,
        target_user_id=user_id,
        role=payload.role,
    )


@app.post("/api/admin/users/{user_id}/reset-password")
def reset_user_password_endpoint(
    user_id: str,
    payload: AdminResetPasswordRequest,
    admin: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(admin, "Demo Administrator cannot reset account passwords.")
    return admin_reset_user_password(
        actor_username=admin.username,
        target_user_id=user_id,
        temporary_password=payload.temporary_password,
    )


# --- Protected Screening & Forensic Endpoints ---


@app.post("/api/screenings", response_model=ScreeningSessionResponse, status_code=201)
async def create_screening(
    document: UploadFile = File(...),
    doc_category_hint: str = Form("auto"),
    comparison_face: UploadFile | None = File(None),
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    assert_non_public_demo(user, "Public demonstration accounts cannot submit new document uploads.")
    return await process_document_upload(
        document,
        doc_category_hint=doc_category_hint,
        comparison_face=comparison_face,
        current_user=user,
    )


@app.patch("/api/screenings/{session_id}/document-type", response_model=ScreeningSessionResponse)
def patch_document_type(
    session_id: str,
    payload: DocumentTypeOverrideRequest,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    return override_document_type(session_id, payload.document_type, current_user=user)


@app.post("/api/screenings/{session_id}/review", response_model=HumanReviewItem, status_code=201)
def create_review(
    session_id: str,
    payload: HumanReviewRequest,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_REVIEWER)),
):
    return submit_human_review(
        session_id,
        payload.reviewer,
        payload.decision,
        payload.notes,
        current_user=user,
    )


@app.delete("/api/screenings/{session_id}")
def remove_screening(
    session_id: str,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    return delete_screening_case(session_id, current_user=user)


@app.get("/api/screenings", response_model=list[ScreeningSummaryItem])
def list_screenings(
    limit: int = Query(25, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
):
    return list_screening_cases(limit=limit, current_user=user)


@app.get("/api/screenings/{session_id}", response_model=ScreeningSessionResponse)
def get_screening(session_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    return get_screening_case(session_id, current_user=user)


@app.get("/api/screenings/{session_id}/image")
def get_screening_image(session_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    content, media_type = get_evidence_content(session_id, current_user=user)
    if isinstance(content, Path):
        return FileResponse(content, media_type=media_type)
    return Response(content=content, media_type=media_type)


@app.get("/api/screenings/{session_id}/forensics-heatmap")
def get_screening_heatmap(session_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    content = get_forensics_heatmap_content(session_id, current_user=user)
    if isinstance(content, Path):
        return FileResponse(content, media_type="image/png")
    return Response(content=content, media_type="image/png")


@app.get("/api/screenings/{session_id}/verify-evidence")
def verify_session_evidence(session_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    if not session_id or "/" in session_id or "\\" in session_id or ".." in session_id:
        raise HTTPException(status_code=400, detail="Invalid session_id format.")
    bundle = fetch_session_row(session_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Session not found")
    assert_case_access(bundle, user, action="read")
    return verify_evidence_for_session(session_id)


@app.get("/api/screenings/{session_id}/report.pdf")
def download_screening_pdf(
    session_id: str,
    redacted: bool = Query(True),
    user: AuthenticatedUser = Depends(get_current_user),
):
    pdf_bytes = generate_session_pdf_report(session_id, redacted=redacted, current_user=user)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pramaanlens_report_{session_id}.pdf"'},
    )


@app.get("/api/registry/records")
def list_synthetic_registry_records(_user: AuthenticatedUser = Depends(get_current_user)):
    return {
        "disclaimer": "DEMONSTRATION ONLY — Fictional local synthetic records indexed via keyed SHA-256 hashes.",
        "records": list_registry_records_masked(),
    }


@app.post("/api/cross-document/compare", response_model=CrossDocumentCompareResponse)
def cross_document_compare(
    payload: CrossDocumentCompareRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    return compare_sessions_cross_document(
        payload.session_a_id,
        payload.session_b_id,
        current_user=user,
    )


@app.get("/api/demo/samples", response_model=list[DemoSampleItem])
def get_demo_samples(
    include_extended: bool = Query(False),
    _user: AuthenticatedUser = Depends(get_current_user),
):
    return list_demo_samples(include_extended=include_extended)


@app.get("/api/demo/samples/{sample_id}/image")
def get_demo_sample_image(
    sample_id: str,
    asset: str = Query("document"),
    _user: AuthenticatedUser = Depends(get_current_user),
):
    path, media_type = get_demo_sample_asset(sample_id, asset=asset)
    return FileResponse(path, media_type=media_type)


@app.post("/api/demo/samples/{sample_id}/run", response_model=ScreeningSessionResponse, status_code=201)
def trigger_demo_sample(
    sample_id: str,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    assert_non_public_demo(user, "Public demonstration accounts cannot mutate seeded showcase cases.")
    return run_demo_sample(sample_id, current_user=user)


@app.post("/api/demo/load-all", response_model=list[ScreeningSessionResponse])
def trigger_demo_load_all(
    payload: DemoActionRequest | None = None,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(user, "Demo Administrator cannot reload or modify seeded showcase cases.")
    return load_demo_library_pack(confirm=bool(payload and payload.confirm), current_user=user)


@app.post("/api/demo/reset")
def trigger_demo_reset(
    payload: DemoActionRequest | None = None,
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN)),
):
    assert_non_public_demo(user, "Demo Administrator cannot reset the shared showcase database.")
    return reset_demo_workspace(confirm=bool(payload and payload.confirm), current_user=user)


@app.get("/api/audit-events", response_model=list[AuditEventItem])
def list_audit(
    session_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user),
):
    if session_id:
        bundle = fetch_session_row(session_id)
        if bundle:
            assert_case_access(bundle, user, action="read")
    public_demo = is_restricted_public_demo(user)
    owner_filter = None if public_demo else (user.id if user.role == ROLE_OFFICER else None)
    return get_audit_events(
        session_id=session_id,
        limit=limit,
        owner_user_id=owner_filter,
        public_demo_only=public_demo,
    )


@app.get("/api/audit-events/verify")
def verify_audit_chain(
    check_evidence: bool = Query(True),
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_REVIEWER)),
):
    return verify_audit_and_evidence_integrity(
        check_evidence=check_evidence,
        public_demo_only=is_restricted_public_demo(user),
    )


@app.post("/api/face/challenge")
def start_face_challenge(
    timeout_seconds: int = Query(20, ge=5, le=60),
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    assert_non_public_demo(user, "Public demonstration accounts cannot create face-capture challenges.")
    return create_challenge(timeout_seconds=timeout_seconds)


@app.post("/api/face/challenge/evaluate")
async def check_face_challenge(
    challenge_id: str = Form(...),
    cancelled: bool = Form(False),
    baseline_frame: UploadFile | None = File(None),
    challenge_frame: UploadFile | None = File(None),
    user: AuthenticatedUser = Depends(require_roles(ROLE_ADMIN, ROLE_OFFICER)),
):
    assert_non_public_demo(user, "Public demonstration accounts cannot evaluate face-capture challenges.")
    base_bgr = None
    chal_bgr = None
    if not cancelled:
        if baseline_frame is not None:
            raw_b = await read_upload_bounded(baseline_frame, field_label="baseline_frame")
            if raw_b:
                validate_upload_bytes(
                    raw_b,
                    Path(baseline_frame.filename or "baseline.jpg").name,
                    field_label="baseline_frame",
                )
                base_bgr = decode_image_bgr(raw_b)
        if challenge_frame is not None:
            raw_c = await read_upload_bounded(challenge_frame, field_label="challenge_frame")
            if raw_c:
                validate_upload_bytes(
                    raw_c,
                    Path(challenge_frame.filename or "challenge.jpg").name,
                    field_label="challenge_frame",
                )
                chal_bgr = decode_image_bgr(raw_c)
    return evaluate_challenge_frames(challenge_id, base_bgr, chal_bgr, cancelled=cancelled)
