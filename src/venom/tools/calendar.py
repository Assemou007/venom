"""Agenda local : export ICS ou CalDAV en lecture seule."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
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
CALDAV_NS = "urn:ietf:params:xml:ns:caldav"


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


def _upcoming_lines(events: list[dict[str, Any]], now: datetime, days: int) -> list[str]:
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

    upcoming.sort(key=lambda item: item[0])
    return [line for _, line in upcoming[:20]]


def _caldav_query(start: datetime, end: datetime) -> str:
    start_text = start.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    end_text = end.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"""<?xml version="1.0" encoding="utf-8" ?>
<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop>
    <c:calendar-data/>
  </d:prop>
  <c:filter>
    <c:comp-filter name="VCALENDAR">
      <c:comp-filter name="VEVENT">
        <c:time-range start="{start_text}" end="{end_text}"/>
      </c:comp-filter>
    </c:comp-filter>
  </c:filter>
</c:calendar-query>
"""


def _extract_caldav_ics(xml_text: str) -> str:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Réponse CalDAV illisible : {exc}") from exc
    parts = [
        node.text
        for node in root.iter(f"{{{CALDAV_NS}}}calendar-data")
        if node.text and node.text.strip()
    ]
    return "\n".join(parts)


def _caldav_ics(cfg: CalendarConfig, start: datetime, end: datetime) -> str:
    url = cfg.caldav_url.strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("URL CalDAV invalide : http(s) attendu.")
    auth = None
    if cfg.username.strip():
        password = os.environ.get(cfg.password_env, "").strip()
        if not password:
            raise RuntimeError(
                "Mot de passe CalDAV manquant : exporte "
                f"`{cfg.password_env}` dans l'environnement ou `.env`."
            )
        auth = httpx.BasicAuth(cfg.username.strip(), password)
    response = httpx.request(
        "REPORT",
        url,
        content=_caldav_query(start, end),
        headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"},
        auth=auth,
        timeout=cfg.timeout_s,
    )
    if response.status_code == 401:
        raise RuntimeError("Identifiants CalDAV refusés (401).")
    response.raise_for_status()
    return _extract_caldav_ics(response.text)


def build_calendar_tools(cfg: CalendarConfig) -> list[Tool]:
    def calendar_upcoming(days: int = cfg.days_ahead) -> str:
        days = max(1, min(int(days), 60))
        now = datetime.now().astimezone()
        if cfg.caldav_url.strip():
            text = _caldav_ics(cfg, now, now + timedelta(days=days))
        elif cfg.ics_path.strip():
            ics_path = cfg.ics_path.strip()
            if ics_path.startswith(("http://", "https://")):
                response = httpx.get(ics_path, timeout=cfg.timeout_s, follow_redirects=True)
                response.raise_for_status()
                text = response.text
            else:
                file_path = Path(ics_path).expanduser()
                if not file_path.is_file():
                    return f"Fichier ICS introuvable : {file_path}"
                text = file_path.read_text(encoding="utf-8", errors="replace")
        else:
            return (
                "Aucun agenda configuré. Renseigne `tools.calendar.ics_path` "
                "ou `tools.calendar.caldav_url`."
            )

        lines = _upcoming_lines(_parse_events(text), now, days)
        if not lines:
            return f"Aucun événement dans les {days} prochains jours."
        return "\n".join(lines)

    return [
        Tool(
            name="calendar_upcoming",
            description=(
                "Liste les prochains événements de l'agenda configuré "
                "(export ICS ou CalDAV)."
            ),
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
