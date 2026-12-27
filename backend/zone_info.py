"""`ZoneInfo` for both interpreters: the image runs 3.12, the scheduled jobs still run on the 3.8 venv,
which has no `zoneinfo`. dateutil's zones honour `tzinfo=` and `astimezone` the same way (pytz's do not)."""
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from dateutil import tz as _tz

    def ZoneInfo(key):
        zone = _tz.gettz(key)
        if zone is None:
            raise LookupError(f"no time zone found with key {key}")
        return zone

__all__ = ["ZoneInfo"]
