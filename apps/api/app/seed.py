"""Demo seed: `python -m app.seed`. Idempotent — skips if demo users already exist."""

import asyncio
import random
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal, create_all
from app.core.security import hash_password
from app.models import (
    AvatarKey,
    Event,
    EventKind,
    EventParticipant,
    EventStatus,
    Game,
    GameConfirmation,
    MatchSource,
    Message,
    Profile,
    ProfileGame,
    User,
    UserRole,
)
from app.services.bot import GUIDE_EMAIL, ensure_guide_match
from app.services.matches import create_match

PASSWORD = "demo1234"
MODERATOR_EMAIL = "mod@teamate.dev"
SEED_ASSETS = Path(__file__).resolve().parent / "seed_assets"


def _install_photo(name: str) -> str | None:
    """Copy a generated seed photo into MEDIA_DIR and return its public URL, or None if absent."""
    src = SEED_ASSETS / f"{name}.jpg"
    if not src.exists():
        return None
    media = Path(get_settings().media_dir)
    media.mkdir(parents=True, exist_ok=True)
    dst = media / f"seed-{name}.jpg"
    shutil.copyfile(src, dst)
    return f"/media/{dst.name}"


GAMES = [
    ("Valorant", "valorant", False, "#FF4655"),
    ("Dota 2", "dota2", False, "#B4432D"),
    ("League of Legends", "lol", False, "#C89B3C"),
    ("CS2", "cs2", False, "#DE9B35"),
    ("Apex Legends", "apex", False, "#DA292A"),
    ("Rocket League", "rocket-league", False, "#0077FF"),
    ("Minecraft", "minecraft", True, "#5B8731"),
    ("Among Us", "among-us", True, "#C51111"),
    ("Overcooked 2", "overcooked-2", True, "#F7A823"),
    ("GeoGuessr", "geoguessr", True, "#3A9D5D"),
    ("It Takes Two", "it-takes-two", True, "#E4572E"),
    ("Stardew Valley", "stardew-valley", True, "#7CB342"),
]

# (display_name, birth_year, avatar, accent, modes, role, playstyle, comms, schedule, toxicity, games, bio)
USERS = [
    (
        "Nika",
        2001,
        "duelist",
        "#E60012",
        ["duo", "dating"],
        "support",
        "casual",
        "voice",
        ["evening", "weekend"],
        2,
        ["valorant", "among-us", "stardew-valley"],
        "Sage main. I will heal you and roast you in the same breath.",
    ),
    (
        "Danylo",
        1999,
        "operator",
        "#1E90FF",
        ["duo", "friends", "dating"],
        "carry",
        "competitive",
        "voice",
        ["evening", "night"],
        3,
        ["valorant", "cs2", "apex"],
        "Immortal grinder. Looking for a duo that doesn't tilt.",
    ),
    (
        "Olesia",
        2002,
        "sage",
        "#9B59B6",
        ["friends", "dating"],
        "flex",
        "casual",
        "text",
        ["weekend", "morning"],
        1,
        ["minecraft", "stardew-valley", "it-takes-two"],
        "Cozy games only. I build farms, not KDA.",
    ),
    (
        "Taras",
        1998,
        "vanguard",
        "#2ECC71",
        ["duo"],
        "tank",
        "competitive",
        "both",
        ["evening"],
        4,
        ["dota2", "lol"],
        "Offlaner. Will absorb damage and blame.",
    ),
    (
        "Marta",
        2000,
        "builder",
        "#F5C518",
        ["friends", "dating"],
        "igl",
        "competitive",
        "voice",
        ["night", "weekend"],
        3,
        ["cs2", "valorant", "geoguessr"],
        "I call the strats. You follow. Then we get coffee.",
    ),
    (
        "Yehor",
        2003,
        "impostor",
        "#FF6B35",
        ["duo", "friends"],
        "flex",
        "casual",
        "text",
        ["night"],
        5,
        ["rocket-league", "among-us", "minecraft"],
        "Chaos agent. Sus by default.",
    ),
    (
        "Sofia",
        2001,
        "strategist",
        "#E91E63",
        ["dating"],
        "support",
        "casual",
        "both",
        ["evening", "weekend"],
        2,
        ["overcooked-2", "it-takes-two", "among-us"],
        "If we survive Overcooked together, we can survive anything.",
    ),
    (
        "Bohdan",
        1997,
        "pilot",
        "#00BCD4",
        ["duo", "dating"],
        "carry",
        "competitive",
        "voice",
        ["morning", "evening"],
        3,
        ["apex", "valorant", "rocket-league"],
        "Early bird predator. Coffee, ranked, repeat.",
    ),
    (
        "Ira",
        2002,
        "duelist",
        "#8BC34A",
        ["friends"],
        "flex",
        "casual",
        "text",
        ["weekend"],
        2,
        ["stardew-valley", "geoguessr", "minecraft"],
        "Geography nerd. I will guess your country from a bush.",
    ),
    (
        "Maks",
        2000,
        "operator",
        "#607D8B",
        ["duo", "friends"],
        "igl",
        "competitive",
        "voice",
        ["evening", "night"],
        4,
        ["dota2", "cs2"],
        "5k MMR, allegedly.",
    ),
    (
        "Zlata",
        2001,
        "sage",
        "#FF9800",
        ["dating", "friends"],
        "support",
        "casual",
        "voice",
        ["evening"],
        1,
        ["among-us", "overcooked-2", "valorant"],
        "Kind, calm, occasionally the impostor.",
    ),
    (
        "Roman",
        1999,
        "vanguard",
        "#3F51B5",
        ["duo", "dating"],
        "tank",
        "casual",
        "both",
        ["night", "weekend"],
        3,
        ["lol", "it-takes-two", "rocket-league"],
        "Tank in game, soft in real life.",
    ),
]


