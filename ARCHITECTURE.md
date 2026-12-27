# Architecture

## Diagram

```mermaid
flowchart LR
  C[React PWA on Vercel] -->|REST| A[FastAPI on Render]
  C <-->|WebSocket| H[Match hub]
  S[Ball simulator] --> A
  A --> D[(PostgreSQL)]
  A --> H
  A --> L[LLM: Groq]
  A --> P[Web push service]
  P --> C
  H -.optional, multiple servers.-> R[(Redis pub/sub)]
```

## Ball flow

1. The simulator creates a ball and stores it with an increasing `seq`.
2. The hub sends it to every connected fan.
3. Commentary is written in the background, so the feed never waits for the LLM.
4. A reconnecting client sends its last `seq` and gets the missed balls before live ones.

## Data model

### matches

| Column | Type | Key |
|---|---|---|
| id | VARCHAR(40) | primary |
| title | VARCHAR(160) |  |
| team_a | VARCHAR(80) |  |
| team_b | VARCHAR(80) |  |
| status | VARCHAR(20) |  |
| created_at | DATETIME |  |

### push_subscriptions

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| endpoint | VARCHAR(1000) | unique |
| data | TEXT |  |

### users

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| email | VARCHAR(320) | unique |
| name | VARCHAR(80) |  |
| password_hash | VARCHAR(255) |  |
| role | VARCHAR(16) |  |
| created_at | DATETIME |  |

### balls

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| match_id | VARCHAR(40) | references matches.id |
| seq | INTEGER |  |
| innings | INTEGER |  |
| over_no | INTEGER |  |
| ball_in_over | INTEGER |  |
| batter | VARCHAR(80) |  |
| bowler | VARCHAR(80) |  |
| batter_runs | INTEGER |  |
| extras | INTEGER |  |
| total_runs | INTEGER |  |
| is_wicket | BOOLEAN |  |
| is_legal | BOOLEAN |  |
| commentary | TEXT |  |
| created_at | DATETIME |  |

Unique together: match_id, seq

### chat_messages

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| match_id | VARCHAR(40) | references matches.id |
| user_id | INTEGER | references users.id |
| user_name | VARCHAR(80) |  |
| text | VARCHAR(500) |  |
| created_at | DATETIME |  |

### predictions

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| user_id | INTEGER | references users.id |
| match_id | VARCHAR(40) | references matches.id |
| innings | INTEGER |  |
| over_no | INTEGER |  |
| bucket | VARCHAR(8) |  |
| points | INTEGER |  |
| scored | BOOLEAN |  |
| created_at | DATETIME |  |

Unique together: user_id, match_id, innings, over_no

### commentary

| Column | Type | Key |
|---|---|---|
| id | INTEGER | primary |
| ball_id | INTEGER | unique, references balls.id |
| match_id | VARCHAR(40) | references matches.id |
| seq | INTEGER |  |
| text | TEXT |  |
| created_at | DATETIME |  |

## Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| One server on the live demo | Simple and free | Limited number of sockets |
| Redis is optional | App runs without it | If Redis fails with several servers, each may run the simulator |
| Simulator inside the API | One service to deploy | Needs a leader when scaled |
| Client fetches status after each ball | Simple, score comes from the server | Too many requests at large scale |
| Answers calculated from stored balls | No invented numbers | Only supported questions are answered |
| Commentary in the background with fallback | Feed is never blocked | Some lines are fixed text |
| Token kept in localStorage | Easy to use | Exposed if the site has a script injection bug |
| Push sent one by one | Simple | Slow with many subscribers |
