"""Pure rule for the first-message hint (US-15). No I/O.

The shy player's worst moment is the empty chat right after a match, so the server suggests a first line built
from what the two already share: the game they just played, or else a favourite game from both Game DNAs.
"""

from collections.abc import Iterable

from app.models.enums import MatchSource


def opener_hint(
    source: MatchSource, *, played: str | None, shared_favourites: Iterable[str], has_messages: bool = False
) -> str | None:
    """`played` is the game of their latest counted game together. Returns None once anyone has written."""
    if has_messages:
        return None
    if played:
        return f"You just played {played} together. Rematch?"
    favourites = sorted(shared_favourites)
    if favourites:
        # Sorted, so both people see the same hint for the same match.
        return f"You both play {favourites[0]}. Queue up tonight?"
    if source == MatchSource.post_game:
        return "Good game. Same squad next time?"
    return "Hey! What are you playing tonight?"
