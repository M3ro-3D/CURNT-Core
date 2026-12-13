from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, time as clock_time
from typing import Any

DEFAULT_NIGHT_START = "00:00"
DEFAULT_NIGHT_END = "00:00"


def parse_hhmm(value: Any, default: str) -> clock_time:
    raw = str(value or default).strip()
    try:
        hour, minute = (int(part) for part in raw.split(":", 1))
        return clock_time(hour=hour, minute=minute)
    except (TypeError, ValueError):
        hour, minute = (int(part) for part in default.split(":", 1))
        return clock_time(hour=hour, minute=minute)


def time_window_active(now: datetime, start: clock_time, end: clock_time) -> bool:
    current = now.timetz().replace(tzinfo=None)
    if start == end:
        return False
    if start < end:
        return start <= current < end
    return current >= start or current < end


@dataclass(frozen=True)
class NightWindowStatus:
    active: bool
    seconds_until_end: int
    start_text: str
    end_text: str
    start: clock_time
    end: clock_time


def _night_start_day(label, start: clock_time, end: clock_time):
    """Early-morning non-wrapping windows belong to the preceding night.

    E.g. weekend 01:00–09:00 applies to Saturday and Sunday mornings,
    not Friday and Saturday mornings. Late-evening and wrapping windows
    begin on the nominal Friday/Saturday calendar date.
    """
    return label + timedelta(days=1) if start < end and start.hour < 12 else label


def _night_slots(display: dict[str, Any], now: datetime):
    start_std = str(display.get('night_start', DEFAULT_NIGHT_START) or DEFAULT_NIGHT_START)
    end_std = str(display.get('night_end', DEFAULT_NIGHT_END) or DEFAULT_NIGHT_END)
    start_week = str(display.get('night_weekend_start', '') or '').strip()
    end_week = str(display.get('night_weekend_end', '') or '').strip()
    # Invalid/incomplete private configurations stay on the existing schedule.
    weekend = bool(start_week and end_week)
    base = now.date()
    slots=[]
    for delta in range(-2, 4):
        label=base+timedelta(days=delta)
        selected_weekend=weekend and label.weekday() in (4, 5)
        start_text,end_text=(start_week,end_week) if selected_weekend else (start_std,end_std)
        start=parse_hhmm(start_text,DEFAULT_NIGHT_START)
        end=parse_hhmm(end_text,DEFAULT_NIGHT_END)
        if start==end:
            continue
        start_date=_night_start_day(label,start,end)
        start_at=datetime.combine(start_date,start,tzinfo=now.tzinfo)
        end_date=start_date+timedelta(days=1) if start>end else start_date
        end_at=datetime.combine(end_date,end,tzinfo=now.tzinfo)
        slots.append((start_at,end_at,start_text,end_text,start,end))
    return slots


def night_window_status(config: dict[str, Any] | None, now: datetime) -> NightWindowStatus:
    display=dict((config or {}).get('display',{})) if isinstance(config,dict) else {}
    std_start=str(display.get('night_start',DEFAULT_NIGHT_START) or DEFAULT_NIGHT_START)
    std_end=str(display.get('night_end',DEFAULT_NIGHT_END) or DEFAULT_NIGHT_END)
    slots=_night_slots(display,now)
    active_slots=[slot for slot in slots if slot[0]<=now<slot[1]]
    if active_slots:
        chosen=max(active_slots,key=lambda slot:slot[0])
        return NightWindowStatus(True,max(0,int((chosen[1]-now).total_seconds())),
                                 chosen[2],chosen[3],chosen[4],chosen[5])
    future_slots=[slot for slot in slots if slot[0]>now]
    if future_slots:
        chosen=min(future_slots,key=lambda slot:slot[0])
        return NightWindowStatus(False,0,chosen[2],chosen[3],chosen[4],chosen[5])
    return NightWindowStatus(False,0,std_start,std_end,
                             parse_hhmm(std_start,DEFAULT_NIGHT_START),parse_hhmm(std_end,DEFAULT_NIGHT_END))


def recent_night_end(config: dict[str, Any], now: datetime, *, minutes: int = 10) -> datetime | None:
    """Return the end of the actual completed night, not the next night's end."""
    if night_window_status(config, now).active:
        return None
    display = dict(config.get("display", {}))
    ended = [end for _, end, *_ in _night_slots(display, now)
             if end <= now < end + timedelta(minutes=minutes)]
    return max(ended) if ended else None


def night_ends_today(config: dict[str, Any], now: datetime) -> bool:
    """Whether today's schedule contains an actual night end."""
    display = dict(config.get("display", {}))
    return any(end.date() == now.date() for _, end, *_ in _night_slots(display, now))


def night_mode_active(config: dict[str, Any] | None, now: datetime) -> bool:
    return night_window_status(config, now).active
