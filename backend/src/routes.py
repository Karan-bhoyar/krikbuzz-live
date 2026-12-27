import asyncio
import random
import re
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .ai_service import moderate_message, rephrase_grounded_answer
from .database import SessionLocal, get_db
from .models import Ball, ChatMessage, Commentary, Match, Prediction, User
from .realtime import hub
from .schemas import AskIn, ChatIn, LoginIn, PredictionIn, SignupIn, SimulateIn
from .security import (create_token, get_current_user, hash_password,
                       require_admin, verify_password)
from .services import create_ai_commentary, detailed_scorecard
from .summary import build_summary
from .push import router as push_router, send_wicket

router = APIRouter()      # mounted under /api
ws_router = APIRouter()   # mounted at the root, so the socket is /ws

router.include_router(push_router)

DEMO_MATCH_ID = "demo"
MAX_OVERS = 20
MAX_WICKETS = 10
MAX_LEGAL_BALLS = MAX_OVERS * 6
CHAT_LIMIT = 5
CHAT_WINDOW_SECONDS = 10

TEAM_1 = "India"
TEAM_2 = "Australia"
TEAM_PLAYERS = {
    TEAM_1: ["Rohit Sharma", "Shubman Gill", "Virat Kohli", "Shreyas Iyer",
             "KL Rahul", "Hardik Pandya", "Ravindra Jadeja", "Axar Patel",
             "Jasprit Bumrah", "Kuldeep Yadav", "Mohammed Siraj"],
    TEAM_2: ["Travis Head", "David Warner", "Mitchell Marsh", "Steve Smith",
             "Glenn Maxwell", "Josh Inglis", "Marcus Stoinis", "Pat Cummins",
             "Mitchell Starc", "Adam Zampa", "Josh Hazlewood"],
}
BUCKETS = ["0-5", "6-10", "11+"]

# (batter_runs, extras, is_wicket, is_legal), weight
OUTCOMES = [
    ((0, 0, False, True), 25), ((1, 0, False, True), 25),
    ((2, 0, False, True), 10), ((3, 0, False, True), 3),
    ((4, 0, False, True), 12), ((6, 0, False, True), 5),
    ((0, 1, False, False), 8), ((0, 0, True, True), 4),
]

chat_windows = defaultdict(deque)
recent_balls = deque(maxlen=200)
known_matches = set()
summary_cache = {}
ball_lock = asyncio.Lock()
background_tasks: set[asyncio.Task] = set()


# ---------- innings and game helpers ----------
# The demo loops forever. The database stores an ever-increasing innings number
# (1, 2 = game 1; 3, 4 = game 2; ...). The API shows innings 1 or 2.

def relative_innings(innings: int) -> int:
    return (innings - 1) % 2 + 1


def game_number(innings: int) -> int:
    return (innings + 1) // 2


def absolute_innings(game: int, innings: int) -> int:
    return (game - 1) * 2 + innings


def batting_team(innings: int) -> str:
    return TEAM_1 if relative_innings(innings) == 1 else TEAM_2


def get_innings_balls(db: Session, match_id: str, innings: int):
    return (db.query(Ball)
            .filter(Ball.match_id == match_id, Ball.innings == innings)
            .order_by(Ball.seq).all())


def latest_innings(db: Session, match_id: str) -> int:
    return db.query(func.max(Ball.innings)).filter(Ball.match_id == match_id).scalar() or 1


def totals(balls) -> dict:
    runs = sum(b.total_runs for b in balls)
    wickets = sum(1 for b in balls if b.is_wicket)
    legal = sum(1 for b in balls if b.is_legal)
    return {
        "runs": runs,
        "wickets": wickets,
        "legal_balls": legal,
        "overs": f"{legal // 6}.{legal % 6}",
        "run_rate": round(runs * 6 / legal, 2) if legal else 0.0,
    }


