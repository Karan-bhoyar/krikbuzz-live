# API contract

- `GET /api/health` -> `{"status":"ok"}`
- `POST /api/auth/signup` -> token + user; public signups always receive `fan`
- `POST /api/auth/login` -> token + user
- `GET /api/matches`
- `GET /api/matches/{id}/balls?since=N` -> ordered balls where seq > N
- `WS /ws?matchId=demo&since=N` -> ball events; chat events share the socket and use `type: chat`
- `POST /api/matches/{id}/predictions` (Bearer) -> prediction
- `GET /api/matches/{id}/leaderboard`
- `POST /api/matches/{id}/chat` (Bearer)
- `POST /api/matches/{id}/ask` (Bearer)
- `POST /api/matches/{id}/simulate` (admin Bearer only)

Prediction buckets are `0-5`, `6-10`, and `11+`; `over` is 1-based.
