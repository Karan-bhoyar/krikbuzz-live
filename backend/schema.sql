-- Reference schema for PostgreSQL. The application creates these tables via SQLAlchemy
-- on local startup; use Alembic migrations for production schema evolution.
CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  email VARCHAR(320) NOT NULL UNIQUE,
  name VARCHAR(80) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(16) NOT NULL DEFAULT 'fan',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS matches (
  id VARCHAR(40) PRIMARY KEY,
  title VARCHAR(160) NOT NULL,
  team_a VARCHAR(80) NOT NULL DEFAULT 'India',
  team_b VARCHAR(80) NOT NULL DEFAULT 'Australia',
  status VARCHAR(20) NOT NULL DEFAULT 'live',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS balls (
  id BIGSERIAL PRIMARY KEY,
  match_id VARCHAR(40) NOT NULL REFERENCES matches(id),
  seq INTEGER NOT NULL,
  innings INTEGER NOT NULL DEFAULT 1,
  over_no INTEGER NOT NULL,
  ball_in_over INTEGER NOT NULL,
  batter VARCHAR(80) NOT NULL,
  bowler VARCHAR(80) NOT NULL,
  batter_runs INTEGER NOT NULL DEFAULT 0,
  extras INTEGER NOT NULL DEFAULT 0,
  total_runs INTEGER NOT NULL DEFAULT 0,
  is_wicket BOOLEAN NOT NULL DEFAULT FALSE,
  is_legal BOOLEAN NOT NULL DEFAULT TRUE,
  commentary TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_ball_match_seq UNIQUE(match_id, seq)
);
CREATE INDEX IF NOT EXISTS ix_ball_match_innings_over ON balls(match_id, innings, over_no);
CREATE TABLE IF NOT EXISTS predictions (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  match_id VARCHAR(40) NOT NULL REFERENCES matches(id),
  innings INTEGER NOT NULL,
  over_no INTEGER NOT NULL,
  bucket VARCHAR(8) NOT NULL CHECK(bucket IN ('0-5','6-10','11+')),
  points INTEGER NOT NULL DEFAULT 0,
  scored BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_prediction_user_over UNIQUE(user_id, match_id, innings, over_no)
);
CREATE TABLE IF NOT EXISTS chat_messages (
  id BIGSERIAL PRIMARY KEY,
  match_id VARCHAR(40) NOT NULL REFERENCES matches(id),
  user_id BIGINT NOT NULL REFERENCES users(id),
  user_name VARCHAR(80) NOT NULL,
  text VARCHAR(500) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS commentary (
  id BIGSERIAL PRIMARY KEY,
  ball_id BIGINT NOT NULL UNIQUE REFERENCES balls(id),
  match_id VARCHAR(40) NOT NULL REFERENCES matches(id),
  seq INTEGER NOT NULL,
  text TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
