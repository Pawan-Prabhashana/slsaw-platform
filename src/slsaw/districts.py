"""District reference data (OCHA COD-AB / COD-PS, CC BY-IGO)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files


@dataclass(frozen=True)
class District:
    code: str
    desinventar: str
    name: str
    name_si: str
    name_ta: str
    province: str
    population: int
    area_km2: float
    lat: float
    lon: float
    neighbours: tuple[str, ...]
    cells: tuple[tuple[float, float, float], ...]


@lru_cache
def all_districts() -> tuple[District, ...]:
    raw = json.loads(files("slsaw.data").joinpath("districts.json").read_text("utf-8"))
    return tuple(
        District(
            **{
                **row,
                "neighbours": tuple(row["neighbours"]),
                "cells": tuple(tuple(cell) for cell in row["cells"]),
            }
        )
        for row in raw
    )


@lru_cache
def by_code() -> dict[str, District]:
    return {d.code: d for d in all_districts()}


@lru_cache
def gazetteer() -> dict[str, str]:
    return json.loads(files("slsaw.data").joinpath("gazetteer.json").read_text("utf-8"))
