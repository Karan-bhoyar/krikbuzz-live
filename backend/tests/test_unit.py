from types import SimpleNamespace

from src.ai_service import commentary_is_grounded, locally_abusive, same_facts
from src.routes import current_striker, is_finished, totals


def ball(runs=0, extras=0, wicket=False, legal=True):
    return SimpleNamespace(batter_runs=runs, total_runs=runs + extras,
                           is_wicket=wicket, is_legal=legal)


def test_wide_adds_run_but_not_a_ball():
    score = totals([ball(4), ball(extras=1, legal=False), ball(wicket=True)])
    assert (score["runs"], score["wickets"], score["overs"]) == (5, 1, "0.2")


def test_strike_rotation():
    players = ["A", "B", "C"]
    assert current_striker([ball(1)], players) == "B"
    assert current_striker([ball()] * 6, players) == "B"
    assert current_striker([ball(wicket=True)], players) == "C"


def test_innings_end():
    score = {"wickets": 0, "legal_balls": 30, "runs": 50}
    assert not is_finished(score, None)
    assert is_finished(score, 50)
    assert is_finished({**score, "wickets": 10}, None)


def test_ai_cannot_invent_facts():
    dot = {"over": 1, "ball": 2, "batter_runs": 0, "extras": 0,
           "total_runs": 0, "is_wicket": False}
    assert commentary_is_grounded("Dot ball, no run.", dot)
    assert not commentary_is_grounded("Kohli reaches 50.", dot)
    assert not commentary_is_grounded("Driven to the boundary.", dot)
    fact = "Kohli has 20 runs from 12 balls."
    assert same_facts(fact, "Kohli has made 20 runs off 12 balls.", ["Kohli"])
    assert not same_facts(fact, "Kohli has made 25 runs off 12 balls.", ["Kohli"])


def test_local_moderation():
    assert locally_abusive("you 1di0t")
    assert not locally_abusive("Great shot!")
