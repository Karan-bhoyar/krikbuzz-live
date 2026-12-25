# Krikbuzz Live Backend

## Setup
1. Copy `.env.example` to `.env` and set `JWT_SECRET`.
2. Create PostgreSQL database using the root `docker-compose.yml`.
3. Create a virtual environment and install dependencies.
4. Run `uvicorn src.main:app --reload --port 8000`.

API docs: http://localhost:8000/docs

## Admin account
Public signup always creates `fan`. Promote a local test account manually:
```sql
UPDATE users SET role='admin' WHERE email='you@example.com';
```
Never expose public admin-role selection.

## Important implementation notes
- This starter runs one API process. For multi-instance production, add Redis Pub/Sub fan-out and shared rate-limit storage.
- The demo simulator runs in the API process; run exactly one simulator leader, not one per API worker.
- Ball events are committed before broadcast. WebSocket subscribes before replaying history and drops duplicate sequence numbers.
- AI commentary is generated as a background task and does not delay ball persistence/broadcast.
- Moderation uses deterministic baseline checks plus Gemini when configured. For a production system, add a dedicated policy classifier and human reporting/review.
- The demo simulator currently models a simplified first innings; extend match state and innings transitions for full cricket rules.
