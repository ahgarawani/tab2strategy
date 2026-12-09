"""Read-only Strategy discovery through the official optional mstrio-py SDK."""

from importlib.metadata import version
import os
from urllib.parse import urlsplit, urlunsplit


def library_base(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Strategy URL must be HTTPS without embedded credentials")
    path = parsed.path.rstrip("/")
    if path.endswith("/CustomApp"):
        path = path[: -len("/CustomApp")]
    if path.endswith("/api"):
        path = path[:-4]
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def connect(settings):
    from mstrio.connection import Connection

    kwargs = {
        "base_url": library_base(settings["STRATEGY_LIBRARY_URL"]) + "/api",
        "project_id": settings.get("STRATEGY_PROJECT_ID") or None,
        "ssl_verify": True,
        "verbose": False,
        "request_timeout": 30,
        "request_retry_on_timeout_count": 0,
    }
    if settings.get("STRATEGY_API_TOKEN"):
        kwargs.update(api_token=settings["STRATEGY_API_TOKEN"], login_mode=4096)
    else:
        kwargs.update(
            username=settings["STRATEGY_USERNAME"],
            password=settings["STRATEGY_PASSWORD"],
            login_mode=int(settings.get("STRATEGY_LOGIN_MODE") or 1),
        )
    return Connection(**kwargs)


def probe(settings=None, connection_factory=None, projects_reader=None):
    settings = os.environ if settings is None else settings
    base = library_base(settings.get("STRATEGY_LIBRARY_URL", ""))
    username = settings.get("STRATEGY_USERNAME", "")
    password = settings.get("STRATEGY_PASSWORD", "")
    token = settings.get("STRATEGY_API_TOKEN", "")
    if not token and not (username and password):
        raise ValueError(
            "Configure STRATEGY_USERNAME/STRATEGY_PASSWORD or STRATEGY_API_TOKEN locally; no credentials were sent"
        )
    if connection_factory is None:
        from mstrio.connection import Connection
        from mstrio.server.project import list_projects

        connection_factory = Connection
        projects_reader = lambda conn: list_projects(conn=conn, to_dictionary=True)
    kwargs = {
        "base_url": base + "/api",
        "ssl_verify": True,
        "verbose": False,
        "request_timeout": 30,
        "request_retry_on_timeout_count": 0,
    }
    if token:
        kwargs.update(api_token=token, login_mode=4096)
    else:
        kwargs.update(
            username=username,
            password=password,
            login_mode=int(settings.get("STRATEGY_LOGIN_MODE") or 1),
        )
    conn = connection_factory(**kwargs)
    try:
        projects = projects_reader(conn)
        # Only ID/name summaries are persisted, never session/auth objects.
        result = {
            "sdk": "mstrio-py",
            "sdk_version": version("mstrio-py")
            if connection_factory.__module__.startswith("mstrio")
            else "test-double",
            "library_url": base,
            "user_reported_build": settings.get("STRATEGY_EXPECTED_BUILD"),
            "authenticated_iserver_version": conn.iserver_version,
            "projects": [{"id": p.get("id"), "name": p.get("name")} for p in projects],
            "operations": "authentication and project discovery only; no model or dashboard writes",
        }
        return result
    finally:
        conn.close()
