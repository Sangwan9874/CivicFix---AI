"""Tests for the authentication upgrade: Email OTP, Google OAuth, automatic role detection, and admin seed."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import EmailOTP, User
from app.security import hash_password, verify_password
from app.services.admin_seed import ensure_initial_admin
from app.services.google_oauth import GoogleIdentity


def _email() -> str:
    return f"upgrade-{uuid.uuid4()}@example.com"


def test_register_otp_flow_creates_verified_citizen_only(client, db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.services.otp.send_otp_email",
        lambda *, recipient, code, purpose: sent.append((recipient, code, purpose)),
    )
    address = _email()

    req = client.post(
        "/api/v1/auth/register/request-otp",
        json={"name": "Priya Verma", "email": address, "password": "correct horse battery"},
    )
    assert req.status_code == 200
    assert req.json()["cooldown_seconds"] > 0
    assert len(sent) == 1
    assert sent[0][0] == address
    assert sent[0][2] == "register"
    code = sent[0][1]
    assert len(code) == 6 and code.isdigit()

    # OTP is never stored in plaintext.
    otp_row = db_session.scalar(select(EmailOTP).where(EmailOTP.email == address))
    assert otp_row is not None
    assert otp_row.code_hash != code

    # Unverified citizen cannot log in with password yet.
    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"email": address, "password": "correct horse battery"},
    )
    assert unverified_login.status_code == 403
    assert unverified_login.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"

    # Verify OTP activates the citizen account and returns a valid JWT.
    ver = client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": address, "code": code},
    )
    assert ver.status_code == 200
    token = ver.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "citizen"

    # Single-use: reusing the same OTP fails.
    reuse = client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": address, "code": code},
    )
    assert reuse.status_code == 400
    assert reuse.json()["error"]["code"] == "OTP_INVALID_OR_EXPIRED"

    # Duplicate registration is rejected.
    dup = client.post(
        "/api/v1/auth/register/request-otp",
        json={"name": "Priya Again", "email": address.upper(), "password": "correct horse battery"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_TAKEN"


def test_email_otp_login_detects_role_and_prevents_enumeration(client, db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.services.otp.send_otp_email",
        lambda *, recipient, code, purpose: sent.append((recipient, code, purpose)),
    )

    # Unknown email gets the exact same 200 response as a real email, without sending.
    unknown = client.post("/api/v1/auth/otp/request", json={"email": _email(), "purpose": "login"})
    assert unknown.status_code == 200
    assert len(sent) == 0

    # Create an approved official in DB.
    official_email = _email()
    official = User(
        name="Officer Rao",
        email=official_email,
        password_hash=hash_password("correct horse battery"),
        role="official",
        approval_status="approved",
        email_verified=True,
    )
    db_session.add(official)
    db_session.commit()

    known = client.post("/api/v1/auth/otp/request", json={"email": official_email, "purpose": "login"})
    assert known.status_code == 200
    assert known.json()["message"] == unknown.json()["message"]
    assert len(sent) == 1

    # Resend cooldown blocks immediate second request.
    too_soon = client.post("/api/v1/auth/otp/request", json={"email": official_email, "purpose": "login"})
    assert too_soon.status_code == 429
    assert too_soon.json()["error"]["code"] == "OTP_COOLDOWN"

    # Verify login OTP returns token for the official role automatically.
    ver = client.post("/api/v1/auth/otp/verify", json={"email": official_email, "code": sent[0][1]})
    assert ver.status_code == 200
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {ver.json()['access_token']}"},
    )
    assert me.json()["role"] == "official"


def test_otp_expiry_and_attempt_limit(client, db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.services.otp.send_otp_email",
        lambda *, recipient, code, purpose: sent.append((recipient, code, purpose)),
    )
    address = _email()
    db_session.add(
        User(
            name="Tester",
            email=address,
            password_hash=hash_password("correct horse battery"),
            role="citizen",
            approval_status="approved",
            email_verified=True,
        )
    )
    db_session.commit()

    client.post("/api/v1/auth/otp/request", json={"email": address, "purpose": "login"})
    real_code = sent[0][1]

    # Exhaust 5 incorrect attempts -> 6th attempt returns OTP_INVALID_OR_EXPIRED/429 and invalidates OTP.
    for _ in range(5):
        bad = client.post("/api/v1/auth/otp/verify", json={"email": address, "code": "000000"})
        assert bad.status_code == 400

    # Even the real code is now invalidated.
    exhausted = client.post("/api/v1/auth/otp/verify", json={"email": address, "code": real_code})
    assert exhausted.status_code == 400

    # Test expired OTP directly.
    monkeypatch.setenv("OTP_RESEND_COOLDOWN_SECONDS", "0")
    client.post("/api/v1/auth/otp/request", json={"email": address, "purpose": "reset"})
    otp_row = db_session.scalar(
        select(EmailOTP)
        .where(EmailOTP.email == address, EmailOTP.purpose == "reset", EmailOTP.used_at.is_(None))
    )
    otp_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    expired = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"email": address, "code": sent[1][1], "new_password": "new strong password 99"},
    )
    assert expired.status_code == 400
    assert expired.json()["error"]["code"] == "OTP_INVALID_OR_EXPIRED"


def test_google_oauth_creates_citizen_and_preserves_official_role(client, db_session, monkeypatch):
    citizen_email = _email()
    monkeypatch.setattr(
        "app.routers.auth.verify_google_id_token",
        lambda token: GoogleIdentity(sub=f"sub-{citizen_email}", email=citizen_email, name="Google Citizen"),
    )
    res = client.post("/api/v1/auth/google", json={"id_token": "valid.google.jwt.token"})
    assert res.status_code == 200
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {res.json()['access_token']}"},
    )
    assert me.json()["role"] == "citizen"
    assert me.json()["approval_status"] == "approved"

    # Existing pending official keeps official role & pending status on Google login.
    official_email = f"officer-{uuid.uuid4()}@gov.example.com"
    db_session.add(
        User(
            name="Pending Officer",
            email=official_email,
            password_hash=hash_password("correct horse battery"),
            role="official",
            approval_status="pending",
            email_verified=True,
        )
    )
    db_session.commit()

    monkeypatch.setattr(
        "app.routers.auth.verify_google_id_token",
        lambda token: GoogleIdentity(sub=f"sub-{official_email}", email=official_email, name="Pending Officer"),
    )
    off_res = client.post("/api/v1/auth/google", json={"id_token": "valid.google.jwt.token"})
    assert off_res.status_code == 200
    off_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {off_res.json()['access_token']}"},
    )
    assert off_me.json()["role"] == "official"
    assert off_me.json()["approval_status"] == "pending"


def test_admin_seed_provisioning_is_idempotent(db_session, monkeypatch):
    admin_email = _email()
    admin_password = "StrongAdminPassword123!"
    monkeypatch.setenv("ADMIN_EMAIL", admin_email)
    monkeypatch.setenv("ADMIN_PASSWORD", admin_password)
    monkeypatch.setenv("ADMIN_NAME", "Root Civic Admin")

    first = ensure_initial_admin(db_session)
    assert first is not None
    assert first.role == "admin"
    assert first.approval_status == "approved"
    assert first.email_verified is True
    assert verify_password(admin_password, first.password_hash)

    # Calling again does not duplicate or error.
    second = ensure_initial_admin(db_session)
    assert second is not None
    assert second.id == first.id
    all_admins = db_session.scalars(select(User).where(User.email == admin_email)).all()
    assert len(all_admins) == 1


def test_google_oauth_login_and_callback_flow(client, db_session, monkeypatch):
    import time
    from urllib.parse import parse_qs, urlparse

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/api/v1/auth/google/callback")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")

    cfg = client.get("/api/v1/auth/google/config")
    assert cfg.status_code == 200
    assert cfg.json()["enabled"] is True
    assert cfg.json()["oauth_enabled"] is True

    # Start OAuth login -> 302 to Google with signed state
    start = client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert start.status_code == 302
    loc = urlparse(start.headers["location"])
    assert loc.netloc == "accounts.google.com"
    qs = parse_qs(loc.query)
    assert qs["client_id"] == ["test-client-id.apps.googleusercontent.com"]
    assert qs["redirect_uri"] == ["http://127.0.0.1:8000/api/v1/auth/google/callback"]
    assert qs["response_type"] == ["code"]
    state = qs["state"][0]

    # Cancellation returns #google_error
    cancelled = client.get(
        "/api/v1/auth/google/callback",
        params={"error": "access_denied"},
        follow_redirects=False,
    )
    assert cancelled.status_code == 302
    assert "google_error=Google+sign-in+was+cancelled." in cancelled.headers["location"]

    # Invalid state returns #google_error
    bad_state = client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code", "state": "tampered"},
        follow_redirects=False,
    )
    assert bad_state.status_code == 302
    assert "google_error=" in bad_state.headers["location"]

    # Mock Google token exchange + tokeninfo verification for valid callback
    new_email = _email()

    class _FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    monkeypatch.setattr(
        "app.services.google_oauth.httpx.post",
        lambda *args, **kwargs: _FakeResp(200, {"id_token": "google.id.token"}),
    )
    monkeypatch.setattr(
        "app.services.google_oauth.httpx.get",
        lambda *args, **kwargs: _FakeResp(
            200,
            {
                "aud": "test-client-id.apps.googleusercontent.com",
                "iss": "https://accounts.google.com",
                "exp": str(int(time.time()) + 3600),
                "email_verified": "true",
                "sub": f"google-sub-{new_email}",
                "email": new_email,
                "name": "OAuth Citizen",
            },
        ),
    )

    cb = client.get(
        "/api/v1/auth/google/callback",
        params={"code": "valid-code", "state": state},
        follow_redirects=False,
    )
    assert cb.status_code == 302
    frag = parse_qs(urlparse(cb.headers["location"]).fragment)
    jwt_token = frag["google_token"][0]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == new_email
    assert me.json()["role"] == "citizen"


def test_google_id_token_rejects_expired_or_wrong_aud_or_iss(monkeypatch):
    import time
    from app.errors import ApiError
    from app.services.google_oauth import verify_google_id_token

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "expected-client.apps.googleusercontent.com")

    class _FakeResp:
        def __init__(self, payload):
            self.status_code = 200
            self._payload = payload

        def json(self):
            return self._payload

    # Expired token
    monkeypatch.setattr(
        "app.services.google_oauth.httpx.get",
        lambda *args, **kwargs: _FakeResp(
            {
                "aud": "expected-client.apps.googleusercontent.com",
                "iss": "https://accounts.google.com",
                "exp": str(int(time.time()) - 10),
                "email_verified": "true",
                "sub": "sub-1",
                "email": "user@example.com",
            }
        ),
    )
    with pytest.raises(ApiError) as exc_exp:
        verify_google_id_token("expired.token.value")
    assert exc_exp.value.code == "GOOGLE_TOKEN_EXPIRED"

    # Wrong audience
    monkeypatch.setattr(
        "app.services.google_oauth.httpx.get",
        lambda *args, **kwargs: _FakeResp(
            {
                "aud": "other-client.apps.googleusercontent.com",
                "iss": "https://accounts.google.com",
                "exp": str(int(time.time()) + 3600),
                "email_verified": "true",
                "sub": "sub-1",
                "email": "user@example.com",
            }
        ),
    )
    with pytest.raises(ApiError) as exc_aud:
        verify_google_id_token("wrong-aud.token.value")
    assert exc_aud.value.code == "GOOGLE_TOKEN_INVALID"

    # Wrong issuer
    monkeypatch.setattr(
        "app.services.google_oauth.httpx.get",
        lambda *args, **kwargs: _FakeResp(
            {
                "aud": "expected-client.apps.googleusercontent.com",
                "iss": "https://evil.example.com",
                "exp": str(int(time.time()) + 3600),
                "email_verified": "true",
                "sub": "sub-1",
                "email": "user@example.com",
            }
        ),
    )
    with pytest.raises(ApiError) as exc_iss:
        verify_google_id_token("wrong-iss.token.value")
    assert exc_iss.value.code == "GOOGLE_TOKEN_INVALID"


def test_google_oauth_approved_official_and_mismatch_handling(client, db_session, monkeypatch):
    official_email = _email()
    db_session.add(
        User(
            name="Approved Official",
            email=official_email,
            password_hash=hash_password("correct horse battery"),
            role="official",
            approval_status="approved",
            email_verified=True,
        )
    )
    db_session.commit()

    monkeypatch.setattr(
        "app.routers.auth.verify_google_id_token",
        lambda token: GoogleIdentity(sub=f"sub-{official_email}", email=official_email, name="Approved Official"),
    )
    res = client.post("/api/v1/auth/google", json={"id_token": "valid.google.jwt.token"})
    assert res.status_code == 200
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == "official"
    assert client.get("/api/v1/reports", headers=headers).status_code == 200

    # Mismatched google_sub for the same email is rejected with 409
    monkeypatch.setattr(
        "app.routers.auth.verify_google_id_token",
        lambda token: GoogleIdentity(sub="different-google-sub", email=official_email, name="Imposter"),
    )
    mismatch = client.post("/api/v1/auth/google", json={"id_token": "valid.google.jwt.token"})
    assert mismatch.status_code == 409
    assert mismatch.json()["error"]["code"] == "GOOGLE_ACCOUNT_MISMATCH"


def test_resend_email_delivery_success_failure_and_safe_logging(monkeypatch, caplog):
    from app.errors import ApiError
    from app.services.email import RESEND_EMAILS_URL, send_otp_email

    # Unconfigured -> 503 EMAIL_DELIVERY_UNAVAILABLE
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with pytest.raises(ApiError) as exc_unconf:
        send_otp_email(recipient="citizen@example.com", code="123456", purpose="register")
    assert exc_unconf.value.code == "EMAIL_DELIVERY_UNAVAILABLE"

    # Configured Resend -> posts expected JSON and never logs OTP or key
    monkeypatch.setenv("RESEND_API_KEY", "re_test_secret_key_value")
    monkeypatch.setenv("RESEND_FROM", "CivicFix AI <noreply@civicfix.example.com>")

    captured = {}

    class _OkResp:
        status_code = 200

        def json(self):
            return {"id": "email_123"}

    def _fake_post(url, *, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _OkResp()

    monkeypatch.setattr("app.services.email.httpx.post", _fake_post)
    with caplog.at_level("INFO"):
        send_otp_email(recipient="citizen@example.com", code="654321", purpose="login")

    assert captured["url"] == RESEND_EMAILS_URL
    assert captured["headers"]["Authorization"] == "Bearer re_test_secret_key_value"
    assert captured["json"]["from"] == "CivicFix AI <noreply@civicfix.example.com>"
    assert captured["json"]["to"] == ["citizen@example.com"]
    assert "654321" in captured["json"]["text"]
    assert "654321" not in caplog.text
    assert "re_test_secret_key_value" not in caplog.text

    # Resend API error -> 503 EMAIL_DELIVERY_FAILED
    class _ErrResp:
        status_code = 422

        def json(self):
            return {"message": "Invalid sender"}

    monkeypatch.setattr("app.services.email.httpx.post", lambda *args, **kwargs: _ErrResp())
    with pytest.raises(ApiError) as exc_fail:
        send_otp_email(recipient="citizen@example.com", code="654321", purpose="login")
    assert exc_fail.value.code == "EMAIL_DELIVERY_FAILED"
