"""Independent reference for WrapScope interface v1.0."""


def _fields(record, names, label):
    if not isinstance(record, dict):
        raise ValueError(f"{label} must be a dict")
    required = set(names.split())
    missing = required.difference(record)
    if missing:
        raise ValueError(f"{label} missing fields: {', '.join(sorted(missing))}")
    if record.keys() != required:
        raise ValueError(f"{label} contains unexpected fields")


def _integer(record, key):
    value = record[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    return value


def _bounded(record, key, minimum, limit):
    value = _integer(record, key)
    if not minimum <= value < limit:
        raise ValueError(f"{key} must satisfy {minimum} <= {key} < {limit}")
    return value


def expected_timeout(case: dict) -> dict:
    """Return the first eligible poll or the reason it cannot fire."""
    _fields(case, "width_bits direction origin timeout poll_step max_ticks", "case")
    width = _integer(case, "width_bits")
    if width not in (16, 24, 32):
        raise ValueError("width_bits must be 16, 24, or 32")
    if not isinstance(case["direction"], str) or case["direction"] not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    period = 1 << width
    _bounded(case, "origin", 0, period)
    timeout = _bounded(case, "timeout", 0, period)
    step = _bounded(case, "poll_step", 1, period)
    budget = _bounded(case, "max_ticks", 0, 1 << 31)

    # Integer ceiling division counts poll intervals. True elapsed ticks
    # start at zero for either direction, regardless of the counter origin.
    first = ((timeout + step - 1) // step) * step
    if first >= period:
        return {"status": "OUT_OF_CONTRACT", "fired_after": None}
    if first > budget:
        return {"status": "HANG", "fired_after": None}
    return {"status": "FIRED", "fired_after": first}


def expected_read64(case: dict) -> dict:
    """Return every 64-bit value that existed during the read."""
    _fields(case, "origin64 inject", "case")
    origin = _bounded(case, "origin64", 0, 1 << 64)
    if not isinstance(case["inject"], bool):
        raise ValueError("inject must be a bool")
    if case["inject"]:
        # The tick after the largest 64-bit time is zero.
        return {"allowed": sorted((origin, (origin + 1) % (1 << 64)))}
    return {"allowed": [origin]}


def verdict(api: str, case: dict, observed: dict) -> str:
    """Compare an observation against the independently computed result."""
    if not isinstance(api, str) or api not in ("timeout", "read64"):
        raise ValueError("api must be 'timeout' or 'read64'")
    if api == "read64":
        allowed = expected_read64(case)["allowed"]
        _fields(observed, "value", "observed")
        return "PASS" if _integer(observed, "value") in allowed else "FAIL_TORN"

    expected = expected_timeout(case)
    if expected["status"] == "OUT_OF_CONTRACT":
        return "OUT_OF_CONTRACT"
    _fields(observed, "status fired_after", "observed")
    status = observed["status"]
    if not isinstance(status, str) or status not in ("FIRED", "HANG"):
        raise ValueError("observed status must be 'FIRED' or 'HANG'")
    elapsed = _integer(observed, "fired_after")
    if expected["status"] == "HANG":
        return "PASS" if status == "HANG" else "FAIL_EARLY"
    if status == "HANG":
        return "FAIL_HANG"
    if elapsed < expected["fired_after"]:
        return "FAIL_EARLY"
    if elapsed > expected["fired_after"]:
        return "FAIL_LATE"
    return "PASS"
