"""The local .env file: which settings exist, how to read them and how to write them.

Every setting the tool, Docker Compose and the tools/ scripts read from .env is listed
in SETTINGS below. That list drives the setup wizard (./dev env), the readiness checks
and .env.example, so a new setting only needs to be added here.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import secrets
import tempfile

from tab2strategy.domain.model_bindings import GUID

PLACEHOLDER_PREFIX = "REPLACE_"

GROUPS = {
    "warehouse": (
        "Local warehouse",
        "The PostgreSQL database that Docker runs on this machine. The passwords are generated "
        "for you and never need typing; the warehouse stores them on its first start.",
    ),
    "strategy": (
        "Strategy",
        "Needed only for live runs, which sign in to Strategy and save objects there. "
        "Ask the project owner for these values.",
    ),
    "sds": (
        "Strategy SDS agent",
        "Needed only by whoever runs tools/provision_strategy_sds.py to connect Strategy to the "
        "warehouse. Most teammates leave these empty.",
    ),
    "tableau": (
        "Tableau Server or Tableau Cloud",
        "Needed only to download workbooks from a server. Working with local .twb/.twbx files "
        "needs none of this.",
    ),
}


@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    help: str
    kind: str = "text"  # text, secret, generated, url, guid, port, choice
    default: str = ""
    required: bool = False  # required for its group to be usable
    choices: tuple = ()

    @property
    def is_secret(self):
        return self.kind in ("secret", "generated")


SETTINGS = (
    Setting("PGDATABASE", "warehouse", "Database name.", default="tab2strategy", required=True),
    Setting(
        "PGADMIN_USER", "warehouse", "Warehouse administrator name.", "text", "poc_owner", True
    ),
    Setting("PGADMIN_PASSWORD", "warehouse", "Warehouse administrator password.", "generated"),
    Setting(
        "PGHOST_PORT",
        "warehouse",
        "Port on this machine where the warehouse listens.",
        "port",
        "54329",
        True,
    ),
    Setting(
        "WAREHOUSE_DOCKER_PROJECT",
        "warehouse",
        "Docker project name of this copy's warehouse. Two copies of the project on one "
        "machine need different names, or one would take over the other's warehouse. A new "
        ".env gets a name of its own; empty means tab2strategy.",
        "docker",
        "tab2strategy",
    ),
    Setting(
        "TABLEAU_READER_PASSWORD",
        "warehouse",
        "Password of the read-only user poc_tableau_ro. Type it into Tableau Desktop to open "
        "the example workbooks.",
        "generated",
    ),
    Setting(
        "STRATEGY_READER_PASSWORD",
        "warehouse",
        "Password of the read-only user poc_strategy_ro, which Strategy uses to read the "
        "warehouse.",
        "generated",
    ),
    Setting(
        "POC_READER_PASSWORD",
        "warehouse",
        "Password of the read-only user poc_migration_ro, which this tool uses for "
        "reference queries.",
        "generated",
    ),
    Setting(
        "STRATEGY_LIBRARY_URL",
        "strategy",
        "Strategy Library address, starting with https://, for example "
        "https://strategy.example.com/MicroStrategyLibrary",
        "url",
        required=True,
    ),
    Setting(
        "STRATEGY_PROJECT_ID",
        "strategy",
        "ID of the Strategy project to migrate into: 32 letters and digits.",
        "guid",
        required=True,
    ),
    Setting(
        "STRATEGY_USERNAME",
        "strategy",
        "Your Strategy user name. Leave empty if you sign in with an API token.",
    ),
    Setting("STRATEGY_PASSWORD", "strategy", "Your Strategy password.", "secret"),
    Setting(
        "STRATEGY_LOGIN_MODE",
        "strategy",
        "How the user name and password are checked: 1 = Strategy account, 16 = LDAP.",
        "choice",
        "1",
        choices=("1", "16"),
    ),
    Setting(
        "STRATEGY_API_TOKEN",
        "strategy",
        "Strategy API token. Use this instead of a user name and password if your team "
        "issues tokens.",
        "secret",
    ),
    Setting(
        "STRATEGY_WAREHOUSE_DATASOURCE_ID",
        "strategy",
        "ID of the Strategy datasource that reads the same warehouse. Ask the project owner, "
        "or leave empty if you will run tools/provision_strategy_sds.py, which fills it in.",
        "guid",
        required=True,
    ),
    Setting(
        "STRATEGY_DASHBOARD_TEMPLATE_ID",
        "strategy",
        "Optional. ID of a verified dashboard template with one empty grid and no datasets.",
        "guid",
    ),
    Setting(
        "STRATEGY_EXPECTED_BUILD",
        "strategy",
        "Optional. The Strategy version you expect, recorded next to the version Strategy reports.",
    ),
    Setting("STRATEGY_SDS_AGENT_ID", "sds", "ID of the SDS agent.", required=True),
    Setting("STRATEGY_SDS_AGENT_NAME", "sds", "Name of the SDS agent.", required=True),
    Setting(
        "SDS_DOCKER_PROJECT",
        "sds",
        "Docker project name of the SDS agent. Its container is this name plus -agent, and "
        "its volumes keep the agent's registration: keep the name an agent was started with.",
        "docker",
        "t2s-sds",
    ),
    Setting(
        "STRATEGY_SDS_DATASOURCE_PREFIX",
        "sds",
        "Start of the names given to the warehouse datasource in Strategy (PREFIX_SDS) and "
        "its login in the agent (PREFIX_RO). Keep the prefix an existing datasource has.",
        "text",
        "T2S_PostgreSQL",
    ),
    Setting(
        "TABLEAU_SERVER_URL",
        "tableau",
        "Tableau Server or Tableau Cloud address, starting with https://",
        "url",
        required=True,
    ),
    Setting(
        "TABLEAU_SITE_ID",
        "tableau",
        "Site name as it appears in the address after /site/. Leave empty for the default site.",
    ),
    Setting(
        "TABLEAU_PAT_NAME",
        "tableau",
        "Name of your Tableau personal access token (My Account Settings).",
        required=True,
    ),
    Setting(
        "TABLEAU_PAT_SECRET", "tableau", "Secret of that personal access token.", "secret", "", True
    ),
)
BY_KEY = {s.key: s for s in SETTINGS}
_PLAIN = re.compile(r"[A-Za-z0-9_./:@+,=-]*\Z")

# The name people see for each setting in the TUI's Settings tab.
LABELS = {
    "PGDATABASE": "Database name",
    "PGADMIN_USER": "Administrator name",
    "PGADMIN_PASSWORD": "Administrator password",
    "PGHOST_PORT": "Port on this machine",
    "WAREHOUSE_DOCKER_PROJECT": "Docker project name",
    "SDS_DOCKER_PROJECT": "SDS Docker project name",
    "STRATEGY_SDS_DATASOURCE_PREFIX": "Datasource name prefix",
    "TABLEAU_READER_PASSWORD": "Tableau reader password",
    "STRATEGY_READER_PASSWORD": "Strategy reader password",
    "POC_READER_PASSWORD": "Tool reader password",
    "STRATEGY_LIBRARY_URL": "Library address",
    "STRATEGY_PROJECT_ID": "Project ID",
    "STRATEGY_USERNAME": "User name",
    "STRATEGY_PASSWORD": "Password",
    "STRATEGY_LOGIN_MODE": "Sign-in type",
    "STRATEGY_API_TOKEN": "API token",
    "STRATEGY_WAREHOUSE_DATASOURCE_ID": "Warehouse datasource ID",
    "STRATEGY_DASHBOARD_TEMPLATE_ID": "Blank dashboard template ID",
    "STRATEGY_EXPECTED_BUILD": "Expected Strategy version",
    "STRATEGY_SDS_AGENT_ID": "Agent ID",
    "STRATEGY_SDS_AGENT_NAME": "Agent name",
    "TABLEAU_SERVER_URL": "Server address",
    "TABLEAU_SITE_ID": "Site name",
    "TABLEAU_PAT_NAME": "Access token name",
    "TABLEAU_PAT_SECRET": "Access token secret",
}
# The warehouse settings must match the database Docker created with them, so they are
# changed only with ./dev env --review, which explains how to rebuild the warehouse.
READ_ONLY_GROUPS = ("warehouse",)


def is_placeholder(value):
    return (value or "").startswith(PLACEHOLDER_PREFIX)


def generate_password():
    """A strong random password using only letters, digits, - and _ (safe everywhere)."""
    return secrets.token_urlsafe(24)


def parse(text):
    """Read KEY=value lines. Surrounding matching quotes are removed, as Docker Compose does."""
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export ") :].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def read(path):
    path = Path(path)
    return parse(path.read_text(encoding="utf-8")) if path.exists() else {}


def quote(value):
    """Write a value so that both this tool and Docker Compose read it back unchanged."""
    if "\n" in value or "\r" in value:
        raise ValueError("Values cannot span several lines")
    if _PLAIN.match(value):
        return value
    if "'" in value:
        raise ValueError("Values that contain a single quote (') cannot be stored in .env")
    # Single quotes stop Docker Compose from expanding $ and keep spaces and # intact.
    return "'" + value + "'"


def check(setting, value):
    """Return a problem description, or None when the value is acceptable."""
    if not value:
        return None
    if is_placeholder(value):
        return "still the .env.example placeholder"
    if setting.kind == "url":
        from urllib.parse import urlsplit

        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.hostname:
            return "must start with https:// and include a host name"
        if parts.username or parts.password:
            return "must not contain a user name or password"
    elif setting.kind == "guid" and not GUID.match(value):
        return "must be 32 letters (A-F) and digits, without dashes"
    elif setting.kind == "port" and not (value.isdigit() and 1024 <= int(value) <= 65535):
        return "must be a number between 1024 and 65535"
    elif setting.kind == "choice" and value not in setting.choices:
        return "must be one of " + ", ".join(setting.choices)
    elif setting.kind == "docker" and not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
        return "must be lower-case letters, digits, - and _, starting with a letter or digit"
    elif setting.kind == "generated" and len(value) < 12:
        return "must be at least 12 characters"
    return None


def normalize(setting, value):
    value = value.strip()
    if setting.kind == "guid":
        value = value.replace("-", "").upper()
    if setting.kind == "url":
        value = value.rstrip("/")
    return value


def group_status(values, group):
    """Return (ready, problems) for one group of settings."""
    problems = []
    for s in SETTINGS:
        if s.group != group:
            continue
        value = values.get(s.key, "")
        problem = check(s, value)
        if problem:
            problems.append(f"{s.key} {problem}")
        elif not value and (s.required or s.kind == "generated"):
            problems.append(f"{s.key} is empty")
    if group == "strategy":
        token = values.get("STRATEGY_API_TOKEN")
        login = values.get("STRATEGY_USERNAME") and values.get("STRATEGY_PASSWORD")
        if not token and not login:
            problems.append("set STRATEGY_USERNAME and STRATEGY_PASSWORD, or STRATEGY_API_TOKEN")
    return not problems, problems


def fill_generated(values):
    """Give every empty or placeholder warehouse setting its default or a new password.

    Existing real values are never changed. Returns the keys that were filled.
    """
    filled = []
    # A warehouse whose administrator password is new has never been started. Give it
    # its own Docker project name and a free port, so it cannot take over the warehouse
    # of another copy of the project on this machine.
    admin = values.get("PGADMIN_PASSWORD", "")
    fresh = not admin or is_placeholder(admin)
    for s in SETTINGS:
        current = values.get(s.key, "")
        if current and not is_placeholder(current):
            continue
        if s.kind == "generated":
            values[s.key] = generate_password()
            filled.append(s.key)
        elif fresh and s.key == "WAREHOUSE_DOCKER_PROJECT":
            values[s.key] = "t2s-warehouse-" + secrets.token_hex(3)
        elif fresh and s.key == "PGHOST_PORT":
            values[s.key] = str(free_port(int(s.default)))
        elif s.default:
            values[s.key] = s.default
    return filled


def free_port(start):
    """The first port from start upward that nothing on this machine listens on."""
    import socket

    for port in range(start, start + 100):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    return start


def _wrap(text, prefix="# ", width=88):
    import textwrap

    return [prefix + line for line in textwrap.wrap(text, width - len(prefix))]


def render(values, example=False):
    """Produce the text of a .env file, grouped and commented, in SETTINGS order."""
    if example:
        lines = [
            "# Template listing every setting of the local .env file. Do not put real values here.",
            "# ./dev env creates .env from this list and generates the passwords for you.",
            "# This template is produced from tab2strategy/adapters/environment/settings_file.py:",
            "# ./dev env --print-example > .env.example",
            "",
        ]
    else:
        lines = [
            "# Local settings and secrets for tab2strategy.",
            "# Never commit this file. Create or update it with: ./dev env",
            "",
        ]
    for group, (title, description) in GROUPS.items():
        lines.append("# " + "=" * 70)
        lines.append("# " + title)
        lines.extend(_wrap(description))
        lines.append("# " + "=" * 70)
        for s in SETTINGS:
            if s.group != group:
                continue
            lines.extend(_wrap(s.help))
            if example:
                value = (
                    "REPLACE_WITH_RANDOM_STRONG_PASSWORD" if s.kind == "generated" else s.default
                )
            else:
                value = values.get(s.key, s.default)
            lines.append(f"{s.key}={quote(value)}")
        lines.append("")
    extra = [k for k in values if k not in BY_KEY]
    if extra and not example:
        lines.append("# Other settings, kept as they were")
        lines.extend(f"{k}={quote(values[k])}" for k in extra)
        lines.append("")
    return "\n".join(lines)


def write(path, values):
    """Replace the file atomically, readable only by you."""
    path = Path(path)
    text = render(values)
    descriptor, temporary = tempfile.mkstemp(prefix=".env.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def update(path, key, value):
    """Check and save one setting, keeping the previous file as .env.backup.

    Returns a problem description and saves nothing when the value is not acceptable.
    """
    setting = BY_KEY[key]
    if setting.group in READ_ONLY_GROUPS:
        return "change warehouse settings with ./dev env --review"
    value = normalize(setting, value)
    problem = check(setting, value)
    if problem:
        return problem
    try:
        quote(value)
    except ValueError as error:
        return str(error)
    path = Path(path)
    if path.exists():
        backup = path.with_name(path.name + ".backup")
        backup.write_bytes(path.read_bytes())
        backup.chmod(0o600)
    set_value(path, key, value)
    return None


def set_value(path, key, value):
    """Update one setting in place, keeping everything else."""
    values = read(path)
    values[key] = value
    write(path, values)
