from src.routes import insert_ball

BASE = "/api/matches/demo"


def bowl_over():
    balls = []
    while sum(b["isLegal"] for b in balls) < 6:
        balls.append(insert_ball("demo")[1])
    return balls


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_auth(client, signup):
    signup()
    good = {"email": "fan@example.com", "password": "password123"}
    assert client.post("/api/auth/login", json=good).json()["user"]["role"] == "fan"
    bad = {**good, "password": "wrongpass"}
    assert client.post("/api/auth/login", json=bad).status_code == 401


def test_simulate_is_admin_only(client, signup):
    url, body = f"{BASE}/simulate", {"count": 1}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body, headers=signup()).status_code == 403


def test_balls_since_and_websocket_replay(client):
    bowl_over()
    seqs = [b["seq"] for b in client.get(f"{BASE}/balls?since=2").json()["balls"]]
    assert seqs == list(range(3, 3 + len(seqs)))
    with client.websocket_connect("/ws?matchId=demo&since=2") as ws:
        got = [ws.receive_json() for _ in seqs]
    assert [m["seq"] for m in got] == seqs
    assert all(m["type"] == "ball" for m in got)


def test_prediction_is_single_and_scored(client, signup):
    auth = signup()
    pick = {"innings": 1, "over": 1, "bucket": "6-10"}
    url = f"{BASE}/predictions"
    assert client.post(url, json=pick, headers=auth).status_code == 200
    assert client.post(url, json=pick, headers=auth).status_code == 409
    runs = sum(b["totalRuns"] for b in bowl_over())
    expected = 10 if 6 <= runs <= 10 else 3
    board = client.get(f"{BASE}/leaderboard").json()["leaderboard"]
    assert board[0]["points"] == expected


def test_chat_rate_limit_and_moderation(client, signup):
    auth = signup()
    codes = [client.post(f"{BASE}/chat", json={"text": "Go India"}, headers=auth).status_code
             for _ in range(6)]
    assert codes == [200] * 5 + [429]
    other = signup("other@example.com")
    res = client.post(f"{BASE}/chat", json={"text": "you idiot"}, headers=other)
    assert res.status_code == 422


def test_ask_refuses_unknown_facts(client, signup):
    bowl_over()
    res = client.post(f"{BASE}/ask", json={"question": "What is Kohli's career average?"},
                      headers=signup())
    assert "won't guess" in res.json()["answer"]


def test_summary_is_empty_at_start(client):
    assert client.get(f"{BASE}/summary").json() == {"summary": None, "highlights": []}
