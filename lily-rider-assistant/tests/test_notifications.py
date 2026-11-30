"""Tests for LILY notifications persistence, deduplication, nearby filtering, and read states."""

from services.notification_service import create_notification


def test_default_notifications_created_once_without_duplicates(client):
    res1 = client.get("/api/notifications")
    assert res1.status_code == 200
    data1 = res1.get_json()
    assert data1["count"] == 3
    assert data1["unread_count"] == 3

    categories = {n["category"] for n in data1["notifications"]}
    assert categories == {
        "System notifications",
        "Rider safety reminders",
        "Earnings summaries",
    }

    # Calling again must not duplicate notifications
    res2 = client.get("/api/notifications")
    assert res2.status_code == 200
    assert res2.get_json()["count"] == 3


def test_customer_update_creates_simulated_notification(client):
    send_res = client.post(
        "/api/customer/send",
        json={
            "raw_command": "Heavy traffic five minutes.",
            "generated_message": "Hi! Delayed by about 5 minutes due to heavy traffic.",
            "delay_minutes": 5,
            "rider_platform": "Swiggy",
            "user_confirmed": True,
        },
    )
    assert send_res.status_code == 201

    notif_res = client.get("/api/notifications?category=Customer%20delivery%20update%20status")
    assert notif_res.status_code == 200
    body = notif_res.get_json()
    assert body["count"] == 1
    item = body["notifications"][0]
    assert item["is_simulated"] is True
    assert "Simulated local delivery only" in item["description"]


def test_nearby_hazard_notifications_only_for_relevant_nearby_hazards(client):
    # Create a Chennai hazard and a Bengaluru hazard
    client.post(
        "/api/hazards",
        json={
            "category": "Waterlogging",
            "description": "Knee deep water near metro.",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "landmark": "Chennai Central",
        },
    )
    client.post(
        "/api/hazards",
        json={
            "category": "Road blockage",
            "description": "Tree fallen across road.",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "landmark": "Bengaluru MG Road",
        },
    )

    # Sync without location must not create arbitrary hazard alerts
    empty_sync = client.post("/api/notifications/sync-nearby", json={})
    assert empty_sync.status_code == 200
    assert empty_sync.get_json()["created_count"] == 0

    # Sync near Chennai must create alert ONLY for Chennai hazard
    near_sync = client.post(
        "/api/notifications/sync-nearby",
        json={"lat": 13.0830, "lng": 80.2710, "radius_km": 5},
    )
    assert near_sync.status_code == 200
    sync_data = near_sync.get_json()
    assert sync_data["created_count"] == 1
    assert "Chennai Central" in sync_data["created"][0]["description"]

    # Re-syncing same location must NOT duplicate notification
    repeat_sync = client.post(
        "/api/notifications/sync-nearby",
        json={"lat": 13.0830, "lng": 80.2710, "radius_km": 5},
    )
    assert repeat_sync.status_code == 200
    assert repeat_sync.get_json()["created_count"] == 0


def test_notification_read_mark_all_and_filters(app, client):
    # Seed defaults
    initial = client.get("/api/notifications").get_json()
    assert initial["unread_count"] == 3
    first_id = initial["notifications"][0]["id"]

    # Mark single notification read
    single_res = client.post(f"/api/notifications/{first_id}/read")
    assert single_res.status_code == 200
    assert single_res.get_json()["notification"]["is_read"] is True
    assert single_res.get_json()["unread_count"] == 2

    # Unread-only filter returns 2
    unread_res = client.get("/api/notifications?unread_only=true")
    assert unread_res.status_code == 200
    assert unread_res.get_json()["count"] == 2

    # Dashboard includes unread count
    dash_res = client.get("/api/dashboard")
    assert dash_res.status_code == 200
    assert dash_res.get_json()["unread_notification_count"] == 2

    # Mark all as read
    all_res = client.post("/api/notifications/read-all")
    assert all_res.status_code == 200
    assert all_res.get_json()["unread_count"] == 0

    # Missing ID returns 404; invalid category returns 400
    assert client.post("/api/notifications/NTF-MISSING/read").status_code == 404
    assert client.get("/api/notifications?category=UnknownCategory").status_code == 400
