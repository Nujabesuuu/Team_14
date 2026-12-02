# Контракт: API (REST + WebSocket)

> **КТ4, крок 3.** Специфікація взаємодії клієнта і сервера під 19 історій MVP: шляхи, методи, вхідні дані, відповіді, коди успіху й помилок.
> Машинна версія того, що вже реалізовано: [openapi.json](openapi.json) (експорт з `GET /openapi.json`), інтерактивно — http://localhost:8000/docs.
> Формат помилок і повний каталог кодів: [errors.md](errors.md). Схема даних: [data-schema.md](data-schema.md).
> Статус: ✅ реалізовано й покрито тестами · 🆕 контракт зафіксовано, реалізація разом з історією на КТ5 · ✏️ ендпоінт є, контракт змінюється.

## Домовленості

| Що | Правило |
|---|---|
| Базовий шлях | `/api/v1` (у dev клієнт ходить через проксі Vite: `http://localhost:5173/api/v1`) |
| Формат | JSON, `Content-Type: application/json`; завантаження фото — `multipart/form-data` |
| Автентифікація | `Authorization: Bearer <JWT>` на всіх ендпоінтах, крім `/health*`, `/auth/*`, `/games`. Без токена → `401 UNAUTHORIZED` ([ADR-0008](../adr/0008-jwt-auth.md)) |
| Ідентифікатори | UUID рядком: `"3f2b…"` |
| Час | ISO 8601 з часовим поясом: `"2026-10-30T18:00:00Z"` |
| Помилки | Завжди `{ "code": "...", "detail": "..." }` ([ADR-0009](../adr/0009-rest-api-error-envelope.md)) |
| Успіх | `200` — читання й дії над ресурсом, `201` — створено, `204` — без тіла |
| Публічний користувач | Об'єкт `PublicUser` — те, що інші бачать про людину. Без email, дати народження і (🆕) без URL фото |

### Спільні об'єкти

```jsonc
// PublicUser
{ "id": "uuid", "display_name": "Nika", "age": 22, "avatar_key": "duelist",
  "accent_color": "#E60012", "is_premium": false,
  "photo_url": "/media/…",       // ✅ зараз; ✏️ прибирається (ADR-0010)
  "has_photo": true,             // 🆕
  "photo_stage": 0 }             // 🆕 0–3: на якій стадії глядач бачить це фото

// Event
{ "id": "uuid", "host": PublicUser, "game": Game, "kind": "squad", "title": "Duo to Diamond tonight",
  "starts_at": "…", "max_slots": 2, "status": "open", "participants": [PublicUser],
  "is_host": true, "is_participant": true, "created_at": "…",
  "is_official": false,           // Teamate Night (US-05)
  "started_at": null, "finished_at": null, "counted_at": null,   // ✅ КТ6 (US-07)
  "confirmations": 0, "confirmed_by_me": false,                 // ✅ КТ6
  "feedback_closes_at": null }                                  // ✅ КТ6: counted_at + 24 год

// Match
{ "id": "uuid", "other": PublicUser, "source": "post_game", "conversation_id": "uuid",
  "reveal": { "my_stage": 1, "their_stage": 1, "my_consent": false, "their_consent": false,
              "early_request_from_me": false, "early_request_from_them": false },
  "compatibility": 41, "last_message": Message | null, "created_at": "…",
  "opener_hint": "You just played Overcooked 2 together. Rematch?" }   // null після першого повідомлення (US-15)
```

---

## Службові (Walking Skeleton)

