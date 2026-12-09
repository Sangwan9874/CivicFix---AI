import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.config import frontend_base_url, google_client_id, otp_resend_cooldown_seconds
from app.dependencies import AnyUser, CurrentUser, DbSession
from app.errors import ApiError
from app.models import OfficialProfile, User
from app.schemas.auth import (
    GoogleAuthIn,
    GoogleConfigOut,
    HomeLocationIn,
    LoginRequest,
    OfficialApplicationIn,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    PasswordChange,
    PasswordResetConfirmIn,
    ProfileUpdate,
    RegisterOtpRequest,
    RegisterRequest,
    TokenOut,
    UserOut,
)
from app.security import create_access_token, hash_password, verify_password
from app.services.google_oauth import (
    GoogleIdentity,
    build_google_authorize_url,
    create_google_oauth_state,
    exchange_google_code_for_id_token,
    is_google_oauth_configured,
    verify_google_id_token,
    verify_google_oauth_state,
)
from app.services.otp import check_otp_limits, issue_and_send_otp, verify_otp_code

router = APIRouter(prefix="/auth", tags=["auth"])

OFFICIAL_FIELDS = ("official_department", "official_job_title")


def check_official_fields(body: RegisterRequest) -> None:
    """Officials must send their department and job title; citizens must not."""
    details = []
    for field in OFFICIAL_FIELDS:
        value = getattr(body, field)
        if body.account_type == "official" and value is None:
            details.append({"field": field, "message": "Required for an official account."})
        elif body.account_type == "citizen" and value is not None:
            details.append({"field": field, "message": "Only for an official account."})
    if details:
        raise ApiError(422, "VALIDATION_ERROR", "The request contains invalid fields.", details)


def check_account_type(user: User, account_type: str) -> None:
    """The sign-in page's Citizen / Official choice must match the account.

    Only called after the password was checked, so it reveals nothing about
    other people's accounts. Admins sign in with "official".
    """
    if account_type == "official" and user.role == "citizen":
        raise ApiError(
            403, "WRONG_ACCOUNT_TYPE", "This is a citizen account. Choose Citizen to sign in."
        )
    if account_type == "citizen" and user.role != "citizen":
        kind = "an admin" if user.role == "admin" else "an official"
        raise ApiError(
            403, "WRONG_ACCOUNT_TYPE", f"This is {kind} account. Choose Official to sign in."
        )


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, db: DbSession):
    # Officials cannot self-register; they must be provisioned/approved by an admin.
    if body.account_type == "official" or body.official_department is not None or body.official_job_title is not None:
        raise ApiError(
            403,
            "OFFICIAL_SELF_SIGNUP_DISABLED",
            "Official accounts cannot be self-registered. Please contact an administrator.",
        )
    user = User(
        name=body.name,
        email=body.email,
        password_hash=hash_password(body.password),
        role="citizen",
        approval_status="approved",
        email_verified=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # The case-insensitive unique index decides; this also covers two
        # registrations with the same email arriving at the same moment.
        if "uq_users_email_lower" in str(exc.orig):
            raise ApiError(409, "EMAIL_TAKEN", "An account with this email already exists.")
        raise
    db.refresh(user)
    return user


@router.post("/register/request-otp", response_model=OtpRequestOut)
def register_request_otp(body: RegisterOtpRequest, db: DbSession):
    """Create or update an unverified citizen account and send a 6-digit email OTP."""
    normalized_email = body.email.strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if existing is not None and existing.email_verified:
        raise ApiError(409, "EMAIL_TAKEN", "An account with this email already exists.")

    if existing is None:
        user = User(
            name=body.name,
            email=normalized_email,
            password_hash=hash_password(body.password),
            role="citizen",
            approval_status="approved",
            email_verified=False,
        )
        db.add(user)
        db.flush()
    else:
        existing.name = body.name
        existing.password_hash = hash_password(body.password)
        existing.role = "citizen"
        existing.approval_status = "approved"
        db.flush()

    cooldown = issue_and_send_otp(db, email=normalized_email, purpose="register")
    return OtpRequestOut(
        message="A 6-digit verification code has been sent to your email.",
        cooldown_seconds=cooldown,
    )


@router.post("/register/verify-otp", response_model=TokenOut)
def register_verify_otp(body: OtpVerifyIn, db: DbSession):
    """Verify registration OTP, activate citizen account, and return an access token."""
    normalized_email = body.email.strip().lower()
    verify_otp_code(db, email=normalized_email, purpose="register", code=body.code)

    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is None:
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )

    user.email_verified = True
    db.commit()
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/login", response_model=TokenOut)
def login(body: LoginRequest, db: DbSession):
    ident = body.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == ident))
    if user is None and "@" not in ident:
        prof = db.scalar(select(OfficialProfile).where(func.lower(OfficialProfile.official_login_id) == ident))
        if prof is not None:
            user = db.get(User, prof.user_id)
    # One message for both cases, so the response doesn't reveal which emails exist.
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not password_ok:
        raise ApiError(401, "INVALID_CREDENTIALS", "The email or password is incorrect.")
    if not user.is_active:
        raise ApiError(
            403,
            "ACCOUNT_DEACTIVATED",
            "This account has been deactivated by an administrator.",
        )
    if not user.email_verified:
        raise ApiError(
            403,
            "EMAIL_NOT_VERIFIED",
            "Please verify your email address before signing in.",
        )
    if body.account_type is not None:
        check_account_type(user, body.account_type)
    # Pending and rejected officials get a token too, so they can see their
    # status; get_current_user keeps them out of everything else.
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/otp/request", response_model=OtpRequestOut)
def request_email_otp(body: OtpRequestIn, db: DbSession):
    """Send an OTP for login or password reset without enumerating accounts."""
    normalized_email = body.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))

    if user is not None and user.email_verified:
        cooldown = issue_and_send_otp(db, email=normalized_email, purpose=body.purpose)
    else:
        # Still enforce rate limits so missing-email probes cannot spam.
        check_otp_limits(db, email=normalized_email, purpose=body.purpose)
        cooldown = otp_resend_cooldown_seconds()

    return OtpRequestOut(
        message="If an account exists for this email, a 6-digit verification code has been sent.",
        cooldown_seconds=cooldown,
    )


