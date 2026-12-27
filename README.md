# Krikbuzz Live

Real-time cricket match centre with a live score, commentary, predictions, fan chat and "Ask the match".

**Stack:** React + Vite, FastAPI, PostgreSQL, native WebSockets, Groq.

## Run locally

```powershell
docker compose up -d postgres
cd backend
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn src.main:app --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Settings in `backend/.env`: `DATABASE_URL`, `JWT_SECRET`, `GROQ_API_KEY`, `CORS_ORIGINS`.

## Admin

Sign up, then run this on the database:

```sql
UPDATE users SET role = 'admin' WHERE email = 'you@example.com';
```

## Tests

```powershell
cd backend
python -m pytest -q
python loadcheck.py http://localhost:8000
```

13 tests pass. Local load test: 50 clients, 14 balls, 0 missed.

## How a reconnecting fan gets missed balls

Every ball has an increasing `seq`. The client reconnects with its last one. The server subscribes it to live events first, replays stored balls after that number, then sends live ones, skipping duplicates and filling gaps.

## How the AI is kept from inventing stats

Answers are calculated from stored balls. The model may only reword them, and the result is rejected if numbers or names change. Questions the data cannot answer are refused. Commentary is checked against the ball and falls back to fixed text.

## What breaks first at 100,000 fans

The single server process holds every socket and the hub is in memory. Clients also request `/status` after each ball, about 40,000 requests a second. Next steps: send the score inside the ball message, then run several instances with Redis pub/sub.

## Not built yet

Redis scaling.

## Offline scorecard (PWA)

The app can be installed. A service worker saves the last score and scorecard and shows them without internet.

## Live demo

- App: https://krikbuzz-live-green.vercel.app
- API: https://krikbuzz-live-iv3p.onrender.com

## Wicket push notifications

Fans can turn on alerts and get a notification for each wicket. Set `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` on the backend.
