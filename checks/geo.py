"""Map a city + state to a DataForSEO location_code. Caches the full US location list once."""
import difflib
import re

import dataforseo_client
import cache

NAMESPACE = "geo"

US_STATE_ABBR = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def _full_state_name(state: str) -> str:
    return US_STATE_ABBR.get(state.strip().upper(), state.strip())


def _us_locations() -> list:
    cached_list = cache.get(NAMESPACE, "us_locations")
    if cached_list is not None:
        return cached_list
    locations = dataforseo_client.get("serp/google/locations/US")
    cache.set(NAMESPACE, "us_locations", locations)
    return locations


_ZIPS = None


def zip_location(zip_code: str):
    """DataForSEO location for a 5-digit zip code (they are in the same US list), or None."""
    global _ZIPS
    if _ZIPS is None:
        _ZIPS = {l["location_name"].split(",")[0]: l for l in _us_locations() if l.get("location_type") == "Postal Code"}
    loc = _ZIPS.get(str(zip_code)[:5])
    return {"location_code": loc["location_code"], "location_name": loc["location_name"]} if loc else None


def location_for(city: str, state: str) -> dict:
    """Returns {'location_code': int, 'location_name': str} for 'City,State,United States', or None."""
    key = f"{city.strip().lower()}|{state.strip().lower()}"
    hit = cache.get(NAMESPACE, key)
    if hit is not None:
        return hit

    variants = {city.strip().lower(), re.sub(r"^saint\b", "st.", city.strip().lower()), re.sub(r"^st\.?\s", "saint ", city.strip().lower()), re.sub(r"^mount\b", "mt.", city.strip().lower())}
    targets = {f"{v},{_full_state_name(state)},United States".lower() for v in variants}
    result = None
    for loc in _us_locations():
        if loc.get("location_name", "").lower() in targets:
            result = {
                "location_code": loc["location_code"],
                "location_name": loc["location_name"],
            }
            break

    if result is None:  # town not listed by that exact name: close match in the same state, else the state itself
        full = _full_state_name(state)
        names = [(loc, loc["location_name"].split(",")[0]) for loc in _us_locations()
                 if loc.get("location_type") in ("City", "Municipality", "Borough") and loc["location_name"].lower().endswith(f",{full},united states".lower())]
        close = max(names, key=lambda x: difflib.SequenceMatcher(None, x[1].lower(), city.strip().lower()).ratio(), default=None)
        # a typo keeps the first letter ("Hights" for "Heights"); "Campo" for "Acampo" is a different town
        if close and close[1][:1].lower() == city.strip()[:1].lower() and difflib.SequenceMatcher(None, close[1].lower(), city.strip().lower()).ratio() >= 0.88:
            result = {"location_code": close[0]["location_code"], "location_name": close[0]["location_name"]}
        else:
            state_loc = next((loc for loc in _us_locations() if loc["location_name"].lower() == f"{full},united states".lower()), None)
            if state_loc:
                result = {"location_code": state_loc["location_code"], "location_name": state_loc["location_name"], "approximate": True}

    if result is not None:
        cache.set(NAMESPACE, key, result)
    return result