def target_for(db: Session, match_id: str, innings: int) -> Optional[int]:
    if relative_innings(innings) == 1:
        return None
    return totals(get_innings_balls(db, match_id, innings - 1))["runs"] + 1


def is_finished(score: dict, target: Optional[int]) -> bool:
    return (score["wickets"] >= MAX_WICKETS
            or score["legal_balls"] >= MAX_LEGAL_BALLS
            or (target is not None and score["runs"] >= target))


def open_over(db: Session, match_id: str) -> tuple[int, int]:
    """The only over that can be predicted now: (absolute innings, over)."""
    innings = latest_innings(db, match_id)
    balls = get_innings_balls(db, match_id, innings)
    if is_finished(totals(balls), target_for(db, match_id, innings)):
        return innings + 1, 1
    over = balls[-1].over_no + 1 if balls else 1
    if over > MAX_OVERS:
        return innings + 1, 1
    return innings, over


def match_state(db: Session, match: Match) -> dict:
    innings = latest_innings(db, match.id)
    score = totals(get_innings_balls(db, match.id, innings))
    target = target_for(db, match.id, innings)
    completed = is_finished(score, target)
    result = None
    if completed and target is not None:
        if score["runs"] >= target:
            result = f"{TEAM_2} won by {MAX_WICKETS - score['wickets']} wickets"
        elif score["runs"] == target - 1:
            result = "Match tied"
        else:
            result = f"{TEAM_1} won by {target - 1 - score['runs']} runs"
    next_innings, next_over = open_over(db, match.id)
    return {
        "id": match.id,
        "title": match.title,
        "teamA": match.team_a,
        "teamB": match.team_b,
        "status": match.status,
        "game": game_number(innings),
        "innings": relative_innings(innings),
        "battingTeam": batting_team(innings),
        "target": target,
        "completed": completed,
        "result": result,
        "nextOver": {"innings": relative_innings(next_innings), "over": next_over},
        **score,
    }


def require_match(db: Session, match_id: str) -> Match:
    match = db.get(Match, match_id)
    if not match:
        raise HTTPException(404, "Match not found")
    return match


# ---------- serialization ----------

