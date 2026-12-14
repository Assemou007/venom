from datetime import datetime
from zoneinfo import ZoneInfo

from venom.config import CalendarConfig
from venom.tools.calendar import (
    _caldav_query,
    _extract_caldav_ics,
    _parse_dt,
    _parse_events,
    _upcoming_lines,
    build_calendar_tools,
)

PARIS = ZoneInfo("Europe/Paris")

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
SUMMARY:Réunion projet
DTSTART;TZID=Europe/Paris:20261215T100000
DTEND;TZID=Europe/Paris:20261215T110000
LOCATION:Bureau
END:VEVENT
BEGIN:VEVENT
SUMMARY:Déjeuner
DTSTART;VALUE=DATE:20261216
END:VEVENT
END:VCALENDAR
"""


def test_parse_datetime_with_timezone():
    parsed, all_day = _parse_dt("20261215T100000", {"TZID": "Europe/Paris"})
    assert parsed is not None
    assert parsed.hour == 10
    assert parsed.tzinfo is not None
    assert all_day is False


def test_parse_all_day():
    parsed, all_day = _parse_dt("20261216", {})
    assert parsed is not None
    assert all_day is True


def test_upcoming_events_are_sorted_and_formatted():
    events = _parse_events(ICS)
    now = datetime(2026, 12, 15, 8, 0, tzinfo=PARIS)
    lines = _upcoming_lines(events, now, days=7)
    assert len(lines) == 2
    assert "Réunion projet" in lines[0]
    assert "10:00–11:00" in lines[0]
    assert "Bureau" in lines[0]
    assert "Déjeuner" in lines[1]
    assert "toute la journée" in lines[1]


def test_old_events_are_filtered_out():
    events = _parse_events(ICS)
    now = datetime(2027, 1, 1, 8, 0, tzinfo=PARIS)
    assert _upcoming_lines(events, now, days=7) == []


def test_caldav_query_contains_time_range():
    start = datetime(2026, 12, 15, 0, 0, tzinfo=PARIS)
    end = datetime(2026, 12, 22, 0, 0, tzinfo=PARIS)
    query = _caldav_query(start, end)
    assert 'start="20261214T230000Z"' in query
    assert 'end="20261221T230000Z"' in query


def test_extract_caldav_ics_from_multistatus():
    xml = f"""<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:response>
    <d:propstat>
      <d:prop>
        <c:calendar-data>{ICS}</c:calendar-data>
      </d:prop>
    </d:propstat>
  </d:response>
</d:multistatus>"""
    text = _extract_caldav_ics(xml)
    assert "BEGIN:VCALENDAR" in text
    assert "Réunion projet" in text


def test_builder_registers_calendar_tool_for_caldav():
    tools = build_calendar_tools(
        CalendarConfig(caldav_url="https://calendar.example.com/dav/")
    )
    assert [tool.name for tool in tools] == ["calendar_upcoming"]
