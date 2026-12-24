"""Find districts mentioned in a headline, in any of the three languages."""

from __future__ import annotations

import re
from functools import lru_cache

from slsaw.districts import gazetteer


@lru_cache
def _patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    names = sorted(gazetteer(), key=len, reverse=True)
    latin = [n for n in names if n.isascii()]
    local = [n for n in names if not n.isascii()]
    # Sinhala and Tamil attach case endings to the word, so only the start is anchored.
    return (
        re.compile(r"\b(" + "|".join(map(re.escape, latin)) + r")\b"),
        re.compile(r"(?<![\u0B80-\u0BFF\u0D80-\u0DFF\u200d])(" + "|".join(map(re.escape, local)) + ")"),
    )


# Phrases that contain a place name but are not about the place.
_NOT_PLACES = re.compile(
    r"Galle Road|Kandy Road|University of (?:Colombo|Kandy|Jaffna|Peradeniya|Kelaniya)"
    r"|Colombo (?:Stock Exchange|Security Conclave|Consumer|inflation)|Kandy Falcons|Jaffna Kings"
    r"|Colombo Strikers|Galle Marvels|Dambulla Sixers"
)


def districts_in(text: str) -> list[str]:
    cleaned = _NOT_PLACES.sub(" ", text)
    places = gazetteer()
    found: list[str] = []
    for pattern in _patterns():
        for match in pattern.finditer(cleaned):
            code = places[match.group(1)]
            if code not in found:
                found.append(code)
    return found
