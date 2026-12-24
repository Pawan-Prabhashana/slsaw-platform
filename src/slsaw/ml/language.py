"""Language from script. The three languages use three alphabets, so counting is enough."""

from __future__ import annotations

from slsaw.schema import Language

SINHALA = range(0x0D80, 0x0E00)
TAMIL = range(0x0B80, 0x0C00)


def detect(text: str) -> Language:
    sinhala = sum(ord(ch) in SINHALA for ch in text)
    tamil = sum(ord(ch) in TAMIL for ch in text)
    latin = sum(ch.isascii() and ch.isalpha() for ch in text)
    if not (sinhala or tamil or latin) or latin > max(sinhala, tamil):
        return "en"
    return "si" if sinhala >= tamil else "ta"
