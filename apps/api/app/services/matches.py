import uuid

from sqlalchemy import desc, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.domain import reveal as reveal_rules
from app.domain.compatibility import score
from app.domain.opener import opener_hint
from app.models import (
    Conversation,
    Event,
    EventParticipant,
    Match,
    MatchSource,
    Message,
    PhotoReveal,
    User,
    canonical_pair,
)
from app.schemas.common import PublicUser
from app.schemas.match import MatchOut, MessageOut, RevealState
from app.services.profile import dna_of
from app.ws.hub import hub


async def find_match(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> Match | None:
    ua, ub = canonical_pair(a, b)
    return await session.scalar(select(Match).where(Match.user_a_id == ua, Match.user_b_id == ub))


async def create_match(session: AsyncSession, a: uuid.UUID, b: uuid.UUID, source: MatchSource) -> Match:
    """Idempotent: returns the existing match if the pair already matched (by any path)."""
    match, _ = await insert_match(session, a, b, source)
    return match


async def insert_match(session: AsyncSession, a: uuid.UUID, b: uuid.UUID, source: MatchSource) -> tuple[Match, bool]:
    """Like create_match, and also says whether *this* call created the match (and so should announce it).

    Two mutual "closer" answers can arrive at the same moment and both decide to create the match. The insert
    skips a pair that already exists (uq_match_pair), and only the request whose row went in adds the
    conversation and the reveal stages, so the pair never gets a 500 or a second conversation.
    """
    existing = await find_match(session, a, b)
    if existing is not None:
        return existing, False
    ua, ub = canonical_pair(a, b)
    dialect = (await session.connection()).dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    result = await session.execute(
        insert(Match)
        .values(user_a_id=ua, user_b_id=ub, source=source)
        .on_conflict_do_nothing(index_elements=[Match.user_a_id, Match.user_b_id])
    )
    match = await find_match(session, a, b)
    if result.rowcount == 1:
        match.reveals = [
            PhotoReveal(user_id=ua, stage=reveal_rules.stage_after_match()),
            PhotoReveal(user_id=ub, stage=reveal_rules.stage_after_match()),
        ]
        match.conversation = Conversation()
        await session.flush()
    return match, result.rowcount == 1


async def notify_match(session: AsyncSession, match: Match) -> None:
    for uid in (match.user_a_id, match.user_b_id):
        viewer = await session.get(User, uid)
        out = await match_out(session, match, viewer)
        await hub.send_to_user(uid, {"type": "match.new", "match": out.model_dump(mode="json")})


def reveal_state(match: Match, viewer_id: uuid.UUID) -> RevealState:
    mine = match.reveal_for(viewer_id)
    theirs = match.reveal_for(match.other_id(viewer_id))
    return RevealState(
        my_stage=mine.stage,
        their_stage=theirs.stage,
        my_consent=mine.consent_next,
        their_consent=theirs.consent_next,
        early_request_from_me=mine.early_request,
        early_request_from_them=theirs.early_request,
    )


async def last_message(session: AsyncSession, conversation_id: uuid.UUID) -> Message | None:
    return await session.scalar(
        select(Message).where(Message.conversation_id == conversation_id).order_by(desc(Message.created_at)).limit(1)
    )


def _other(match: Match, viewer_id: uuid.UUID) -> User:
    return match.user_b if viewer_id == match.user_a_id else match.user_a


async def _last_game_together(session: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> str | None:
    """Name of the game in the latest *counted* event both took part in (US-07): the shared memory for US-15."""
    other = select(EventParticipant.event_id).where(EventParticipant.user_id == b)
    event = await session.scalar(
        select(Event)
        .join(EventParticipant, EventParticipant.event_id == Event.id)
        .where(EventParticipant.user_id == a, Event.id.in_(other), Event.counted_at.is_not(None))
        .order_by(desc(Event.counted_at))
        .limit(1)
    )
    return event.game.name if event else None


async def _opener(session: AsyncSession, match: Match, viewer: User, other: User, has_messages: bool) -> str | None:
    if has_messages:
        return None
    mine = {pg.game.name for pg in viewer.profile.games}
    theirs = {pg.game.name for pg in other.profile.games}
    return opener_hint(
        match.source, played=await _last_game_together(session, viewer.id, other.id), shared_favourites=mine & theirs
    )


async def match_out(session: AsyncSession, match: Match, viewer: User) -> MatchOut:
    other = _other(match, viewer.id)
    msg = await last_message(session, match.conversation.id)
    return MatchOut(
        id=match.id,
        other=PublicUser.from_user(other),
        source=match.source,
        conversation_id=match.conversation.id,
        reveal=reveal_state(match, viewer.id),
        compatibility=score(dna_of(viewer.profile), dna_of(other.profile)),
        last_message=MessageOut.model_validate(msg, from_attributes=True) if msg else None,
        created_at=match.created_at,
        opener_hint=await _opener(session, match, viewer, other, has_messages=msg is not None),
    )


async def list_matches(session: AsyncSession, viewer: User) -> list[MatchOut]:
    matches = (
        await session.scalars(
            select(Match)
            .where(or_(Match.user_a_id == viewer.id, Match.user_b_id == viewer.id))
            .order_by(desc(Match.created_at))
        )
    ).all()
    return [await match_out(session, m, viewer) for m in matches if not _other(m, viewer.id).is_banned]


async def get_match_for(session: AsyncSession, match_id: uuid.UUID, viewer_id: uuid.UUID) -> Match:
    match = await session.get(Match, match_id)
    if match is None:
        raise ApiError(404, "MATCH_NOT_FOUND", "Match not found")
    if not match.involves(viewer_id):
        raise ApiError(403, "NOT_YOUR_MATCH", "You are not part of this match")
    if _other(match, viewer_id).is_banned:
        # Same answer as for a match that never existed: the list no longer shows it either.
        raise ApiError(404, "MATCH_NOT_FOUND", "Match not found")
    return match