| Метод | Шлях | Auth | Відповідь 200 | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/health` | — | `{"status": "ok"}` | | ✅ |
| GET | `/health/db` | — | `{"status": "ok", "database": "sqlite" \| "postgresql"}` — виконано `SELECT 1` | `503 DB_UNAVAILABLE` | ✅ |

## Крок 1. Профіль без фото

### US-01 · Реєстрація 18+ і вхід

| Метод | Шлях | Тіло запиту | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/auth/register` | `{email, password (8–128), display_name (2–40), birth_date: "YYYY-MM-DD"}` | `201 {access_token, token_type: "bearer", user: Account}`; створює порожній профіль | `409 EMAIL_TAKEN`, `422 TOO_YOUNG` (поріг 18, КТ6; перевіряється до пошуку email), `422 VALIDATION_ERROR` | ✅ |
| POST | `/auth/login` | `{email, password}` | `200 {access_token, token_type, user}` | `401 INVALID_CREDENTIALS`, `403 ACCOUNT_BANNED` | ✅ |
| GET | `/me` | — | `200 {user: Account, profile: Profile}` | `401 UNAUTHORIZED` | ✅ |

`Account = {id, email, display_name, age, is_premium, role: "user" | "moderator"}` — бачить лише власник. За `role` клієнт лише показує чи ховає вхід у чергу модерації; права перевіряє сервер.

Акаунт, заблокований рішенням модератора, на **будь-який** авторизований запит отримує `403 ACCOUNT_BANNED` (US-10). Клієнт у відповідь завершує сесію.

### US-02, US-18, US-03 · Ігрова ДНК, маска, «Побачення»

| Метод | Шлях | Тіло запиту | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/games` | — | `200 [Game]`, `Game = {id, name, slug, is_chill, cover_color}` | | ✅ |
| PUT | `/me` | Часткове оновлення: `{bio?, avatar_key?, accent_color?, modes?: Mode[], role?, playstyle?, comms?, schedule?, toxicity_tolerance? (1–5), timezone?, games?: [{game_id, rank?}], display_name?}` | `200 {user, profile}`; `profile.onboarded` стає `true` після ≥ 1 гри, ролі й режиму | `422 UNKNOWN_GAME`, `422 DATING_REQUIRES_18`, `422 VALIDATION_ERROR` | ✅ |

### US-04 · Приховане фото

| Метод | Шлях | Тіло запиту | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/me/photo` | multipart `file`: jpeg/png/webp ≤ 5 МБ | `200 {photo_url}` ✏️ → `200 {has_photo: true}`; сервер видаляє EXIF і робить розмиті копії | `422 UNSUPPORTED_PHOTO`, `422 PHOTO_TOO_LARGE` | ✅ ✏️ |
| GET | `/photos/{user_id}` | — | `200 image/jpeg`, `Cache-Control: private, no-store`. Власник — оригінал; метч — копія своєї стадії | `404 PHOTO_NOT_FOUND` для незнайомця, заблокованого, або якщо фото немає (не розкриваємо факт існування) | 🆕 |

## Крок 2. Знаходить гру

### US-05 · Стрічка івентів (разом з Teamate Nights)

| Метод | Шлях | Параметри | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/events` | `game_id?`, `kind?`, `status?`, `mine?=true` | `200 [Event]`: за замовчуванням сьогоднішні й пізніші `open`/`full` плюс `in_progress`, найближчі зверху; з `mine=true` — усі мої, останні зверху; без івентів людей, з якими є блокування; Game Date лише для 18+ з «Побаченням». `is_official = true` — Teamate Night, офіційний вечір команди (ставить лише seed, ендпоінта для цього немає) | | ✅ |
| GET | `/events/{id}` | — | `200 Event` | `404 EVENT_NOT_FOUND` | ✅ |

### US-19 · Створити івент

| Метод | Шлях | Тіло запиту | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/events` | `{game_id, kind?: "squad" \| "game_date", title (3–80), starts_at, max_slots? (2–10)}` | `201 Event`; хост — перший учасник | `422 UNKNOWN_GAME`, `422 GAME_DATE_REQUIRES_CHILL_GAME`, `422 GAME_DATE_REQUIRES_DATING_MODE`, `422 STARTS_IN_PAST` (КТ6; час без поясу вважається UTC), `422 VALIDATION_ERROR` | ✅ |

### US-06 · Приєднатися