async def seed() -> None:
    await create_all()
    async with SessionLocal() as s:
        if await s.scalar(select(User.id).where(User.email == "user01@teamate.dev")):
            print("Seed already applied.")
            return

        games: dict[str, Game] = {}
        for name, slug, chill, color in GAMES:
            g = await s.scalar(select(Game).where(Game.slug == slug))
            if g is None:
                g = Game(name=name, slug=slug, is_chill=chill, cover_color=color)
                s.add(g)
            games[slug] = g
        await s.flush()

        users: list[User] = []
        pw = hash_password(PASSWORD)
        for i, (name, year, avatar, accent, modes, role, style, comms, sched, tox, slugs, bio) in enumerate(USERS, 1):
            u = User(
                email=f"user{i:02d}@teamate.dev",
                password_hash=pw,
                display_name=name,
                birth_date=date(year, random.randint(1, 12), random.randint(1, 28)),
                is_premium=(i == 2),
            )
            u.profile = Profile(
                bio=bio,
                avatar_key=AvatarKey(avatar),
                accent_color=accent,
                photo_url=_install_photo(f"user{i:02d}"),
                modes=modes,
                role=role,
                playstyle=style,
                comms=comms,
                schedule=sched,
                toxicity_tolerance=tox,
                games=[ProfileGame(game_id=games[slug].id) for slug in slugs],
            )
            s.add(u)
            users.append(u)

        guide = User(
            email=GUIDE_EMAIL,
            password_hash=pw,
            display_name="Guide",
            birth_date=date(2000, 1, 1),
            is_bot=True,
        )
        guide.profile = Profile(
            bio="Demo companion. I answer in chat and agree to reveal, so you can try the flow alone.",
            avatar_key=AvatarKey.sage,
            accent_color="#F5C518",
            photo_url=_install_photo("guide"),
            modes=["duo", "friends", "dating"],
            role="support",
            playstyle="casual",
            comms="text",
            schedule=["evening", "night", "weekend"],
            toxicity_tolerance=3,
            games=[ProfileGame(game_id=games[slug].id) for slug in ("valorant", "among-us", "overcooked-2")],
        )
        s.add(guide)

        # A team member who works the report queue (US-10). The role is only ever set here.
        moderator = User(
            email=MODERATOR_EMAIL,
            password_hash=pw,
            display_name="Iryna",
            birth_date=date(1998, 4, 12),
            role=UserRole.moderator,
        )
        moderator.profile = Profile(
            bio="Teamate team. I host Teamate Nights and read every report.",
            avatar_key=AvatarKey.strategist,
            accent_color="#F4F1EA",
            modes=["friends"],
            role="igl",
            playstyle="casual",
            comms="both",
            schedule=["evening", "weekend"],
            toxicity_tolerance=1,
            games=[ProfileGame(game_id=games[slug].id) for slug in ("among-us", "overcooked-2")],
        )
        s.add(moderator)
        await s.flush()

        now = datetime.now(UTC)
        open_events = [
            (0, "valorant", "Duo to Diamond tonight", 2, EventKind.squad, 3),
            (1, "cs2", "Premier stack, need 2 more", 5, EventKind.squad, 5),
            (3, "dota2", "Turbo chill after work", 5, EventKind.squad, 4),
            (5, "among-us", "Friday sus night", 8, EventKind.squad, 26),
            (6, "overcooked-2", "Overcooked date, bring patience", 2, EventKind.game_date, 28),
            (7, "apex", "Morning ranked trios", 3, EventKind.squad, 14),
        ]
        for host_idx, slug, title, slots, kind, hours in open_events:
            e = Event(
                host_id=users[host_idx].id,
                game_id=games[slug].id,
                kind=kind,
                title=title,
                starts_at=now + timedelta(hours=hours),
                max_slots=slots,
            )
            e.participants.append(EventParticipant(user_id=users[host_idx].id))
            s.add(e)

        # US-05: Teamate Nights, the team's own evenings twice a week, so the feed is never empty on the persona's
        # Friday 21:00 (decision 3 after KT2). Hosted by the moderator account, i.e. by a team member.
        first_night = now.replace(hour=18, minute=0, second=0, microsecond=0)  # 20:00 in Kyiv
        if first_night <= now:
            first_night += timedelta(days=1)
        for days, slug, title in (
            (0, "overcooked-2", "Teamate Night · Overcooked 2"),
            (3, "among-us", "Teamate Night · Among Us"),
        ):
            night = Event(
                host_id=moderator.id,
                game_id=games[slug].id,
                title=title,
                starts_at=first_night + timedelta(days=days),
                max_slots=8,
                is_official=True,
            )
            night.participants.append(EventParticipant(user_id=moderator.id))
            s.add(night)

        # US-07 demo: one game is live (started 40 min ago, so it counts once both confirm), one counted game still has
        # "Play again?" open, one was too short to count, and yesterday's game is past its 24 hours and led to a match.
        def played(host, others, slug, title, started_ago, minutes, *, counted=True, status=EventStatus.finished):
            started = now - started_ago
            e = Event(
                host_id=host.id,
                game_id=games[slug].id,
                title=title,
                starts_at=started,
                max_slots=1 + len(others),
                status=status,
                started_at=started,
            )
            e.participants = [EventParticipant(user_id=u.id) for u in (host, *others)]
            if status == EventStatus.finished:
                e.finished_at = started + timedelta(minutes=minutes)
            if counted:
                e.confirmations = [GameConfirmation(user_id=u.id) for u in (host, *others)]
                e.counted_at = e.finished_at + timedelta(minutes=1)
            s.add(e)

        played(
            users[0],
            [users[7]],
            "valorant",
            "Ranked duo right now",
            timedelta(minutes=40),
            0,
            counted=False,
            status=EventStatus.in_progress,
        )
        played(users[2], [users[8], users[0]], "minecraft", "Farm build session", timedelta(hours=3), 45)
        played(users[3], [users[0]], "dota2", "Quick turbo, cut short", timedelta(hours=1), 10, counted=False)
        played(users[1], [users[4]], "valorant", "Yesterday's duo", timedelta(hours=27), 40)
        await s.flush()

        m1 = await create_match(s, users[1].id, users[4].id, MatchSource.post_game)
        m2 = await create_match(s, users[6].id, users[10].id, MatchSource.mutual_like)
        await s.flush()
        s.add_all(
            [
                Message(
                    conversation_id=m1.conversation.id, sender_id=users[4].id, body="ok that last clutch was insane"
                ),
                Message(
                    conversation_id=m1.conversation.id,
                    sender_id=users[1].id,
                    body="you called it, I just clicked heads",
                ),
                Message(
                    conversation_id=m1.conversation.id,
                    sender_id=users[4].id,
                    body="same time tomorrow? loser buys coffee",
                ),
                Message(
                    conversation_id=m2.conversation.id, sender_id=users[10].id, body="hi! overcooked survivor here"
                ),
            ]
        )
        await s.commit()

        # Every seed user gets the guide as a first match, so chat and reveal are testable solo.
        for u in users:
            await ensure_guide_match(s, u)
        print(
            f"Seeded {len(USERS)} users + guide + moderator {MODERATOR_EMAIL} (password: {PASSWORD}), "
            f"{len(GAMES)} games, {len(open_events) + 4} events and 2 Teamate Nights."
        )


if __name__ == "__main__":
    asyncio.run(seed())