def user_payload(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


def ball_payload(ball: Ball) -> dict:
    return {
        "type": "ball",
        "seq": ball.seq,
        "matchId": ball.match_id,
        "game": game_number(ball.innings),
        "innings": relative_innings(ball.innings),
        "over": ball.over_no,
        "ball": ball.ball_in_over,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "runs": ball.batter_runs,
        "extras": ball.extras,
        "totalRuns": ball.total_runs,
        "isWicket": ball.is_wicket,
        "isLegal": ball.is_legal,
        "commentary": ball.commentary,
    }


def load_balls(match_id: str, after: int, before: Optional[int] = None) -> list[dict]:
    """Uses a short-lived session, so no socket ever holds a DB connection."""
    with SessionLocal() as db:
        query = db.query(Ball).filter(Ball.match_id == match_id, Ball.seq > after)
        if before is not None:
            query = query.filter(Ball.seq < before)
        return [ball_payload(b) for b in query.order_by(Ball.seq).all()]


# ---------- ball simulator ----------

def current_striker(balls, players) -> str:
    striker, other, upcoming, legal = 0, 1, 2, 0
    for ball in balls:
        if ball.is_wicket:
            striker, upcoming = upcoming, upcoming + 1
        if ball.batter_runs % 2 == 1:      # a wide does not change the strike
            striker, other = other, striker
        if ball.is_legal:
            legal += 1
            if legal % 6 == 0:
                striker, other = other, striker
    return players[striker]


def score_over(db: Session, match_id: str, innings: int, over: int):
    runs = (db.query(func.sum(Ball.total_runs))
            .filter(Ball.match_id == match_id, Ball.innings == innings,
                    Ball.over_no == over).scalar() or 0)
    actual = 0 if runs <= 5 else 1 if runs <= 10 else 2
    pending = db.query(Prediction).filter(
        Prediction.match_id == match_id, Prediction.innings == innings,
        Prediction.over_no == over, Prediction.scored.is_(False))
    for prediction in pending.all():
        distance = abs(BUCKETS.index(prediction.bucket) - actual)
        prediction.points = {0: 10, 1: 3}.get(distance, 0)
        prediction.scored = True


def insert_ball(match_id: str) -> tuple[int, dict]:
    """Creates the next delivery and scores the over in one transaction."""
    with SessionLocal() as db:
        match = db.query(Match).filter(Match.id == match_id).with_for_update().first()
        if not match:
            raise HTTPException(404, "Match not found")
        if match.status != "live":
            if match_id != DEMO_MATCH_ID:
                raise HTTPException(409, "Match is not live")
            match.status = "live"

        innings = latest_innings(db, match_id)
        balls = get_innings_balls(db, match_id, innings)
        if is_finished(totals(balls), target_for(db, match_id, innings)):
            if match_id != DEMO_MATCH_ID and relative_innings(innings) == 2:
                raise HTTPException(409, "Match is over")
            innings, balls = innings + 1, []

        legal = totals(balls)["legal_balls"]
        batting = batting_team(innings)
        bowling = TEAM_2 if batting == TEAM_1 else TEAM_1
        over = legal // 6 + 1
        runs, extras, wicket, is_legal = random.choices(
            [o for o, _ in OUTCOMES], weights=[w for _, w in OUTCOMES])[0]
        last_seq = db.query(func.max(Ball.seq)).filter(Ball.match_id == match_id).scalar() or 0

        ball = Ball(
            match_id=match_id, seq=last_seq + 1, innings=innings, over_no=over,
            ball_in_over=legal % 6 + 1,
            batter=current_striker(balls, TEAM_PLAYERS[batting]),
            bowler=TEAM_PLAYERS[bowling][-5:][(over - 1) % 5],
            batter_runs=runs, extras=extras, total_runs=runs + extras,
            is_wicket=wicket, is_legal=is_legal)
        db.add(ball)
        db.flush()

        score = totals(balls + [ball])
        if (is_legal and score["legal_balls"] % 6 == 0) or is_finished(
                score, target_for(db, match_id, innings)):
            score_over(db, match_id, innings, over)

        # cleanup: innings over
        db.flush()
        done = totals(get_innings_balls(db, match_id, ball.innings))
        if is_finished(done, target_for(db, match_id, ball.innings)):
            score_over(db, match_id, ball.innings, ball.over_no)
            db.query(Prediction).filter(
                Prediction.match_id == match_id, Prediction.innings == ball.innings,
                Prediction.over_no > ball.over_no).delete()
        db.commit()
        db.refresh(ball)
        return ball.id, ball_payload(ball)


async def play_next_ball(match_id: str = DEMO_MATCH_ID) -> dict:
    async with ball_lock:
        ball_id, payload = await asyncio.to_thread(insert_ball, match_id)
        recent_balls.append(payload)
        await hub.publish(match_id, payload)
    if payload["isWicket"]:
        alert = asyncio.create_task(asyncio.to_thread(send_wicket, payload))
        background_tasks.add(alert)
        alert.add_done_callback(background_tasks.discard)
    task = asyncio.create_task(write_commentary(ball_id))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)
    return payload


# ---------- AI commentary (never blocks the feed) ----------

def load_ball(ball_id: int) -> Optional[Ball]:
    with SessionLocal() as db:
        return db.get(Ball, ball_id)


def save_commentary(ball_id: int, line: str):
    with SessionLocal() as db:
        ball = db.get(Ball, ball_id)
        ball.commentary = line
        db.add(Commentary(ball_id=ball.id, match_id=ball.match_id,
                          seq=ball.seq, text=line))
        db.commit()


