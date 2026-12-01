"""US-15 «Підказка першого повідомлення», through the public API."""

from tests.helpers import finish_and_count, match_via_feedback, onboard, seed_games


async def _hint(client, headers, match_id):
    r = await client.get(f"/matches/{match_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["opener_hint"]


async def test_after_a_game_both_see_a_hint_that_names_the_game(client, make_user):
    """«Підказка видима одразу після метчу … згадує гру»."""
    games = await seed_games()
    olena, olena_h = await make_user(display_name="Olena")
    maks, maks_h = await make_user(display_name="Max")
    for h in (olena_h, maks_h):
        await onboard(client, h, modes=("dating",), games=[games["valorant"]])
    event = await finish_and_count(client, maks_h, olena_h, games["overcooked-2"])
    match_id = await match_via_feedback(client, event["id"], olena_h, olena["id"], maks_h, maks["id"])

    for h in (olena_h, maks_h):
        hint = await _hint(client, h, match_id)
        assert hint and "Overcooked 2" in hint
    listed = (await client.get("/matches", headers=olena_h)).json()
    assert next(m for m in listed if m["id"] == match_id)["opener_hint"] == hint


async def test_sending_the_hint_makes_it_the_first_message_and_the_hint_goes_away(client, make_user):
    """«Відправлена підказка стає першим повідомленням» і «Після першого повідомлення підказка зникає»."""
    games = await seed_games()
    olena, olena_h = await make_user(display_name="Olena")
    maks, maks_h = await make_user(display_name="Max")
    for h in (olena_h, maks_h):
        await onboard(client, h, modes=("dating",), games=[games["valorant"]])
    event = await finish_and_count(client, maks_h, olena_h, games["overcooked-2"])
    match_id = await match_via_feedback(client, event["id"], olena_h, olena["id"], maks_h, maks["id"])
    match = (await client.get(f"/matches/{match_id}", headers=olena_h)).json()

    r = await client.post(
        f"/conversations/{match['conversation_id']}/messages", headers=olena_h, json={"body": match["opener_hint"]}
    )
    assert r.status_code == 201
    history = (await client.get(f"/conversations/{match['conversation_id']}/messages", headers=maks_h)).json()
    assert "Overcooked 2" in history[0]["body"]
    assert await _hint(client, olena_h, match_id) is None
    assert await _hint(client, maks_h, match_id) is None


async def test_after_a_swipe_the_hint_names_a_shared_favourite_game(client, make_user):
    """«Метч за свайпом … спільна улюблена гра в ДНК "Stardew Valley"»."""
    games = await seed_games()
    olena, olena_h = await make_user(display_name="Olena")
    maks, maks_h = await make_user(display_name="Max")
    await onboard(client, olena_h, games=[games["overcooked-2"], games["among-us"]])
    await onboard(client, maks_h, games=[games["among-us"], games["dota2"]])
    await client.post("/swipes", headers=olena_h, json={"to_user_id": maks["id"], "direction": "right"})
    r = await client.post("/swipes", headers=maks_h, json={"to_user_id": olena["id"], "direction": "right"})
    assert r.json()["match_created"] is True

    hint = await _hint(client, olena_h, r.json()["match_id"])
    assert hint and "Among Us" in hint and "Overcooked 2" not in hint and "Dota 2" not in hint
