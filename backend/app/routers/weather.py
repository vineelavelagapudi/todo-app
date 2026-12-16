import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import current_user

router = APIRouter(prefix="/weather", tags=["weather"], dependencies=[Depends(current_user)])


@router.get("")
async def weather(
    lat: float = Query(17.385, ge=-90, le=90),
    lon: float = Query(78.4867, ge=-180, le=180),
):
    """Proxies Open-Meteo (no API key needed). Defaults to Hyderabad."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,wind_speed_10m,weather_code",
    }
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get("https://api.open-meteo.com/v1/forecast", params=params)
            r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, "Weather service unavailable")
    return r.json()["current"]