@router.post("/otp/verify", response_model=TokenOut)
def verify_login_otp(body: OtpVerifyIn, db: DbSession):
    """Verify a login OTP and return an access token; role is determined from DB."""
    normalized_email = body.email.strip().lower()
    verify_otp_code(db, email=normalized_email, purpose="login", code=body.code)

    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is None or not user.email_verified:
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )
    if not user.is_active:
        raise ApiError(
            403,
            "ACCOUNT_DEACTIVATED",
            "This account has been deactivated by an administrator.",
        )

    db.commit()
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/password-reset/confirm", status_code=204)
def confirm_password_reset(body: PasswordResetConfirmIn, db: DbSession):
    """Reset password using a 6-digit email OTP."""
    normalized_email = body.email.strip().lower()
    verify_otp_code(db, email=normalized_email, purpose="reset", code=body.code)

    user = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
    if user is None:
        raise ApiError(
            400,
            "OTP_INVALID_OR_EXPIRED",
            "Verification code is invalid or has expired.",
        )

    user.password_hash = hash_password(body.new_password)
    user.email_verified = True
    user.must_change_password = False
    db.commit()
    return Response(status_code=204)


def _resolve_or_create_google_user(db: DbSession, identity: GoogleIdentity) -> User:
    """Resolve an existing user by google_sub/email or create a new citizen account."""
    user = db.scalar(
        select(User).where(
            (User.google_sub == identity.sub) | (func.lower(User.email) == identity.email)
        )
    )
    if user is None:
        user = User(
            name=identity.name,
            email=identity.email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="citizen",
            approval_status="approved",
            email_verified=True,
            google_sub=identity.sub,
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            # Handle concurrent Google sign-in race for the same email/sub.
            user = db.scalar(
                select(User).where(
                    (User.google_sub == identity.sub) | (func.lower(User.email) == identity.email)
                )
            )
            if user is None:
                raise ApiError(
                    409,
                    "GOOGLE_ACCOUNT_CONFLICT",
                    "An account conflict occurred during Google Sign-In. Please try again.",
                ) from exc
            return user
        db.refresh(user)
        return user

    if not user.is_active:
        raise ApiError(
            403,
            "ACCOUNT_DEACTIVATED",
            "This account has been deactivated by an administrator.",
        )
    if user.google_sub and user.google_sub != identity.sub:
        raise ApiError(
            409,
            "GOOGLE_ACCOUNT_MISMATCH",
            "This email is already linked to a different Google account.",
        )

    changed = False
    if not user.google_sub:
        user.google_sub = identity.sub
        changed = True
    if not user.email_verified:
        user.email_verified = True
        changed = True
    if changed:
        db.commit()
    return user


def _frontend_oauth_redirect(params: dict[str, str]) -> RedirectResponse:
    """Redirect back to the frontend /login page using a URL fragment (#)."""
    base = frontend_base_url()
    return RedirectResponse(url=f"{base}/login#{urlencode(params)}", status_code=302)


@router.get("/google/config", response_model=GoogleConfigOut)
def get_google_auth_config():
    """Return whether Google Sign-In is configured and its public OAuth Client ID."""
    cid = google_client_id()
    return GoogleConfigOut(
        enabled=bool(cid),
        oauth_enabled=is_google_oauth_configured(),
        client_id=cid or None,
    )


@router.get("/google/login")
def google_oauth_login():
    """Start Google OAuth 2.0 / OIDC authorization code flow."""
    state = create_google_oauth_state()
    authorize_url = build_google_authorize_url(state)
    return RedirectResponse(url=authorize_url, status_code=302)


@router.get("/google/callback")
def google_oauth_callback(
    db: DbSession,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    """Handle Google OAuth 2.0 callback, verify ID token, and redirect with CivicFix JWT."""
    if error:
        message = (
            "Google sign-in was cancelled."
            if error == "access_denied"
            else "Google sign-in failed. Please try again."
        )
        return _frontend_oauth_redirect({"google_error": message})

    try:
        verify_google_oauth_state(state)
        id_token = exchange_google_code_for_id_token(code or "")
        identity = verify_google_id_token(id_token)
        user = _resolve_or_create_google_user(db, identity)
    except ApiError as exc:
        return _frontend_oauth_redirect({"google_error": exc.message})

    token = create_access_token(user.id)
    return _frontend_oauth_redirect({"google_token": token})


@router.post("/google", response_model=TokenOut)
def google_sign_in(body: GoogleAuthIn, db: DbSession):
    """Authenticate with a verified Google ID token.

    Creates a citizen account for new users; preserves existing official/admin
    roles and approval requirements without elevating privileges by domain.
    """
    identity = verify_google_id_token(body.id_token)
    user = _resolve_or_create_google_user(db, identity)
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserOut)
def read_current_user(user: AnyUser):
    # Every account, so pending officials can see their status and admins their role.
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, user: AnyUser, db: DbSession):
    """Change your own name (api-contract.md section 3). Every account may."""
    user.name = body.name
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/password", status_code=204)
def change_password(body: PasswordChange, user: AnyUser, db: DbSession):
    """Change your own password. The current one is required."""
    # 400, not 401: a 401 would make the frontend sign the user out.
    if not verify_password(body.current_password, user.password_hash):
        raise ApiError(400, "CURRENT_PASSWORD_INCORRECT", "The current password is incorrect.")
    if verify_password(body.new_password, user.password_hash):
        raise ApiError(
            400, "PASSWORD_UNCHANGED", "The new password must be different from the current one."
        )
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.commit()
    # Older tokens keep working until they expire (api-contract.md section 3).
    return Response(status_code=204)


