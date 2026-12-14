"""Agenda local : lecture d'un export ICS (fichier ou URL)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from venom.config import CalendarConfig
from venom.tools.base import Tool

DAY_NAMES = [
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
]
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _parse_events(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT":
            if current is not None:
                events.append(current)
            current = None
        elif current is not None and ":" in line:
            left, value = line.split(":", 1)
            name, _, params_raw = left.partition(";")
            params: dict[str, str] = {}
            for part in params_raw.split(";"):
                if "=" in part:
                    key, val = part.split("=", 1)
                    params[key.upper()] = val
            current[name.upper()] = (value, params)
    return events


def _parse_dt(value: str, params: dict[str, str]) -> tuple[datetime | None, bool]:
    raw = value.strip()
    tzinfo = None
    if raw.endswith("Z"):
        raw = raw[:-1]
        tzinfo = UTC
    elif "TZID" in params:
        try:
            tzinfo = ZoneInfo(params["TZID"])
        except Exception:
            tzinfo = None

    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            parsed = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        is_date_only = len(raw) == 8
        if tzinfo is None and not is_date_only:
            tzinfo = datetime.now().astimezone().tzinfo
        return parsed.replace(tzinfo=tzinfo), is_date_only
    return None, False


def _field(event: dict[str, Any], name: str) -> tuple[str, dict[str, str]] | None:
    value = event.get(name)
    return value if isinstance(value, tuple) else None


def _format_event(start: datetime, end: datetime | None, all_day: bool, event: dict[str, Any]) -> str:
    day = f"{DAY_NAMES[start.weekday()]} {start.day} {MONTH_NAMES[start.month - 1]}"
    if all_day:
        when = f"{day} (toute la journée)"
    else:
        when = f"{day} {start:%H:%M}"
        if end is not None:
            when += f"–{end:%H:%M}"
    summary_field = _field(event, "SUMMARY")
    summary = summary_field[0].strip() if summary_field else "(sans titre)"
    location_field = _field(event, "LOCATION")
    location = location_field[0].strip() if location_field else ""
    suffix = f" — {location}" if location else ""
    if "RRULE" in event:
        suffix += " (récurrent)"
    return f"• {when} : {summary}{suffix}"


def build_calendar_tools(cfg: CalendarConfig) -> list[Tool]:
    def calendar_upcoming(days: int = 7) -> str:
        ics_path = cfg.ics_path.strip()
        if not ics_path:
            return "Aucun agenda configuré. Renseigne `tools.calendar.ics_path`."
        days = max(1, min(int(days), 60))
        if ics_path.startswith(("http://", "https://")):
            response = httpx.get(ics_path, timeout=20.0, follow_redirects=True)
            response.raise_for_status()
            text = response.text
        else:
            file_path = Path(ics_path).expanduser()
            if not file_path.is_file():
                return f"Fichier ICS introuvable : {file_path}"
            text = file_path.read_text(encoding="utf-8", errors="replace")

        events = _parse_events(text)
        now = datetime.now().astimezone()
        window_end = now + timedelta(days=days)
        upcoming: list[tuple[datetime, str]] = []
        for event in events:
            start_field = _field(event, "DTSTART")
            if not start_field:
                continue
            start, all_day = _parse_dt(*start_field)
            if start is None:
                continue
            if start.tzinfo is None:
                start = start.replace(tzinfo=now.tzinfo)
            end = None
            end_field = _field(event, "DTEND")
            if end_field:
                end, _ = _parse_dt(*end_field)
                if end is not None and end.tzinfo is None:
                    end = end.replace(tzinfo=now.tzinfo)
            if end is None:
                end = start + (timedelta(days=1) if all_day else timedelta(hours=1))
            if end < now or start > window_end:
                continue
            upcoming.append((start, _format_event(start, end, all_day, event)))

        if not upcoming:
            return f"Aucun événement dans les {days} prochains jours."
        upcoming.sort(key=lambda item: item[0])
        return "\n".join(line for _, line in upcoming[:20])

    return [
        Tool(
            name="calendar_upcoming",
            description="Liste les prochains événements de l'agenda ICS configuré.",
            parameters={
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "description": "Nombre de jours à regarder (défaut : 7).",
                    }
                },
            },
            func=calendar_upcoming,
        )
    ]
