"""
Dates handler.

Repairs the created and modified dates in the head table when a font stores
them in a form fontTools has to guess at:

- a Unix time (seconds since 1970) where OpenType wants seconds since 1904.
  fontTools warns "'created' timestamp seems very low; regarding as unix
  timestamp" and adds the difference in memory only.
- a value with bytes set above 32 bits ("timestamp out of range; ignoring
  top bytes").

fontTools has already applied its guess when the table is read, so the stored
bytes are checked here, not the values fontTools hands back.
"""

import struct
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple

try:
    from fontTools.ttLib import TTFont
except ImportError:
    TTFont = None  # Type hint fallback

from .base_handler import TableHandler
from ..data_models import HANDLER_DATES

# Seconds from 1904-01-01 (OpenType's epoch) to 1970-01-01 (Unix's).
MAC_EPOCH_OFFSET = 2082844800
# 1984-01-01 as a Unix time: a smaller value is not a believable font date.
EARLIEST_UNIX = 441763200
# created sits at byte 20 of head, modified right after it; both are 8 bytes.
_STAMPS_AT = 20


def _stored_stamps(font: TTFont) -> Optional[Dict[str, int]]:
    """The created and modified values as stored in the file, or None when the raw table can't be read."""
    reader = getattr(font, "reader", None)
    if reader is None or "head" not in reader:
        return None
    data = reader["head"]
    if len(data) < _STAMPS_AT + 16:
        return None
    created, modified = struct.unpack(">QQ", data[_STAMPS_AT:_STAMPS_AT + 16])
    return {"created": created, "modified": modified}


def _is_sound(raw: int) -> bool:
    """True when fontTools reads the value as stored (no warning, no guess)."""
    return MAC_EPOCH_OFFSET <= raw <= 0xFFFFFFFF


def _from_unix(raw: int, now_unix: int) -> Optional[int]:
    """The OpenType value for a stored Unix time, or None when the value isn't a believable date."""
    low = raw & 0xFFFFFFFF
    if low >= MAC_EPOCH_OFFSET:
        return low  # only the top bytes were wrong
    if EARLIEST_UNIX <= low <= now_unix + 86400:
        return low + MAC_EPOCH_OFFSET
    return None


def _describe_stored(raw: int) -> str:
    low = raw & 0xFFFFFFFF
    if raw > 0xFFFFFFFF:
        return f"0x{raw:016X} (out of range)"
    if EARLIEST_UNIX <= low:
        return f"{low} (a Unix time)"
    return f"{low} (not a date)"


def format_mac_date(value: int) -> str:
    """A head date as 'YYYY-MM-DD HH:MM UTC'."""
    moment = datetime.fromtimestamp(value - MAC_EPOCH_OFFSET, tz=timezone.utc)
    return moment.strftime("%Y-%m-%d %H:%M UTC")


class DatesHandler(TableHandler):
    """
    Repairs head.created and head.modified.

    A stored Unix time that reads as a believable date (1984 to now) keeps that
    date, converted to OpenType's 1904 epoch. A value that isn't a date at all
    gets a stand-in: modified becomes the time of this run, created becomes the
    font's modified date (repaired first, so it never lands after modified).
    """

    def __init__(self, font: TTFont, verbose: bool = False):
        super().__init__(font, verbose)
        self._stored: Optional[Dict[str, int]] = None

    def get_table_name(self) -> str:
        return HANDLER_DATES.full_name

    def validate(self) -> Dict[str, Dict[str, Any]]:
        self._stored = _stored_stamps(self.font)
        if self._stored is None:
            self._track_validation("dates_readable", True, "Stored dates not available; skipped")
            return self.validations
        for stamp, raw in self._stored.items():
            sound = _is_sound(raw)
            self._track_validation(
                f"{stamp}_valid",
                sound,
                f"{stamp}: {format_mac_date(raw)}" if sound else f"{stamp}: {_describe_stored(raw)}",
            )
        return self.validations

    def fix(self) -> bool:
        if not self._stored or "head" not in self.font:
            return False
        head = self.font["head"]
        now_unix = int(time.time())
        changed = False

        new_values: Dict[str, Tuple[int, str]] = {}
        for stamp in ("modified", "created"):  # modified first: created may borrow it
            raw = self._stored[stamp]
            if _is_sound(raw):
                continue
            value = _from_unix(raw, now_unix)
            note = ""
            if value is None:
                if stamp == "modified":
                    value, note = now_unix + MAC_EPOCH_OFFSET, " (time of this run)"
                else:
                    value, note = head.modified, " (copied from modified)"
            new_values[stamp] = (value, note)
            setattr(head, stamp, value)
            changed = True

        for stamp in ("created", "modified"):
            if stamp in new_values:
                value, note = new_values[stamp]
                self._track_change(stamp, _describe_stored(self._stored[stamp]), format_mac_date(value) + note, True)
        return changed