| Метод | Шлях | Успіх | Помилки | Статус |
|---|---|---|---|---|
| POST | `/events/{id}/join` | `200 Event`; учасникам надсилається WS `event.updated` | `409 EVENT_FULL`, `409 EVENT_NOT_OPEN`, `409 ALREADY_JOINED`, `403 EVENT_NOT_VISIBLE` — і коли івент не для цієї людини, і коли між нею та **будь-ким із записаних** (не лише хостом) є блокування в будь-який бік: заблокований не має дізнатися причину (NEVER-05) | ✅ |
| POST | `/events/{id}/leave` | `200 Event` | `409 HOST_CANNOT_LEAVE`, `409 EVENT_STARTED`, `409 NOT_PARTICIPANT` | ✅ |

## Крок 3. Грає разом

### US-07 · Старт, завершення і підтвердження гри

| Метод | Шлях | Тіло | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/events/{id}/start` | — | `200 Event`, `status = in_progress`, `started_at` | `403 HOST_ONLY`, `409 INVALID_TRANSITION` | ✅ |
| POST | `/events/{id}/finish` | — | `200 Event`, `status = finished`, `finished_at`. Якщо хост не завершив, сервер завершує івент з `finished_at = started_at + 3 год` під час першого читання (`GET /events`, `GET /events/{id}` чи будь-яка дія з ним) і надсилає учасникам WS `event.updated` (A-09: без планувальника) | `403 HOST_ONLY`, `409 INVALID_TRANSITION` | ✅ |
| POST | `/events/{id}/cancel` | — | `200 Event`, `status = cancelled` | `403 HOST_ONLY`, `409 INVALID_TRANSITION` | ✅ |
| POST | `/events/{id}/confirm` | — | `200 Event` з `confirmations`, `confirmed_by_me = true`; коли ≥ 2 підтвердження і гра тривала ≥ 15 хв — `counted_at` заповнюється, учасникам WS `event.updated` | `403 NOT_PARTICIPANT`, `409 EVENT_NOT_FINISHED`, `409 ALREADY_CONFIRMED` (і при подвійному натисканні). Підтвердження гри коротшої за 15 хв приймається, але гру не зараховує. Підтвердження рахуються з бази, тож два одночасні підтвердження теж зараховують гру | ✅ КТ6 |

### US-08 · Заблокувати

| Метод | Шлях | Тіло | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/blocks` | `{user_id}` | `204`. Якщо обоє записані на той самий івент, що ще не почався, одного з них виписують (див. нижче); іншим учасникам — WS `event.updated` | `422 CANNOT_BLOCK_SELF`. Повторне блокування ідемпотентне — теж `204` | ✅ |

Хто виходить зі спільного майбутнього івенту (BR-22): **заблокований**. Якщо заблокований — хост цього івенту, хоста виписати не можна, тож виходить той, хто заблокував: він сам вирішив не перетинатися з цією людиною. Івенти, що вже почались або завершились, не змінюються: це історія гри і доказ для скарги.

### US-09 · Поскаржитись

| Метод | Шлях | Тіло | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| POST | `/reports` | `{reported_id, context: "event" \| "chat" \| "photo", context_id, reason: ReportReason, comment? (≤ 500)}`. `context_id` — id івенту, розмови або метчу відповідно | `201 MyReport` зі `status: "new"` | `422 CANNOT_REPORT_SELF`, `422 REPORT_CONTEXT_INVALID`, `409 ALREADY_REPORTED`, `422 VALIDATION_ERROR` (нема причини, коментар > 500) | ✅ |
| GET | `/reports/mine` | — | `200 [MyReport]`, новіші зверху — скаржник бачить, що скаргу розглянуто | | ✅ |

`MyReport = {id, reported: PublicUser, context, reason, status, created_at, decided_at}`. Автора скарги не містить жодна відповідь, доступна не модератору (NEVER-06).

Правила подання:

