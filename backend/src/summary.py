from collections import Counter


def build_summary(team, balls):
    runs = sum(b.total_runs for b in balls)
    wickets = sum(1 for b in balls if b.is_wicket)
    legal = sum(1 for b in balls if b.is_legal)
    overs = f"{legal // 6}.{legal % 6}"
    batting, bowling = Counter(), Counter()
    for b in balls:
        batting[b.batter] += b.batter_runs
        bowling[b.bowler] += int(b.is_wicket)
    batter, scored = batting.most_common(1)[0]
    bowler, taken = bowling.most_common(1)[0]
    fours = sum(1 for b in balls if b.batter_runs == 4)
    sixes = sum(1 for b in balls if b.batter_runs == 6)
    return {
        "summary": f"{team} finished on {runs} for {wickets} in {overs} overs.",
        "highlights": [
            f"Top scorer: {batter} with {scored} runs",
            f"Most wickets: {bowler} with {taken}" if taken else "No wickets fell to the bowlers",
            f"Boundaries: {fours} fours and {sixes} sixes",
        ],
        "anchors": [team, f"{runs} for {wickets}", f"{overs} overs"],
    }
