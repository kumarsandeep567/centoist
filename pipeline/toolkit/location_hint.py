"""Compare a posting with the applicant's location without suggesting form answers."""
import re

import profile as _profile


def _place(text):
    return " ".join(re.sub(r"[,.]", " ", str(text or "")).casefold().split())


def matches(place, data):
    """Require a complete match, including any state or country named in the question."""
    addr = _profile.address(data)
    pro = data.get("profile", {})
    city = _place(addr.get("city") or pro.get("city") or pro.get("location_typed"))
    states = {_place(addr.get(k) or pro.get(k)) for k in ("state", "state_name")} - {""}
    from form_rules import US_STATES
    for code, name in US_STATES.items():
        if code.lower() in states or name.lower() in states:
            states.update((code.lower(), name.lower()))
    country = _place(addr.get("country") or pro.get("country"))
    countries = {country} - {""}
    us = {"us", "usa", "u s", "u s a", "united states", "united states of america"}
    if country in us:
        countries.update(us)
    locations = {city, *states, *countries}
    locations.update(_place(pro.get(k)) for k in ("location", "location_option"))
    locations.update(f"{city} {state}" for state in states if city)
    locations.update(f"{loc} {c}" for loc in tuple(locations) if loc for c in countries)
    place = re.sub(r"^the ", "", _place(place))     # "reside in the United States?"
    return bool(place) and place in locations


def hint(jd, title=""):
    """Extract explicit residence restrictions for the triage heads-up, never an answer."""
    from form_rules import US_STATES
    text = f"{title}\n{jd}"
    states, cities, regions = [], [], []
    for match in re.finditer(r"\b(?:must|need to|required to|should)\s+(?:be\s+)?(?:live|reside|based|located)"
                             r"\s+in\s+([^\n.!?]{1,180})", text, re.I):
        clause = match[1]
        for code, name in US_STATES.items():
            if re.search(rf"\b{code}\b", clause) or re.search(rf"\b{name}\b", clause, re.I):
                states.append(code)
        for region in re.findall(r"\b(?:East Coast|West Coast|Pacific Northwest|Bay Area)\b", clause, re.I):
            regions.append((region, None))
        city = re.match(r"([A-Z][\w'-]*(?: [A-Z][\w'-]*)*),\s*([A-Z]{2})\b", clause)
        if city and city[2] in US_STATES:
            cities.append(city[0])
    return {"regions": list(dict.fromkeys(regions)), "states": list(dict.fromkeys(states)), "cities": cities}


def conflict(location, title="", jd="", page="", *, data=None):
    """An advisory for a known job location that differs from the profile."""
    if data is None:
        try:
            data = _profile.form_answers()
        except FileNotFoundError:
            return ""
    place = re.sub(r"\b(remote|hybrid|on[- ]?site)\b", "", str(location or ""), flags=re.I).strip(" ,-/()")
    restrictions = hint(jd, title) if jd or title else {}
    choices = restrictions.get("cities") or restrictions.get("states")
    if choices:
        place = " / ".join(choices)
    elif restrictions.get("regions"):
        place = " / ".join(region for region, _ in restrictions["regions"])
    if not place or place.lower() in ("anywhere", "worldwide", "global"):
        return ""
    if not (_profile.address(data) or any(data.get("profile", {}).get(k) for k in ("city", "location", "location_typed", "location_option"))):
        return ""
    if any(matches(x, data) for x in re.split(r"[;/|]|\s+or\s+", place, flags=re.I)):
        return ""
    return "The job location differs from your profile. Check the posting's location requirements."
