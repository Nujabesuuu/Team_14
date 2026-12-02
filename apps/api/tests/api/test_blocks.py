from tests.helpers import create_event, finish_and_count, match_via_feedback, onboard, seed_games


async def test_block_hides_everywhere(client, make_user):
    games = await seed_games()
    me, me_h = await make_user()
    them, them_h = await make_user()
    await onboard(client, me_h, games=[games["valorant"]])
    await onboard(client, them_h, games=[games["valorant"]])

    event = await finish_and_count(client, them_h, me_h, games["valorant"])
    match_id = await match_via_feedback(client, event["id"], me_h, me["id"], them_h, them["id"])
    conv_id = (await client.get(f"/matches/{match_id}", headers=me_h)).json()["conversation_id"]
    their_event = await create_event(client, them_h, games["valorant"], title="Another one")

    r = await client.post("/blocks", headers=me_h, json={"user_id": them["id"]})
    assert r.status_code == 204

    assert them["id"] not in [
        c["user"]["id"] for c in (await client.get("/discover?mode=duo", headers=me_h)).json()["cards"]
    ]
    assert their_event["id"] not in [e["id"] for e in (await client.get("/events", headers=me_h)).json()]
    assert (await client.get(f"/conversations/{conv_id}/messages", headers=them_h)).status_code == 403
    r = await client.post(f"/events/{their_event['id']}/join", headers=me_h)
    # NEVER-05: the same answer as for any event the person may not see, so the block itself stays secret.
    assert r.status_code == 403 and r.json()["code"] == "EVENT_NOT_VISIBLE"


async def test_cannot_block_self(client, make_user):
    me, me_h = await make_user()
    r = await client.post("/blocks", headers=me_h, json={"user_id": me["id"]})
    assert r.status_code == 422


# --- US-06 / US-08: a block also counts inside other people's events (BR-21, BR-22) ---


async def _three(client, make_user):
    games = await seed_games()
    host, host_h = await make_user(display_name="Taras")
    dara, dara_h = await make_user(display_name="Dara")
    maks, maks_h = await make_user(display_name="Max")
    for h in (host_h, dara_h, maks_h):
        await onboard(client, h, games=[games["valorant"]])
    return games, (host, host_h), (dara, dara_h), (maks, maks_h)


async def test_blocked_cannot_join_an_event_where_the_blocker_already_is(client, make_user):
    """«Заблокований не може приєднатися до івенту, де вже є та, хто його заблокувала» — not only her own events."""
    games, (_, host_h), (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    event = await create_event(client, host_h, games["valorant"], max_slots=4, title="Stardew Valley, Saturday")
    assert (await client.post(f"/events/{event['id']}/join", headers=dara_h)).status_code == 200
    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204

    r = await client.post(f"/events/{event['id']}/join", headers=maks_h)
    assert r.status_code == 403 and r.json()["code"] == "EVENT_NOT_VISIBLE"
    assert "block" not in r.text.lower()
    assert maks["id"] not in [
        p["id"] for p in (await client.get(f"/events/{event['id']}", headers=dara_h)).json()["participants"]
    ]


async def test_the_block_works_both_ways_when_joining(client, make_user):
    games, (_, host_h), (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    event = await create_event(client, host_h, games["valorant"], max_slots=4)
    assert (await client.post(f"/events/{event['id']}/join", headers=maks_h)).status_code == 200
    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204

    r = await client.post(f"/events/{event['id']}/join", headers=dara_h)
    assert r.status_code == 403 and r.json()["code"] == "EVENT_NOT_VISIBLE"


async def test_blocking_someone_in_a_shared_upcoming_event_takes_them_out(client, make_user):
    """«Обоє вже записані на той самий майбутній івент → Максима виписано; Дарина лишається»."""
    games, (host, host_h), (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    event = await create_event(client, host_h, games["valorant"], max_slots=3)
    for h in (dara_h, maks_h):
        assert (await client.post(f"/events/{event['id']}/join", headers=h)).status_code == 200
    assert (await client.get(f"/events/{event['id']}", headers=host_h)).json()["status"] == "full"

    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204

    after = (await client.get(f"/events/{event['id']}", headers=dara_h)).json()
    assert {p["id"] for p in after["participants"]} == {host["id"], dara["id"]}
    assert after["status"] == "open"
    assert event["id"] not in [e["id"] for e in (await client.get("/events?mine=true", headers=maks_h)).json()]
    r = await client.post(f"/events/{event['id']}/join", headers=maks_h)
    assert r.status_code == 403 and r.json()["code"] == "EVENT_NOT_VISIBLE"


async def test_when_the_blocked_person_hosts_the_blocker_is_the_one_who_leaves(client, make_user):
    games, _, (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    hosted_by_max = await create_event(client, maks_h, games["valorant"], max_slots=3)
    assert (await client.post(f"/events/{hosted_by_max['id']}/join", headers=dara_h)).status_code == 200

    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204

    event = (await client.get(f"/events/{hosted_by_max['id']}", headers=maks_h)).json()
    assert [p["id"] for p in event["participants"]] == [maks["id"]] and event["status"] == "open"
    assert hosted_by_max["id"] not in [e["id"] for e in (await client.get("/events", headers=dara_h)).json()]


async def test_started_and_finished_shared_games_are_left_as_they_were(client, make_user):
    games, (host, host_h), (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    running = await create_event(client, host_h, games["valorant"], max_slots=3, title="Running")
    for h in (dara_h, maks_h):
        await client.post(f"/events/{running['id']}/join", headers=h)
    assert (await client.post(f"/events/{running['id']}/start", headers=host_h)).status_code == 200

    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204
    ids = {p["id"] for p in (await client.get(f"/events/{running['id']}", headers=host_h)).json()["participants"]}
    assert ids == {host["id"], dara["id"], maks["id"]}


async def test_blocking_announces_the_freed_seat_to_the_lobby(client, make_user, monkeypatch):
    from app.ws.hub import hub

    games, (host, host_h), (dara, dara_h), (maks, maks_h) = await _three(client, make_user)
    event = await create_event(client, host_h, games["valorant"], max_slots=3)
    for h in (dara_h, maks_h):
        await client.post(f"/events/{event['id']}/join", headers=h)
    sent: list[tuple[str, dict]] = []

    async def capture(user_id, payload):
        sent.append((str(user_id), payload))

    monkeypatch.setattr(hub, "send_to_user", capture)
    assert (await client.post("/blocks", headers=dara_h, json={"user_id": maks["id"]})).status_code == 204

    updates = {uid: p["event"] for uid, p in sent if p["type"] == "event.updated"}
    assert set(updates) == {host["id"], dara["id"]}
    assert all(maks["id"] not in [p["id"] for p in e["participants"]] for e in updates.values())
