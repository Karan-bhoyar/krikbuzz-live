import json
import os
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from pywebpush import WebPushException, webpush
from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, get_db
from .security import get_current_user

router = APIRouter()
HOSTS = ("fcm.googleapis.com", "push.services.mozilla.com",
         "notify.windows.com", "push.apple.com")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id = Column(Integer, primary_key=True)
    endpoint = Column(String(1000), unique=True, nullable=False)
    data = Column(Text, nullable=False)


class SubscriptionIn(BaseModel):
    endpoint: str
    keys: dict[str, str]


@router.get("/push/key")
def key():
    public = os.getenv("VAPID_PUBLIC_KEY")
    if not public:
        raise HTTPException(503, "Notifications are not set up")
    return {"key": public}


@router.post("/push/subscribe")
def subscribe(sub: SubscriptionIn, db: Session = Depends(get_db),
              user=Depends(get_current_user)):
    url = urlparse(sub.endpoint)
    if url.scheme != "https" or not (url.hostname or "").endswith(HOSTS):
        raise HTTPException(400, "Unknown push service")
    row = db.query(PushSubscription).filter_by(endpoint=sub.endpoint).first()
    if not row:
        row = PushSubscription(endpoint=sub.endpoint)
        db.add(row)
    row.data = json.dumps({"endpoint": sub.endpoint, "keys": sub.keys})
    db.commit()
    return {"ok": True}


def send_wicket(ball: dict):
    private = os.getenv("VAPID_PRIVATE_KEY")
    if not private:
        return
    with SessionLocal() as db:
        rows = [(r.id, r.data) for r in db.query(PushSubscription).all()]
    message = json.dumps({"title": "Wicket!",
                          "body": f"{ball['batter']} is out, bowled by {ball['bowler']}"})
    for row_id, data in rows:
        try:
            webpush(json.loads(data), message, vapid_private_key=private,
                    vapid_claims={"sub": "https://krikbuzz-live-green.vercel.app"},
                    ttl=60, timeout=5)
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in (404, 410):
                with SessionLocal() as db:
                    db.query(PushSubscription).filter_by(id=row_id).delete()
                    db.commit()
        except Exception as exc:
            print("Push error:", type(exc).__name__)