async def write_commentary(ball_id: int):
    try:
        ball = await asyncio.to_thread(load_ball, ball_id)
        line = await create_ai_commentary(ball)   # no DB connection held here
        await asyncio.to_thread(save_commentary, ball_id, line)
        for item in recent_balls:
            if item["matchId"] == ball.match_id and item["seq"] == ball.seq:
                item["commentary"] = line
        await hub.publish(ball.match_id, {
            "type": "commentary", "seq": ball.seq, "commentary": line})
    except Exception as exc:
        print("Commentary error:", exc)


# ---------- health and auth ----------

@router.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"status": "ok"}


@router.post("/auth/signup")
def signup(data: SignupIn, db: Session = Depends(get_db)):
    user = User(email=data.email.lower().strip(), name=data.name.strip(),
                password_hash=hash_password(data.password), role="fan")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    db.refresh(user)
    return {"token": create_token(user), "user": user_payload(user)}


@router.post("/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower().strip()).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return {"token": create_token(user), "user": user_payload(user)}


# ---------- matches, scores, balls ----------

@router.get("/matches")
def matches(db: Session = Depends(get_db)):
    return [match_state(db, m)
            for m in db.query(Match).order_by(Match.created_at.desc()).all()]


@router.get("/matches/{match_id}/status")
def status(match_id: str, db: Session = Depends(get_db)):
    return match_state(db, require_match(db, match_id))


@router.get("/matches/{match_id}/scorecard")
def scorecard(match_id: str, innings: int = 1, db: Session = Depends(get_db)):
    require_match(db, match_id)
    if innings not in (1, 2):
        raise HTTPException(400, "Innings must be 1 or 2")
    game = game_number(latest_innings(db, match_id))
    card = detailed_scorecard(db, match_id, absolute_innings(game, innings))
    return {**card, "innings": innings}


@router.get("/matches/{match_id}/summary")
async def innings_summary(match_id: str, innings: int = 1, db: Session = Depends(get_db)):
    require_match(db, match_id)
    if innings not in (1, 2):
        raise HTTPException(400, "Innings must be 1 or 2")
    number = absolute_innings(game_number(latest_innings(db, match_id)), innings)
    balls = get_innings_balls(db, match_id, number)
    prefix = ""
    if not balls or not is_finished(totals(balls), target_for(db, match_id, number)):
        number -= 2
        balls = get_innings_balls(db, match_id, number) if number > 0 else []
        prefix = "Last match: "
    db.close()
    if not balls:
        return {"summary": None, "highlights": []}
    key = (match_id, number)
    if key not in summary_cache:
        data = build_summary(batting_team(number), balls)
        data["summary"] = await rephrase_grounded_answer(
            "Summarise this innings.", data["summary"], data.pop("anchors"))
        summary_cache[key] = data
    return {**summary_cache[key], "summary": prefix + summary_cache[key]["summary"]}


@router.get("/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0, limit: int = 0, db: Session = Depends(get_db)):
    if since < 0:
        raise HTTPException(400, "Invalid sequence number")
    require_match(db, match_id)
    if limit > 0:
        latest = db.query(func.max(Ball.seq)).filter(Ball.match_id == match_id).scalar() or 0
        since = max(since, latest - limit)
    db.close()
    return {"balls": load_balls(match_id, since)}


# ---------- websocket ----------

def remember(event: dict):
    """Keeps every server's replay cache up to date."""
    if event["type"] == "ball":
        if not recent_balls or event["seq"] > recent_balls[-1]["seq"]:
            recent_balls.append(event)
    elif event["type"] == "commentary":
        for item in recent_balls:
            if item["seq"] == event["seq"]:
                item["commentary"] = event["commentary"]


hub.on_event = remember


def cached_balls(match_id: str, after: int):
    """Missed balls from memory, or None if the database is needed."""
    items = [b for b in recent_balls if b["matchId"] == match_id]
    if not items or items[0]["seq"] > after + 1:
        return None
    if items[-1]["seq"] - items[0]["seq"] != len(items) - 1:
        return None
    return [b for b in items if b["seq"] > after]


async def stream_events(websocket: WebSocket, match_id: str, last_seq: int, queue):
    async def send_balls(balls):
        nonlocal last_seq
        for payload in balls:
            await websocket.send_json(payload)
            last_seq = payload["seq"]

    # Subscribed already, so nothing published during this replay is lost.
    missed = cached_balls(match_id, last_seq)
    if missed is None:
        missed = await asyncio.to_thread(load_balls, match_id, last_seq)
    await send_balls(missed)

    while True:
        event = await queue.get()
        if event["type"] != "ball":
            await websocket.send_json(event)
        elif event["seq"] > last_seq:
            if event["seq"] > last_seq + 1:
                await send_balls(await asyncio.to_thread(
                    load_balls, match_id, last_seq, event["seq"]))
            await send_balls([event])


async def wait_for_disconnect(websocket: WebSocket):
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


def match_exists(match_id: str) -> bool:
    if match_id in known_matches:
        return True
    with SessionLocal() as db:
        found = db.get(Match, match_id) is not None
    if found:
        known_matches.add(match_id)
    return found


@router.websocket("/ws")       # /api/ws: keep until App.jsx is updated
@ws_router.websocket("/ws")    # /ws: required by the brief
async def websocket_match(websocket: WebSocket, matchId: str, since: int = 0):
    await websocket.accept()
    if since < 0 or not await asyncio.to_thread(match_exists, matchId):
        await websocket.close(code=1008)
        return

    queue = await hub.subscribe(matchId)
    tasks = [
        asyncio.create_task(stream_events(websocket, matchId, since, queue)),
        asyncio.create_task(wait_for_disconnect(websocket)),
    ]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            error = task.exception()
            if error and not isinstance(error, WebSocketDisconnect):
                print("WebSocket error:", error)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await hub.unsubscribe(matchId, queue)


# ---------- predictions and leaderboard ----------

@router.post("/matches/{match_id}/predictions")
def create_prediction(match_id: str, data: PredictionIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    # Same row lock as insert_ball, so an over cannot start while we save.
    match = db.query(Match).filter(Match.id == match_id).with_for_update().first()
    if not match:
        raise HTTPException(404, "Match not found")
    if match.status != "live":
        raise HTTPException(409, "Match is not live")
    if data.innings not in (1, 2) or data.over > MAX_OVERS:
        raise HTTPException(400, "Invalid innings or over")

    innings, over = open_over(db, match_id)
    if data.innings != relative_innings(innings) or data.over != over:
        raise HTTPException(
            409, f"Only innings {relative_innings(innings)}, over {over} is open")

    prediction = Prediction(user_id=user.id, match_id=match_id, innings=innings,
                            over_no=over, bucket=data.bucket)
    db.add(prediction)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You have already predicted this over")
    return {"message": "Prediction saved", "prediction": {
        "innings": data.innings, "over": over, "bucket": data.bucket,
        "points": 0, "scored": False}}


@router.get("/matches/{match_id}/leaderboard")
def leaderboard(match_id: str, db: Session = Depends(get_db)):
    require_match(db, match_id)
    points = func.sum(Prediction.points)
    rows = (db.query(User.id, User.name, points.label("points"))
            .join(Prediction, Prediction.user_id == User.id)
            .filter(Prediction.match_id == match_id)
            .group_by(User.id, User.name)
            .order_by(points.desc(), User.name).limit(50).all())
    return {"leaderboard": [
        {"rank": i, "userId": r.id, "name": r.name, "points": int(r.points)}
        for i, r in enumerate(rows, 1)]}


# ---------- fan chat ----------

def chat_payload(message: ChatMessage) -> dict:
    return {"type": "chat", "id": message.id, "userId": message.user_id,
            "name": message.user_name, "text": message.text,
            "createdAt": message.created_at.isoformat()}


@router.get("/matches/{match_id}/chat")
def chat_history(match_id: str, db: Session = Depends(get_db)):
    require_match(db, match_id)
    rows = (db.query(ChatMessage).filter(ChatMessage.match_id == match_id)
            .order_by(ChatMessage.id.desc()).limit(50).all())
    return {"messages": [chat_payload(m) for m in reversed(rows)]}


@router.post("/matches/{match_id}/chat")
async def send_chat(match_id: str, data: ChatIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    require_match(db, match_id)
    user_id, user_name = user.id, user.name
    db.close()   # do not hold a DB connection while the LLM is moderating

    text = data.text.strip()
    if not text:
        raise HTTPException(422, "Message cannot be empty")

    if hub.redis and not await hub.allow(user_id):
        raise HTTPException(429, "Maximum 5 messages per 10 seconds")
    window, now = chat_windows[user_id], time.monotonic()
    while window and now - window[0] >= CHAT_WINDOW_SECONDS:
        window.popleft()
    if not hub.redis and len(window) >= CHAT_LIMIT:
        raise HTTPException(429, "Maximum 5 messages per 10 seconds")
    window.append(now)

    if not await moderate_message(text):
        raise HTTPException(422, "Message blocked by moderation")

    message = ChatMessage(match_id=match_id, user_id=user_id,
                          user_name=user_name, text=text)
    db.add(message)
    db.commit()
    db.refresh(message)
    event = chat_payload(message)
    await hub.publish(match_id, event)
    return event


# ---------- ask the match ----------

REFUSAL = "I can't answer that from this match's data, so I won't guess."

# A question with any other word (an unknown player, a year, "career") is refused.
ASK_WORDS = set("""
a an the is are was were be been has have had do does did of in on at by for to
so far now current currently right this match game innings team what whats who
whos how many much tell me show please and they we their our
score scored scorer scoring scores total run runs rate top highest most best
wicket wickets taken taker took fallen down lost last bowler batter batsman
out dismissed four fours six sixes hit need needed needs required target chase
win chasing over overs ball balls made got gets
""".split())


def find_player(question: str) -> tuple[Optional[str], str]:
    names = [n for players in TEAM_PLAYERS.values() for n in players]
    for name in names:
        parts = name.lower().split()
        for alias in (" ".join(parts), parts[-1], parts[0]):
            if alias in ("josh", "mitchell"):   # shared first names
                continue
            pattern = rf"\b{alias}\b"
            if re.search(pattern, question):
                return name, re.sub(pattern, " ", question)
    return None, question


def answer_question(db: Session, match_id: str, question: str) -> tuple[str, list[str]]:
    """Returns (answer, facts that any rephrasing must keep)."""
    text = re.sub(r"['’]s\b", "", question.lower())
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    player, rest = find_player(text)
    teams = [t for t in (TEAM_1, TEAM_2) if re.search(rf"\b{t.lower()}\b", rest)]
    for team in teams:
        rest = re.sub(rf"\b{team.lower()}\b", " ", rest)
    words = set(rest.split())
    if len(teams) > 1 or words - ASK_WORDS:
        return REFUSAL, []

    current = latest_innings(db, match_id)
    game = game_number(current)
    if player:
        rel = 1 if player in TEAM_PLAYERS[TEAM_1] else 2
    elif teams:
        rel = 1 if teams[0] == TEAM_1 else 2
    else:
        rel = relative_innings(current)

    def has(*terms):
        return bool(words & set(terms))

    bowling_question = has("wicket", "wickets", "bowler", "taker")

    if player and has("wicket", "wickets", "taken", "took"):
        # A player bowls in the innings their own team is not batting.
        balls = get_innings_balls(db, match_id, absolute_innings(game, 3 - rel))
        bowled = [b for b in balls if b.bowler == player]
        if not bowled:
            return f"{player} has not bowled in this match yet.", []
        wickets = sum(b.is_wicket for b in bowled)
        return f"{player} has taken {wickets} wickets.", [player, str(wickets)]

    balls = get_innings_balls(db, match_id, absolute_innings(game, rel))
    if not balls:
        return f"{batting_team(rel)} have not batted in this match yet.", []
    team = batting_team(rel)
    score = totals(balls)

    if player:
        faced = [b for b in balls if b.batter == player]
        if not faced:
            return f"{player} has not batted in this match yet.", []
        if has("out", "dismissed"):
            out = any(b.is_wicket for b in faced)
            return f"{player} is {'out' if out else 'not out'}.", [player]
        for word, value in (("four", 4), ("six", 6)):
            if has(word, word + "s", word + "es"):
                count = sum(b.batter_runs == value for b in faced)
                return f"{player} has hit {count} {word}(e)s.".replace(
                    "four(e)s", "fours").replace("six(e)s", "sixes"), [player, str(count)]
        if has("run", "runs", "score", "scored", "made", "got"):
            runs = sum(b.batter_runs for b in faced)
            legal = sum(b.is_legal for b in faced)
            return (f"{player} has {runs} runs from {legal} balls.",
                    [player, str(runs), str(legal)])
        return REFUSAL, []

    if bowling_question and has("top", "most", "best", "highest"):
        counts = defaultdict(int)
        for b in balls:
            counts[b.bowler] += b.is_wicket
        best = max(counts.values())
        if not best:
            return "No bowler has taken a wicket in this innings yet.", []
        names = [n for n, c in counts.items() if c == best]
        return (f"Most wickets: {', '.join(names)} with {best}.",
                names + [str(best)])

    if has("top", "highest", "most", "best") and has(
            "scorer", "run", "runs", "score", "scored"):
        runs = defaultdict(int)
        for b in balls:
            runs[b.batter] += b.batter_runs
        best = max(runs.values())
        names = [n for n, r in runs.items() if r == best]
        return (f"Top score for {team}: {', '.join(names)} with {best} runs.",
                names + [str(best)])

    if has("need", "needed", "needs", "required", "target", "chase", "chasing"):
        first = get_innings_balls(db, match_id, absolute_innings(game, 1))
        if relative_innings(current) == 1:
            return "There is no target yet: the first innings is in progress.", []
        chase = totals(get_innings_balls(db, match_id, absolute_innings(game, 2)))
        target = totals(first)["runs"] + 1
        needed = max(0, target - chase["runs"])
        return (f"The target is {target}; {needed} more runs are needed.",
                [str(target), str(needed)])

    if has("rate"):
        return (f"{team}'s run rate is {score['run_rate']}.",
                [str(score["run_rate"])])

    if has("last") and has("wicket", "out", "dismissed"):
        fallen = [b for b in balls if b.is_wicket]
        if not fallen:
            return "No wicket has fallen in this innings.", []
        return f"The last wicket was {fallen[-1].batter}.", [fallen[-1].batter]

    for word, value in (("four", 4), ("six", 6)):
        if has(word, word + "s", word + "es"):
            count = sum(b.batter_runs == value for b in balls)
            label = "fours" if value == 4 else "sixes"
            return f"{team} have hit {count} {label}.", [str(count)]

    if has("wicket", "wickets"):
        return f"{team} have lost {score['wickets']} wickets.", [str(score["wickets"])]

    if has("score", "total", "runs"):
        return (f"{team} are {score['runs']} for {score['wickets']} "
                f"in {score['overs']} overs.",
                [str(score["runs"]), str(score["wickets"]), score["overs"]])

    return REFUSAL, []


@router.post("/matches/{match_id}/ask")
async def ask_match(match_id: str, data: AskIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    require_match(db, match_id)
    answer, facts = answer_question(db, match_id, data.question)
    db.close()
    if facts:
        answer = await rephrase_grounded_answer(data.question, answer, facts)
    return {"answer": answer}


# ---------- admin ----------

@router.post("/matches/{match_id}/simulate")
async def simulate(match_id: str, data: SimulateIn, db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    require_match(db, match_id)
    db.close()
    created = [await play_next_ball(match_id) for _ in range(data.count)]
    return {"created": created}