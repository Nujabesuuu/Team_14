from datetime import date

from tests.helpers import create_event, onboard, seed_games, set_birth_date


async def test_event_happy_path(client, make_user):
    games = await seed_games()
    host, host_h = await make_user()
    guest, guest_h = await make_user()
    await onboard(client, host_h, games=[games["valorant"]])
    await onboard(client, guest_h, games=[games["valorant"]])

    event = await create_event(client, host_h, games["valorant"])
    assert event["status"] == "open" and event["is_host"] and len(event["participants"]) == 1

    r = await client.post(f"/events/{event['id']}/join", headers=guest_h)
    assert r.status_code == 200 and r.json()["status"] == "full"

    third, third_h = await make_user()
    r = await client.post(f"/events/{event['id']}/join", headers=third_h)
    assert r.status_code == 409 and r.json()["code"] == "EVENT_FULL"

    r = await client.post(f"/events/{event['id']}/start", headers=guest_h)
    assert r.status_code == 403 and r.json()["code"] == "HOST_ONLY"

    assert (await client.post(f"/events/{event['id']}/start", headers=host_h)).json()["status"] == "in_progress"
    assert (await client.post(f"/events/{event['id']}/finish", headers=host_h)).json()["status"] == "finished"

    listed = await client.get("/events", headers=host_h)
    assert all(e["id"] != event["id"] for e in listed.json()), "finished events leave the default feed"
    mine = await client.get("/events?mine=true", headers=host_h)
    assert any(e["id"] == event["id"] for e in mine.json())


async def test_leave_rules(client, make_user):
    games = await seed_games()
    _, host_h = await make_user()
    _, guest_h = await make_user()
    event = await create_event(client, host_h, games["valorant"], max_slots=3)
    await client.post(f"/events/{event['id']}/join", headers=guest_h)

    r = await client.post(f"/events/{event['id']}/leave", headers=host_h)
    assert r.status_code == 409 and r.json()["code"] == "HOST_CANNOT_LEAVE"
    r = await client.post(f"/events/{event['id']}/leave", headers=guest_h)
    assert r.status_code == 200 and len(r.json()["participants"]) == 1


async def test_game_date_rules(client, make_user):
    games = await seed_games()
    _, adult_h = await make_user()
    await onboard(client, adult_h, modes=("dating",), games=[games["among-us"]])

    r = await client.post(
        "/events",
        headers=adult_h,
        json={
            "game_id": str(games["valorant"].id),
            "kind": "game_date",
            "title": "Ranked date?",
            "starts_at": "2030-01-01T20:00:00Z",
            "max_slots": 5,
        },
    )
    assert r.status_code == 422 and r.json()["code"] == "GAME_DATE_REQUIRES_CHILL_GAME"

    event = await create_event(client, adult_h, games["among-us"], kind="game_date", max_slots=5, title="Sus date")
    assert event["max_slots"] == 2, "game dates are always for two"

    _, duo_only_h = await make_user()
    await onboard(client, duo_only_h, modes=("duo",))
    feed = await client.get("/events", headers=duo_only_h)
    assert all(e["id"] != event["id"] for e in feed.json())
    r = await client.post(f"/events/{event['id']}/join", headers=duo_only_h)
    assert r.status_code == 403 and r.json()["code"] == "EVENT_NOT_VISIBLE"

    minor, minor_h = await make_user()
    await set_birth_date(minor["id"], date(date.today().year - 16, 1, 1))
    r = await client.post(
        "/events",
        headers=minor_h,
        json={
            "game_id": str(games["among-us"].id),
            "kind": "game_date",
            "title": "Nope",
            "starts_at": "2030-01-01T20:00:00Z",
        },
    )
    assert r.status_code == 422 and r.json()["code"] == "GAME_DATE_REQUIRES_DATING_MODE"


async def test_feed_shows_today_first_then_later_and_no_past_days(client, make_user):
    """US-05: «Спершу показано івенти на сьогодні, далі найближчі. Минулі івенти не показуються.» (G-09)"""
    from datetime import UTC, datetime, timedelta

    games = await seed_games()
    _, host_h = await make_user()
    _, viewer_h = await make_user()
    late = await create_event(client, host_h, games["valorant"], title="In three days")
    soon = await create_event(client, host_h, games["valorant"], title="Tonight")
    stale = await create_event(client, host_h, games["valorant"], title="Yesterday, nobody came")
    now = datetime.now(UTC)
    await _set_start(late["id"], now + timedelta(days=3))
    await _set_start(soon["id"], now + timedelta(hours=1))
    await _set_start(stale["id"], now - timedelta(days=1, hours=1))

    titles = [e["title"] for e in (await client.get("/events", headers=viewer_h)).json()]
    assert titles == ["Tonight", "In three days"]
    # The host still finds the stale one among their own events.
    assert "Yesterday, nobody came" in [
        e["title"] for e in (await client.get("/events?mine=true", headers=host_h)).json()
    ]


async def _set_start(event_id: str, starts_at) -> None:
    import uuid

    from sqlalchemy import update

    from app.core.db import SessionLocal
    from app.models import Event

    async with SessionLocal() as s:
        await s.execute(update(Event).where(Event.id == uuid.UUID(event_id)).values(starts_at=starts_at))
        await s.commit()


async def test_a_new_profile_wears_the_duelist_mask(client, make_user):
    """BR-04: «маска за замовчуванням duelist» (G-02)."""
    _, h = await make_user()
    assert (await client.get("/me", headers=h)).json()["profile"]["avatar_key"] == "duelist"


# --- US-05: Teamate Nights ---


async def test_seed_schedules_two_teamate_nights_hosted_by_the_team(client):
    """«Двічі на тиждень у стрічці є офіційний Teamate Night, який веде хтось із команди» (рішення 3 після КТ2)."""
    from app.seed import seed

    await seed()
    login = await client.post("/auth/login", json={"email": "user01@teamate.dev", "password": "demo1234"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    nights = [e for e in (await client.get("/events", headers=headers)).json() if e["is_official"]]
    assert len(nights) == 2
    assert {n["host"]["display_name"] for n in nights} == {"Iryna"}  # mod@teamate.dev, a team member
    assert all("Teamate Night" in n["title"] for n in nights)


async def test_a_player_cannot_make_their_own_event_official(client, make_user):
    games = await seed_games()
    _, h = await make_user()
    r = await client.post(
        "/events",
        headers=h,
        json={
            "game_id": str(games["valorant"].id),
            "title": "Totally official",
            "starts_at": "2030-01-01T20:00:00Z",
            "is_official": True,
        },
    )
    assert r.status_code == 201 and r.json()["is_official"] is False
