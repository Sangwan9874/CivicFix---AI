from datetime import datetime, timedelta, timezone

import jwt

from app.security import ALGORITHM, SECRET_KEY
from app.services.location_verification import LOCATION_TOKEN_TYPE

CHANDIGARH_LAT = 30.7333
CHANDIGARH_LNG = 76.7794
# ~1.0 km north of Chandigarh reference
WITHIN_1KM_LAT = 30.7423
# ~1.99 km north of Chandigarh reference (0.0179 deg * 111.19 km ≈ 1.99 km)
AT_BOUNDARY_LAT = 30.7512
# ~2.5 km north of Chandigarh reference
OUTSIDE_2KM_LAT = 30.7560
# Delhi coordinates (~240 km away)
DELHI_LAT = 28.6139
DELHI_LNG = 77.2090


def _verify_gps(client, headers, *, lat=CHANDIGARH_LAT, lng=CHANDIGARH_LNG, accuracy=15.0, age_s=5, source="browser_gps"):
    captured_at = (datetime.now(timezone.utc) - timedelta(seconds=age_s)).isoformat()
    return client.post(
        "/api/v1/location/verify",
        headers=headers,
        json={
            "latitude": lat,
            "longitude": lng,
            "accuracy_m": accuracy,
            "captured_at": captured_at,
            "source": source,
        },
    )


def _create_report_payload(*, lat=CHANDIGARH_LAT, lng=CHANDIGARH_LNG, token=None):
    payload = {
        "title": "Deep pothole near sector market",
        "description": "Waterlogged pothole blocking the main lane.",
        "category": "road_damage",
        "location_text": "Sector 17 main road",
        "latitude": lat,
        "longitude": lng,
    }
    if token is not None:
        payload["location_verification_token"] = token
    return payload


def test_gps_verify_valid_and_submit_within_radius(client, auth_headers, official_headers, monkeypatch):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "true")

    v_res = _verify_gps(client, auth_headers, accuracy=18.5)
    assert v_res.status_code == 200, v_res.text
    v_data = v_res.json()
    assert v_data["max_radius_km"] == 2.0
    token = v_data["location_verification_token"]

    # Submit within ~1 km of verified GPS position
    r_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(lat=WITHIN_1KM_LAT, lng=CHANDIGARH_LNG, token=token),
    )
    assert r_res.status_code == 201, r_res.text
    report = r_res.json()
    assert report["latitude"] == WITHIN_1KM_LAT
    assert report["longitude"] == CHANDIGARH_LNG

    # Citizen dashboard and report detail display verified complaint locations
    my_res = client.get("/api/v1/reports", headers=auth_headers)
    assert my_res.status_code == 200
    assert any(item["id"] == report["id"] and item["latitude"] == WITHIN_1KM_LAT for item in my_res.json()["items"])


def test_gps_verify_allows_at_2km_boundary_and_blocks_beyond_2km(client, auth_headers, monkeypatch):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "true")

    token = _verify_gps(client, auth_headers).json()["location_verification_token"]

    # At ~1.99 km boundary -> allowed
    ok_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(lat=AT_BOUNDARY_LAT, lng=CHANDIGARH_LNG, token=token),
    )
    assert ok_res.status_code == 201, ok_res.text

    # Beyond 2 km (~2.5 km) -> rejected
    far_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(lat=OUTSIDE_2KM_LAT, lng=CHANDIGARH_LNG, token=token),
    )
    assert far_res.status_code == 422
    assert far_res.json()["error"]["code"] == "LOCATION_OUTSIDE_GEOFENCE"

    # Distant city (Chandigarh -> Delhi) -> rejected
    delhi_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(lat=DELHI_LAT, lng=DELHI_LNG, token=token),
    )
    assert delhi_res.status_code == 422
    assert delhi_res.json()["error"]["code"] == "LOCATION_OUTSIDE_GEOFENCE"