- Поскаржитись можна лише на людину зі спільного контексту: обоє — учасники цього івенту, або обоє — сторони цієї розмови чи метчу. Інакше `REPORT_CONTEXT_INVALID`. Той самий код повертається, коли `context_id` або `reported_id` не існує: сервер не підтверджує існування чужих івентів, розмов і акаунтів.
- Одна нерозглянута скарга на пару «хто → на кого» в межах одного контексту. Повтор — `ALREADY_REPORTED`, щоб чергу не можна було засипати дублікатами.
- Блокування не заважає поскаржитись: скарга після блокування — звичайний сценарій.
- Обмеження MVP: для `context = event` рахуються **поточні** учасники. На людину, яка вийшла з лобі до старту, з цього івенту поскаржитись уже не можна (журналу участі немає, прогалина G-11).

### US-10 · Рішення модератора

| Метод | Шлях | Тіло / параметри | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/moderation/reports` | `status?`: `new` \| `dismissed` \| `warned` \| `banned`; без параметра — усі | `200 [ModerationReport]`, новіші зверху | `403 MODERATOR_ONLY` | ✅ |
| POST | `/moderation/reports/{id}/decision` | `{decision: "dismissed" \| "warned" \| "banned"}` | `200 ModerationReport` з `status`, `moderator`, `decided_at` | `403 MODERATOR_ONLY`, `403 REPORT_CONFLICT_OF_INTEREST`, `404 REPORT_NOT_FOUND`, `409 REPORT_ALREADY_DECIDED`, `422 VALIDATION_ERROR` | ✅ |

```jsonc
// ModerationReport — бачить лише модератор
{ "id": "uuid", "reporter": PublicUser, "reported": PublicUser,
  "context": "chat", "context_id": "uuid",
  "context_label": "Chat between Nika and Danylo",   // івент: «Valorant · Yesterday's duo»; фото: «Photo of Danylo»
  "reason": "harassment", "comment": "…" | null,
  "status": "new", "created_at": "…",
  "decided_at": null, "moderator": PublicUser | null }
```

У `ModerationReport` поле `photo_url` усіх трьох людей завжди `null`: для рішення вистачає імені, віку й маски, а фото підкоряється правилам розкриття.

Модератор не ухвалює рішення за скаргою, яку подав сам або яка подана на нього: `403 REPORT_CONFLICT_OF_INTEREST`, скаргу розглядає інший модератор. Одночасні рішення двох модераторів: перше зберігається, друге отримує `409 REPORT_ALREADY_DECIDED`.

Наслідки рішення `banned` (в одній транзакції з рішенням):

- `users.banned_at` заповнюється; вхід і будь-який запит цього акаунта → `403 ACCOUNT_BANNED`, його WebSocket-з'єднання закриваються;
- його івенти, що ще не почались, скасовуються (`cancelled`), а з чужих івентів, що не почались, його виписують (учасникам — WS `event.updated`);
- він зникає з Discover, зі списку вхідних лайків і зі списків метчів інших людей; `GET /matches/{id}` з ним → `404 MATCH_NOT_FOUND`;
- розмова з ним закривається: читання й відправка → `403 BLOCKED`;
- свайп на нього → `404 USER_NOT_FOUND`; його відповідь «Зіграємо ще?» більше не дає метчу, а зі списку оцінювання він зникає;
- повторне рішення `banned` за іншою скаргою не змінює час першого блокування.

`warned` і `dismissed` лише фіксуються в скарзі: автоматичних санкцій у MVP немає (рішення №5 після КТ2 — ручна черга). Модератором стає акаунт з `users.role = moderator`; роль призначає команда (seed: `mod@teamate.dev`).

## Крок 4. Таємно обирає «ближче»

### US-11, US-12 · «Зіграємо ще?» і метч

| Метод | Шлях | Тіло | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/events/{id}/feedback` | — | `200 {pending: [PublicUser], done: [uuid], closer_allowed: {user_id: bool}}`: для кожного партнера з `pending`, чи «Побачення» ввімкнено в обох. Про відповідь партнера нічого не каже. У `pending` немає забанених модератором і тих, з ким є блокування в будь-який бік (BR-21) | `403 NOT_PARTICIPANT`, `409 EVENT_NOT_FINISHED` (ще не завершено), `409 GAME_NOT_COUNTED` (завершено, але не зараховано) | ✅ КТ6 |
| POST | `/events/{id}/feedback` | `{to_user_id, answer: "again" \| "closer" \| "no"}` | `200 {match_created: bool, match_id: uuid \| null}`; при взаємному `closer` — WS `match.new` обом. Одностороння відповідь нікому не надсилається | Ті самі, що в GET, плюс `409 FEEDBACK_WINDOW_CLOSED` (від `counted_at + 24 год 0 хв`), `422 NOT_A_TEAMMATE`, `409 ALREADY_RATED`, `422 CLOSER_REQUIRES_DATING` (за поточними налаштуваннями обох на момент відповіді). Відповідь про забаненого або про людину, з якою є блокування, не зберігається і дає звичайне `200 {match_created: false}`: окремий код видав би блокування (NEVER-05). Одночасне взаємне «ближче» дає один метч: обидва отримують `match_created: true` з тим самим `match_id`, WS `match.new` надсилається один раз | ✅ КТ6 |
| GET | `/matches` | — | `200 [Match]` | | ✅ |
| GET | `/matches/{id}` | — | `200 Match` | `403 NOT_YOUR_MATCH`, `404 MATCH_NOT_FOUND` | ✅ |

