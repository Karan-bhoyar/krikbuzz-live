import httpx

from fastapi import APIRouter, HTTPException

from .config import settings


router = APIRouter(prefix="/cricket", tags=["Real Cricket"])

BASE_URL = "https://api.cricapi.com/v1"


async def cricket_request(endpoint: str, params: dict):
    if not settings.cricket_api_key:
        raise HTTPException(
            status_code=503,
            detail="Cricket API key is not configured."
        )

    request_params = {
        **params,
        "apikey": settings.cricket_api_key,
        "offset": 0
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                f"{BASE_URL}/{endpoint}",
                params=request_params
            )
            response.raise_for_status()
            result = response.json()

        if result.get("status") != "success":
            raise HTTPException(
                status_code=502,
                detail="Cricket provider could not return the requested data."
            )

        return result.get("data")

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Cricket API request timed out."
        )
    except httpx.HTTPStatusError:
        raise HTTPException(
            status_code=502,
            detail="Cricket provider returned an HTTP error."
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to cricket provider."
        )


@router.get("/matches")
async def get_real_matches():
    data = await cricket_request("currentMatches", {})

    if not isinstance(data, list):
        return {"matches": []}

    return {"matches": data}


@router.get("/matches/{match_id}/scorecard")
async def get_real_scorecard(match_id: str):
    if not match_id.strip() or len(match_id) > 100:
        raise HTTPException(
            status_code=400,
            detail="Invalid match ID."
        )

    data = await cricket_request(
        "match_scorecard",
        {"id": match_id}
    )

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=404,
            detail="Scorecard not available."
        )

    return data