def test_gps_verify_rejects_poor_accuracy_suspicious_accuracy_and_stale_fix(client, auth_headers):
    # Poor accuracy (> 50 m)
    low_acc = _verify_gps(client, auth_headers, accuracy=120.0)
    assert low_acc.status_code == 422
    assert low_acc.json()["error"]["code"] == "GPS_ACCURACY_TOO_LOW"

    # Suspicious accuracy (<= 0 m)
    zero_acc = _verify_gps(client, auth_headers, accuracy=0.0)
    assert zero_acc.status_code == 422
    assert zero_acc.json()["error"]["code"] == "SUSPICIOUS_GPS_ACCURACY"

    # Stale fix (> 120 s old)
    stale = _verify_gps(client, auth_headers, age_s=300)
    assert stale.status_code == 422
    assert stale.json()["error"]["code"] == "GPS_LOCATION_STALE"

    # Invalid null-island (0, 0)
    null_island = _verify_gps(client, auth_headers, lat=0.0, lng=0.0)
    assert null_island.status_code == 422
    assert null_island.json()["error"]["code"] == "INVALID_COORDINATES"

    # Invalid lat/lng out of range
    bad_range = _verify_gps(client, auth_headers, lat=95.0, lng=200.0)
    assert bad_range.status_code == 422


def test_report_create_and_patch_enforce_gps_token_and_expiry(client, auth_headers, other_headers, monkeypatch):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "true")

    # Missing location_verification_token -> rejected
    missing = client.post("/api/v1/reports", headers=auth_headers, json=_create_report_payload())
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "LOCATION_VERIFICATION_REQUIRED"

    # Token issued for another user -> rejected
    other_token = _verify_gps(client, other_headers).json()["location_verification_token"]
    wrong_user = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(token=other_token),
    )
    assert wrong_user.status_code == 422
    assert wrong_user.json()["error"]["code"] == "INVALID_LOCATION_TOKEN"

    # Expired token -> rejected
    v_res = _verify_gps(client, auth_headers)
    valid_token = v_res.json()["location_verification_token"]
    decoded = jwt.decode(valid_token, SECRET_KEY, algorithms=[ALGORITHM])
    expired_payload = {
        **decoded,
        "typ": LOCATION_TOKEN_TYPE,
        "exp": datetime.now(timezone.utc) - timedelta(seconds=10),
    }
    expired_token = jwt.encode(expired_payload, SECRET_KEY, algorithm=ALGORITHM)
    exp_res = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(token=expired_token),
    )
    assert exp_res.status_code == 422
    assert exp_res.json()["error"]["code"] == "LOCATION_VERIFICATION_EXPIRED"

    # Create valid report, then try to PATCH coordinates to Delhi without valid token/geofence -> rejected
    created = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(token=valid_token),
    )
    assert created.status_code == 201
    report_id = created.json()["id"]

    patch_no_token = client.patch(
        f"/api/v1/reports/{report_id}",
        headers=auth_headers,
        json={"latitude": DELHI_LAT, "longitude": DELHI_LNG},
    )
    assert patch_no_token.status_code == 422
    assert patch_no_token.json()["error"]["code"] == "LOCATION_VERIFICATION_REQUIRED"

    patch_outside = client.patch(
        f"/api/v1/reports/{report_id}",
        headers=auth_headers,
        json={"latitude": DELHI_LAT, "longitude": DELHI_LNG, "location_verification_token": valid_token},
    )
    assert patch_outside.status_code == 422
    assert patch_outside.json()["error"]["code"] == "LOCATION_OUTSIDE_GEOFENCE"


def test_impossible_travel_jump_rejected(client, auth_headers, monkeypatch):
    monkeypatch.setenv("REQUIRE_GPS_VERIFICATION", "true")

    token = _verify_gps(client, auth_headers, lat=CHANDIGARH_LAT, lng=CHANDIGARH_LNG).json()[
        "location_verification_token"
    ]
    r1 = client.post(
        "/api/v1/reports",
        headers=auth_headers,
        json=_create_report_payload(lat=CHANDIGARH_LAT, lng=CHANDIGARH_LNG, token=token),
    )
    assert r1.status_code == 201

    # Immediately trying to verify GPS in Delhi (> 50 km away within 120s) is flagged
    jump = _verify_gps(client, auth_headers, lat=DELHI_LAT, lng=DELHI_LNG)
    assert jump.status_code == 422
    assert jump.json()["error"]["code"] == "SUSPICIOUS_LOCATION_JUMP"
