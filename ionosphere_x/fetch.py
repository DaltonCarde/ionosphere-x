"""The only module that talks to the internet: adsb.lol and NOAA SWPC."""
import json
import os
import urllib.error
import urllib.request

ADSB_URL = "https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}"
XRAY_URL = "https://services.swpc.noaa.gov/json/goes/primary/xrays-1-day.json"
KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
USER_AGENT = "ionosphere-x/0.1"
MAX_RADIUS_NM = 250  # adsb.lol's limit for /v2/point


class QuotaExceeded(Exception):
    """adsb.lol answered 429: the daily request budget is used up."""

    def __init__(self, retry_after):
        super().__init__(f"adsb.lol quota used up, retry after {retry_after or '?'} s")
        self.retry_after = retry_after


def get_json(url, headers=None, timeout=30):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise QuotaExceeded(err.headers.get("Retry-After")) from err
        raise


def aircraft_near(lat, lon, radius_nm):
    """Live aircraft within radius_nm of (lat, lon), as adsb.lol's list of dicts."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 < radius_nm <= MAX_RADIUS_NM):
        raise ValueError(f"bad circle: lat={lat} lon={lon} radius={radius_nm} nm")
    key = os.environ.get("ADSBLOL_API_KEY")
    data = get_json(ADSB_URL.format(lat=lat, lon=lon, radius=radius_nm), {"x-api-key": key} if key else None)
    if not isinstance(data, dict) or not isinstance(data.get("ac"), list):
        raise ValueError("adsb.lol answer has no aircraft list")
    return data["ac"]


def space_weather():
    """Raw NOAA rows: (X-ray flux rows, Kp rows)."""
    return get_json(XRAY_URL), get_json(KP_URL)
