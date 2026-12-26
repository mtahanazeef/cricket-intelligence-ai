def host_ok(host: str | None, allowed: list[str]) -> bool:
    """Match Host header (port ignored) against allowed hosts. Supports '*' and '*.example.com'."""
    if not host:
        return False
    h = host.split(":")[0].lower()
    for a in allowed:
        a = a.lower()
        if a == "*" or h == a or (a.startswith("*.") and (h == a[2:] or h.endswith(a[1:]))):
            return True
    return False