### US-13 · Свайпи

| Метод | Шлях | Тіло / параметри | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/discover` | `mode = duo \| friends \| dating` | `200 {cards: [DiscoverCard] (≤ 20), rights_left: int \| null}`; `DiscoverCard = {user: PublicUser, bio, modes, role, playstyle, comms, schedule, games, compatibility}`; ✏️ фото не віддається (стадія 0 — лише маска) | `422 MODE_NOT_ENABLED` | ✅ ✏️ |
| POST | `/swipes` | `{to_user_id, direction: "left" \| "right"}` | `200 {match_created, match_id, rights_left}` | `429 SWIPE_LIMIT`, `409 ALREADY_SWIPED`, `422 NO_SHARED_MODE`, `422 CANNOT_SWIPE_SELF`, `403 BLOCKED`, `404 USER_NOT_FOUND` | ✅ |

## Крок 5. Пише першою

### US-14, US-15 · Чат і підказка першого повідомлення

| Метод | Шлях | Тіло / параметри | Успіх | Помилки | Статус |
|---|---|---|---|---|---|
| GET | `/conversations/{id}/messages` | `before?: datetime`, `limit? (1–100, за замовчуванням 50)` | `200 [Message]` хронологічно; `Message = {id, conversation_id, sender_id, body, created_at}` | `403 NOT_YOUR_CONVERSATION`, `403 BLOCKED`, `404 CONVERSATION_NOT_FOUND` | ✅ |
| POST | `/conversations/{id}/messages` | `{body}` (1–2000 після обрізання) | `201 Message`; обом WS `message.new`. Основний шлях — WS `message.send`, це HTTP-фолбек | `422 EMPTY_MESSAGE`, `422 MESSAGE_TOO_LONG`, `403 BLOCKED` | ✅ |
| — | `Match.opener_hint` | — | Рядок з назвою гри з останньої **зарахованої** спільної гри пари; якщо такої немає — спільна улюблена гра з ДНК (за алфавітом, щоб обоє бачили однакову); якщо й такої немає — загальна фраза. `null`, щойно в розмові є хоч одне повідомлення. Приходить у `GET /matches`, `GET /matches/{id}` і WS `match.new` | | ✅ |

## Крок 6. Показує фото

### US-16, US-17 · Стадії і згода

| Метод | Шлях | Успіх | Помилки | Статус |
|---|---|---|---|---|
| POST | `/matches/{id}/reveal/consent` | `200 Match`; якщо згода обох — `stage = 3` для обох; іншій стороні WS `reveal.updated` | `403 NOT_YOUR_MATCH`, `404 MATCH_NOT_FOUND` | ✅ |
| GET | `/photos/{user_id}` | Див. US-04: стадія 1 — сильне розмиття, 2 — легке, 3 — оригінал | `404 PHOTO_NOT_FOUND` | 🆕 |

Стадія 2 настає автоматично, коли пара з метчем отримує ще одну зараховану спільну гру (WS `reveal.updated`).

## Поза MVP (вже є в прототипі, контракт не змінюється)

| Метод | Шлях | Що робить | Помилки |
|---|---|---|---|
| POST | `/me/premium` | `{enabled}` — імітація Teamate+ | |
| POST | `/swipes/undo` | `204`, скасувати останній свайп | `402 PREMIUM_REQUIRED`, `404 NOTHING_TO_UNDO` |
| GET | `/likes/incoming` | `200 [DiscoverCard]` — хто лайкнув (лише свайпи, не відповіді після гри) | `402 PREMIUM_REQUIRED` |
| POST | `/matches/{id}/reveal/early-request` | Запит на раннє розкриття | `402 PREMIUM_REQUIRED` |
| POST | `/matches/{id}/reveal/early-accept` | Прийняти запит → стадія 3 | `409 NO_EARLY_REQUEST` |

---

## WebSocket `/api/v1/ws?token=<JWT>`

Одне з'єднання на вкладку; усі з'єднання користувача отримують його події. Невалідний токен → закриття з кодом `4401`, заблокований акаунт → `4403`. Клієнт перепідключається з експоненційною затримкою ([ADR-0004](../adr/0004-in-memory-ws-hub.md)).

**Клієнт → сервер**

```json
{ "type": "message.send", "conversation_id": "uuid", "body": "gg" }
{ "type": "ping" }
```

**Сервер → клієнт**

| `type` | Коли | Payload | Історії |
|---|---|---|---|
| `message.new` | Нове повідомлення в моїй розмові | `message` | US-14 |
| `match.new` | Створено метч (взаємне `closer` або взаємний лайк) | `match` | US-12, US-13 |
| `reveal.updated` | Згода, ранній запит або стадія 2 після спільної гри | `match` | US-16, US-17 |
| `event.updated` | Будь-яка зміна івенту, де я учасник (зокрема 🆕 підтвердження і зарахування) | `event` | US-06, US-07 |
| `pong` | Відповідь на `ping` | — | |
| `error` | Невідомий тип, чужа розмова або помилка з REST | `code`, `detail` | |

---

## Трасування: історія → ендпоінти

| Історія | Ендпоінти | Готовність |
|---|---|---|
| US-01 | `POST /auth/register`, `POST /auth/login`, `GET /me` | ✅, ✏️ поріг 18 |
| US-02 | `GET /games`, `PUT /me` | ✅ |
| US-18 | `PUT /me {avatar_key}` | ✅, ✏️ default `duelist` |
| US-03 | `PUT /me {modes}` | ✅ |
| US-04 | `POST /me/photo`, `GET /photos/{user_id}` | ✏️ 🆕 |
| US-05 | `GET /events`, `GET /events/{id}` | ✅ |
| US-06 | `POST /events/{id}/join`, `/leave` | ✅ |
| US-19 | `POST /events` | ✅, `STARTS_IN_PAST` (КТ6) |
| US-07 | `/start`, `/finish`, `/cancel`, `POST /events/{id}/confirm` | ✅ (КТ6) |
| US-08 | `POST /blocks` | ✅ |
| US-09 | `POST /reports`, `GET /reports/mine` | ✅ |
| US-10 | `GET /moderation/reports`, `POST /moderation/reports/{id}/decision`, `403 ACCOUNT_BANNED` | ✅ |
| US-11 | `GET`, `POST /events/{id}/feedback` | ✅, 24 год і «Побачення» (КТ6) |
| US-12 | `POST /events/{id}/feedback` → `match.new`, `GET /matches` | ✅ |
| US-13 | `GET /discover`, `POST /swipes` | ✅, ✏️ без фото |
| US-14 | `GET`/`POST /conversations/{id}/messages`, WS `message.send` | ✅ |
| US-15 | `Match.opener_hint` | ✅ |
| US-16 | `GET /photos/{user_id}`, WS `reveal.updated` | 🆕 |
| US-17 | `POST /matches/{id}/reveal/consent` | ✅ |
