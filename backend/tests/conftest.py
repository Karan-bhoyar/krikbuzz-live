import os
import sys
import tempfile
from pathlib import Path

os.environ["DATABASE_URL"] = f"sqlite:///{Path(tempfile.mkdtemp()) / 'test.db'}"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient
from src import routes
from src.database import Base, engine
from src.main import app, ensure_demo_match


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ensure_demo_match()
    routes.chat_windows.clear()
    routes.summary_cache.clear()
    return TestClient(app)


@pytest.fixture
def signup(client):
    def make(email="fan@example.com"):
        res = client.post("/api/auth/signup", json={
            "email": email, "password": "password123", "name": "Fan"})
        assert res.status_code == 200
        return {"Authorization": f"Bearer {res.json()['token']}"}
    return make
