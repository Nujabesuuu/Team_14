"""US-15: the first-message hint. Written from the requirements' checklist, not from code."""

from app.domain import opener as d
from app.models.enums import MatchSource as M


def test_after_a_game_the_hint_names_that_game():
    hint = d.opener_hint(M.post_game, played="Overcooked 2", shared_favourites=["Valorant"])
    assert hint is not None and "Overcooked 2" in hint and "Valorant" not in hint


def test_after_a_swipe_the_hint_names_a_shared_favourite_game():
    hint = d.opener_hint(M.mutual_like, played=None, shared_favourites=["Stardew Valley"])
    assert hint is not None and "Stardew Valley" in hint


def test_the_shared_favourite_is_picked_the_same_way_every_time():
    a = d.opener_hint(M.mutual_like, played=None, shared_favourites=["Valorant", "It Takes Two"])
    b = d.opener_hint(M.mutual_like, played=None, shared_favourites=["It Takes Two", "Valorant"])
    assert a == b and "It Takes Two" in a


def test_a_swipe_match_that_already_played_together_names_the_game_they_played():
    hint = d.opener_hint(M.mutual_like, played="Overcooked 2", shared_favourites=["Valorant"])
    assert "Overcooked 2" in hint


def test_with_nothing_in_common_there_is_still_a_friendly_hint():
    hint = d.opener_hint(M.mutual_like, played=None, shared_favourites=[])
    assert hint and len(hint) <= 2000


def test_no_hint_once_the_conversation_has_started():
    assert d.opener_hint(M.post_game, played="Valorant", shared_favourites=[], has_messages=True) is None