@router.put("/me/home-location", response_model=UserOut)
def set_home_location(body: HomeLocationIn, user: CurrentUser, db: DbSession):
    user.home_latitude = body.latitude
    user.home_longitude = body.longitude
    db.commit()
    db.refresh(user)
    return user


@router.delete("/me/home-location", response_model=UserOut)
def clear_home_location(user: CurrentUser, db: DbSession):
    user.home_latitude = None
    user.home_longitude = None
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/official-application", response_model=UserOut)
def update_official_application(body: OfficialApplicationIn, user: AnyUser, db: DbSession):
    """Change the details and send the application again (api-contract.md section 3)."""
    # AnyUser, because the pending and rejected officials who need this are
    # refused by CurrentUser. Everyone else is refused here.
    if user.role != "official":
        raise ApiError(403, "NOT_AN_OFFICIAL", "Only official accounts have an application.")
    if user.approval_status == "approved":
        raise ApiError(409, "ALREADY_APPROVED", "This official account is already approved.")

    user.official_department = body.official_department
    user.official_job_title = body.official_job_title
    user.approval_status = "pending"
    user.applied_at = func.now()
    # A fresh application: the old decision no longer applies.
    user.reviewed_at = None
    user.reviewed_by_user_id = None
    user.review_note = None
    db.commit()
    db.refresh(user)
    return user
