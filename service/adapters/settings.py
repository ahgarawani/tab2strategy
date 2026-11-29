"""Load Strategy worker settings with process environment values taking precedence."""
import os


def load_settings(root):
    for line in (root / ".env").read_text().splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key, value)
    return os.environ
