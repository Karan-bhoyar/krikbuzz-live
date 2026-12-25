
import asyncio
import json
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException

from .config import settings


router = APIRouter(
    prefix="/cricket",
    tags=["Real Cricket Feed"]
)

CRICKET_API_URL = "https://api.cricapi.com/v1/matches"

# Cache refresh interval
CACHE_SECONDS = 10

_cached_matches = None
_cache_time = 0

# Prevent multiple simultaneous provider requests
_refresh_lock = asyncio.Lock()


def fetch_provider_matches():
    if not settings.cricket_api_key:
        raise HTTPException(
            status_code=503,
            detail="Cricket API key is missing. Check backend/.env"
        )

    params = urlencode({
        "apikey": settings.cricket_api_key,
        "offset": 0
    })

    request = Request(
        f"{CRICKET_API_URL}?{params}",
        headers={
            "User-Agent": "KrikbuzzLive/1.0"
        }
    )

    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(
                response.read().decode("utf-8")
            )

    except HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Cricket provider returned HTTP {error.code}"
        )

    except URLError:
        raise HTTPException(
            status_code=503,
            detail="Could not connect to cricket provider."
        )

    except TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Cricket provider request timed out."
        )

    except json.JSONDecodeError:
        raise HTTPException(
            status_code=502,
            detail="Cricket provider returned invalid JSON."
        )

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Cricket feed error: {str(error)}"
        )

    if result.get("status") != "success":
        raise HTTPException(
            status_code=502,
            detail=result.get(
                "reason",
                "Cricket provider request failed."
            )
        )

    return result.get("data", [])


def classify_match(match):
    if match.get("matchEnded") is True:
        return "COMPLETED"

    match_date = match.get("date")

    if not match_date:
        return "UNKNOWN"

    try:
        scheduled_date = datetime.strptime(
            match_date,
            "%Y-%m-%d"
        ).date()

    except (ValueError, TypeError):
        return "UNKNOWN"

    today = datetime.now(timezone.utc).date()

    if scheduled_date < today:
        return "STALE"

    if match.get("matchStarted") is True:
        if scheduled_date == today:
            return "LIVE"

        return "STALE"

    if scheduled_date > today:
        return "UPCOMING"

    return "SCHEDULED"


async def get_cached_matches(force_refresh=False):
    global _cached_matches, _cache_time

    now = time.time()

    # Return existing cache if it is still valid
    if (
        not force_refresh
        and _cached_matches is not None
        and now - _cache_time < CACHE_SECONDS
    ):
        return _cached_matches

    async with _refresh_lock:
        now = time.time()

        # Check cache again after acquiring lock
        if (
            not force_refresh
            and _cached_matches is not None
            and now - _cache_time < CACHE_SECONDS
        ):
            return _cached_matches

        matches = await asyncio.to_thread(
            fetch_provider_matches
        )

        for match in matches:
            match["krikbuzzState"] = classify_match(match)

        _cached_matches = matches
        _cache_time = time.time()

        return _cached_matches


@router.get("/matches")
async def get_real_matches():
    matches = await get_cached_matches()

    return {
        "source": "CricketData.org",
        "count": len(matches),
        "cacheSeconds": CACHE_SECONDS,
        "lastUpdated": _cache_time,
        "matches": matches
    }


@router.get("/matches/{match_id}")
async def get_real_match(match_id: str):
    matches = await get_cached_matches()

    for match in matches:
        if match.get("id") == match_id:
            return {
                "source": "CricketData.org",
                "lastUpdated": _cache_time,
                "match": match
            }

    raise HTTPException(
        status_code=404,
        detail="Match was not found in the provider feed."
    )


@router.post("/refresh")
async def refresh_cricket_feed():
    matches = await get_cached_matches(
        force_refresh=True
    )

    return {
        "message": "Cricket feed refreshed successfully",
        "count": len(matches),
        "lastUpdated": _cache_time,
        "matches": matches
    }


@router.get("/health")
async def cricket_feed_health():
    return {
        "status": "connected" if _cached_matches is not None else "waiting",
        "cacheSeconds": CACHE_SECONDS,
        "lastUpdated": _cache_time,
        "cachedMatches": len(_cached_matches) if _cached_matches is not None else 0
    }
