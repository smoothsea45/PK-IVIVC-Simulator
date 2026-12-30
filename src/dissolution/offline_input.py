"""Offline build only. Parse supplied text in memory without accessing clipboard."""

import re

from . import _number, _points


def parse_tsv(text: str, *, time_unit: str) -> dict[str, list[dict]]:
    """First row names columns: time, one or more profiles, optional final stage.

    Numeric percentages are percentage points, including cells ending in %.
    """
    if time_unit not in ("min", "h"):
        raise ValueError("row 1 time_unit UNKNOWN")
    lines = text.splitlines()
    if not lines:
        raise ValueError("row 1 profile_id EMPTY")
    header = [cell.strip() for cell in lines[0].split("\t")]
    has_stage = header[-1].lower() == "stage"
    names = header[1:-1] if has_stage else header[1:]
    if any(name.casefold() == "stage" for name in names) or not names or not all(names) or len(names) != len(set(names)):
        raise ValueError("row 1 profile_id INVALID_HEADER")
    # Plain headers rely on the explicit unit. Check common Excel unit labels.
    label = header[0].casefold()
    if label not in ("시간", "경과시간", "time", "t", ""):
        unit = re.sub(r"^(?:time|경과시간|시간|t(?=[ _(\[]))", "", label)
        unit = unit.strip(" _()[]")
        if unit in ("min", "mins", "minute", "minutes", "분"):
            expected = "min"
        elif unit in ("h", "hr", "hrs", "hour", "hours", "시간"):
            expected = "h"
        else:
            raise ValueError("row 1 time_unit UNKNOWN")
        if expected != time_unit:
            raise ValueError("row 1 time_unit CONFLICT")
    profiles: dict[str, list[dict]] = {name: [] for name in names}
    for i, line in enumerate(lines[1:], 1):
        cells = [cell.strip() for cell in line.split("\t")]
        if len(cells) != len(header):
            raise ValueError(f"row {i} dissolved_pct COLUMN_COUNT")
        t = _number(cells[0], i, "time_h") / (60 if time_unit == "min" else 1)
        for col, name in enumerate(names, 1):
            q = _number(cells[col].removesuffix("%"), i, "dissolved_pct")
            profiles[name].append(dict(profile_id=name, time_h=t, dissolved_pct=q,
                                       stage=cells[-1] if has_stage else "single"))
    for rows in profiles.values():
        _points(rows)
    return profiles
