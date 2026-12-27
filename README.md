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

The live demo runs one server process, which holds every socket. Clients also request `/status` after each ball, about 40,000 requests a second. Next steps: send the score inside the ball message, then run several instances (Redis pub/sub support is built and tested locally).



## Offline scorecard (PWA)

The app can be installed. A service worker saves the last score and scorecard and shows them without internet.

## Live demo

- App: https://krikbuzz-live-green.vercel.app
- API: https://krikbuzz-live-iv3p.onrender.com

## Wicket push notifications

Fans can turn on alerts and get a notification for each wicket. Set `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` on the backend.

## Scaling with Redis

Set `REDIS_URL` on each server. Pub/sub shares balls, commentary and chat, one server runs the simulator, and the chat rate limit is shared. Tested locally with 2 servers and 50 clients: every client got the same balls (`python clustercheck.py`).

## Test login

- Fan: `judge@krikbuzz.test` / `KrikFan@2026`

## Feature status

| Feature | Status |
|---|---|
| M1 Auth and roles | Done |
| M2 Live feed and scoreboard | Done |
| M3 Realtime and reconnect replay | Done |
| M4 Predictions and leaderboard | Done |
| M5 Chat, rate limit, moderation | Done |
| M6 AI commentary and Ask | Done. Commentary uses fixed text when nobody is watching or the free LLM limit is reached |
| M7 Mobile UI and accessibility | Done |
| G1 Redis scaling | Done, tested locally with 2 servers |
| G2 Innings summary | Done |
| Bonus: push, offline PWA, voice Ask | Done |

## AI usage log

- Claude: wrote and changed code for UI designs, offline PWA, push notifications, Redis scaling, voice Ask and check scripts; helped with debugging and README text.
- My part: ran the commands, deployed to Render and Vercel, and tested the live app.
- In the app: an LLM writes commentary, answers match questions and moderates chat.
