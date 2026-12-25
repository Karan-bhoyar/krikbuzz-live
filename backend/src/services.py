
from sqlalchemy.orm import Session

from .models import Ball, Prediction
from .ai_service import generate_commentary


BUCKETS = ["0-5", "6-10", "11+"]
MAX_OVERS = 20
MAX_WICKETS = 10


def get_bucket(runs: int) -> str:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def scorecard(db: Session, match_id: str):
    balls = (
        db.query(Ball)
        .filter(Ball.match_id == match_id)
        .order_by(Ball.seq)
        .all()
    )

    runs = sum(ball.total_runs for ball in balls)
    wickets = sum(1 for ball in balls if ball.is_wicket)
    legal = sum(1 for ball in balls if ball.is_legal)

    return {
        "runs": runs,
        "wickets": wickets,
        "overs": f"{legal // 6}.{legal % 6}",
        "legal_balls": legal,
        "run_rate": round(runs / (legal / 6), 2) if legal else 0.0
    }


def detailed_scorecard(db: Session, match_id: str, innings: int = 1):
    balls = (
        db.query(Ball)
        .filter(
            Ball.match_id == match_id,
            Ball.innings == innings
        )
        .order_by(Ball.seq)
        .all()
    )

    batting = {}
    bowling = {}
    fall_of_wickets = []

    total_runs = 0
    total_wickets = 0
    legal_balls = 0

    for ball in balls:
        total_runs += ball.total_runs

        if ball.is_legal:
            legal_balls += 1

        batter = ball.batter

        if batter not in batting:
            batting[batter] = {
                "player": batter,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "dismissed": False
            }

        batting[batter]["runs"] += ball.batter_runs

        if ball.is_legal:
            batting[batter]["balls"] += 1

        if ball.batter_runs == 4:
            batting[batter]["fours"] += 1

        if ball.batter_runs == 6:
            batting[batter]["sixes"] += 1

        bowler = ball.bowler

        if bowler not in bowling:
            bowling[bowler] = {
                "player": bowler,
                "runs": 0,
                "wickets": 0,
                "legal_balls": 0
            }

        bowling[bowler]["runs"] += ball.total_runs

        if ball.is_legal:
            bowling[bowler]["legal_balls"] += 1

        if ball.is_wicket:
            total_wickets += 1
            batting[batter]["dismissed"] = True
            bowling[bowler]["wickets"] += 1

            fall_of_wickets.append({
                "wicket": total_wickets,
                "score": total_runs,
                "over": f"{ball.over_no}.{ball.ball_in_over}",
                "batter": batter
            })

    batting_scorecard = []

    for player in batting.values():
        faced = player["balls"]

        batting_scorecard.append({
            **player,
            "status": "Out" if player["dismissed"] else "Not out",
            "strike_rate": round(
                player["runs"] * 100 / faced, 2
            ) if faced else 0.0
        })

    bowling_scorecard = []

    for player in bowling.values():
        legal = player["legal_balls"]

        bowling_scorecard.append({
            "player": player["player"],
            "overs": f"{legal // 6}.{legal % 6}",
            "runs": player["runs"],
            "wickets": player["wickets"],
            "economy": round(
                player["runs"] / (legal / 6), 2
            ) if legal else 0.0
        })

    return {
        "innings": innings,
        "runs": total_runs,
        "wickets": total_wickets,
        "overs": f"{legal_balls // 6}.{legal_balls % 6}",
        "legal_balls": legal_balls,
        "batting": batting_scorecard,
        "bowling": bowling_scorecard,
        "fall_of_wickets": fall_of_wickets
    }


def over_is_locked(
    db: Session,
    match_id: str,
    innings: int,
    over_no: int
):
    existing_ball = (
        db.query(Ball.id)
        .filter(
            Ball.match_id == match_id,
            Ball.innings == innings,
            Ball.over_no == over_no
        )
        .first()
    )

    return existing_ball is not None


def score_completed_overs(db: Session, match_id: str):
    predictions = (
        db.query(Prediction)
        .filter(
            Prediction.match_id == match_id,
            Prediction.scored == False
        )
        .all()
    )

    scored_count = 0

    for prediction in predictions:
        innings_balls = (
            db.query(Ball)
            .filter(
                Ball.match_id == match_id,
                Ball.innings == prediction.innings
            )
            .order_by(Ball.seq)
            .all()
        )

        if not innings_balls:
            continue

        over_balls = [
            ball for ball in innings_balls
            if ball.over_no == prediction.over_no
        ]

        if not over_balls:
            continue

        legal_in_innings = sum(
            1 for ball in innings_balls if ball.is_legal
        )

        wickets_in_innings = sum(
            1 for ball in innings_balls if ball.is_wicket
        )

        legal_in_over = sum(
            1 for ball in over_balls if ball.is_legal
        )

        innings_finished = (
            legal_in_innings >= MAX_OVERS * 6
            or wickets_in_innings >= MAX_WICKETS
        )

        last_over_no = max(ball.over_no for ball in innings_balls)

        over_finished = (
            legal_in_over >= 6
            or (
                innings_finished
                and prediction.over_no == last_over_no
            )
        )

        if not over_finished:
            continue

        over_runs = sum(ball.total_runs for ball in over_balls)
        actual_bucket = get_bucket(over_runs)

        prediction.points = (
            10 if prediction.bucket == actual_bucket else 0
        )

        prediction.scored = True
        scored_count += 1

    return scored_count


async def create_ai_commentary(ball):
    ball_data = {
        "over": ball.over_no,
        "ball": ball.ball_in_over,
        "batter": ball.batter,
        "bowler": ball.bowler,
        "batter_runs": ball.batter_runs,
        "extras": ball.extras,
        "total_runs": ball.total_runs,
        "is_wicket": ball.is_wicket,
        "is_legal": ball.is_legal
    }

    return await generate_commentary(ball_data)
