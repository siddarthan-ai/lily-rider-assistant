"""API and database tests for hazard creation, confirmation, nearby lookup, and expiry."""

from datetime import timedelta

from database.db import get_db_connection
from services.expiry_service import expire_stale_hazards, now_utc, to_iso_utc


def test_create_hazard_and_unverified_default(client):
    res = client.post(
        "/api/hazards",
        json={
            "category": "Fallen electric pole",
            "description": "Electric pole fallen across left lane.",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "landmark": "Near Anna Nagar Arch",
            "expiry_hours": 4,
        },
    )
    assert res.status_code == 201
    payload = res.get_json()
    hazard = payload["hazard"]
    assert hazard["category"] == "Fallen electric pole"
    assert hazard["confirmation_count"] == 1
    assert hazard["is_verified"] is False
    assert "Unverified" in hazard["verification_label"]
    assert hazard["status"] == "active"

    list_res = client.get("/api/hazards")
    assert list_res.status_code == 200
    assert list_res.get_json()["active_count"] == 1


def test_create_hazard_landmark_fallback_without_gps(client):
    res = client.post(
        "/api/hazards",
        json={
            "text": "Road la water irukku.",
            "landmark": "Velachery Main Road",
        },
    )
    assert res.status_code == 201
    hazard = res.get_json()["hazard"]
    assert hazard["category"] == "Waterlogging"
    assert hazard["latitude"] is None
    assert hazard["longitude"] is None
    assert hazard["landmark"] == "Velachery Main Road"


def test_confirm_hazard_updates_corroboration(client):
    create_res = client.post(
        "/api/hazards",
        json={
            "category": "Accident",
            "description": "Two bikes collided at signal.",
            "landmark": "T Nagar Bus Stand",
        },
    )
    hazard_id = create_res.get_json()["hazard"]["id"]

    confirm_res = client.post(
        f"/api/hazards/{hazard_id}/confirm",
        json={"confirmed_by": "Swiggy Rider"},
    )
    assert confirm_res.status_code == 200
    updated = confirm_res.get_json()["hazard"]
    assert updated["confirmation_count"] == 2
    assert "Community corroborated" in updated["verification_label"]

    missing_res = client.post("/api/hazards/HAZ-DOESNOTEXIST/confirm", json={})
    assert missing_res.status_code == 404


def test_hazard_expiry_hides_stale_reports(app, client):
    create_res = client.post(
        "/api/hazards",
        json={
            "category": "Road blockage",
            "description": "Barricades blocking entry.",
            "landmark": "Adyar Signal",
            "expiry_hours": 1,
        },
    )
    hazard_id = create_res.get_json()["hazard"]["id"]

    # Force expires_at into the past directly in SQLite to simulate elapsed hours
    past_iso = to_iso_utc(now_utc() - timedelta(minutes=10))
    conn = get_db_connection(app.config["DATABASE_PATH"])
    try:
        conn.execute(
            "UPDATE hazards SET expires_at = ? WHERE id = ?", (past_iso, hazard_id)
        )
        conn.commit()
        expired_count = expire_stale_hazards(conn)
        assert expired_count == 1
    finally:
        conn.close()

    # Active listing must exclude expired report
    active_res = client.get("/api/hazards")
    assert active_res.status_code == 200
    assert active_res.get_json()["active_count"] == 0

    # include_expired=true still allows audit inspection
    all_res = client.get("/api/hazards?include_expired=true")
    assert all_res.status_code == 200
    assert all_res.get_json()["hazards"][0]["status"] == "expired"

    # Confirming an expired hazard must fail
    confirm_expired = client.post(f"/api/hazards/{hazard_id}/confirm", json={})
    assert confirm_expired.status_code == 400


def test_nearby_hazards_distance_and_landmark(client):
    client.post(
        "/api/hazards",
        json={
            "category": "Road damage",
            "description": "Deep pothole near metro pillar.",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "landmark": "Chennai Central",
        },
    )
    client.post(
        "/api/hazards",
        json={
            "category": "Waterlogging",
            "description": "Knee deep water.",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "landmark": "Bengaluru MG Road",
        },
    )

    near_res = client.get("/api/hazards/nearby?lat=13.0830&lng=80.2710&radius_km=5")
    assert near_res.status_code == 200
    near_data = near_res.get_json()
    assert near_data["count"] == 1
    assert near_data["hazards"][0]["landmark"] == "Chennai Central"
    assert near_data["hazards"][0]["distance_km"] < 1.0

    landmark_res = client.get("/api/hazards/nearby?landmark=MG%20Road")
    assert landmark_res.status_code == 200
    assert landmark_res.get_json()["count"] == 1


def test_hazard_invalid_inputs(client):
    # Missing location (neither GPS nor landmark)
    res_no_loc = client.post(
        "/api/hazards",
        json={"category": "Road blockage", "description": "Blocked road"},
    )
    assert res_no_loc.status_code == 400

    # Partial GPS coordinates
    res_partial_gps = client.post(
        "/api/hazards",
        json={
            "category": "Road blockage",
            "description": "Blocked road",
            "latitude": 13.08,
        },
    )
    assert res_partial_gps.status_code == 400

    # Out-of-range coordinates
    res_bad_coords = client.post(
        "/api/hazards",
        json={
            "category": "Road blockage",
            "description": "Blocked road",
            "latitude": 120.0,
            "longitude": 80.0,
        },
    )
    assert res_bad_coords.status_code == 400

    # Unsupported category
    res_bad_cat = client.post(
        "/api/hazards",
        json={
            "category": "Alien invasion",
            "description": "Test",
            "landmark": "OMR",
        },
    )
    assert res_bad_cat.status_code == 400
