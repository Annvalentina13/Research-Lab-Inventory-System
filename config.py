"""
config.py - all settings in ONE place.
The secrets (SECRET_KEY and DB password) live in the private .env file,
NOT in this code. This file only reads them.
"""
import os

from dotenv import load_dotenv

# Read the .env sticky note (it sits next to this file) before anything else.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


def _required(name):
    """Get a setting that MUST exist. Stop with a clear message if it doesn't."""
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Missing setting {name}. Create the .env file next to app.py "
            f"and add a line like {name}=your-value"
        )
    return value


class Config:
    # Used by Flask to protect login sessions. Lives in .env.
    SECRET_KEY = _required("RLIMS_SECRET_KEY")

    # MySQL connection details
    DB_HOST = os.environ.get("RLIMS_DB_HOST", "localhost")
    DB_PORT = int(os.environ.get("RLIMS_DB_PORT", 3306))
    DB_USER = os.environ.get("RLIMS_DB_USER", "root")
    DB_PASSWORD = _required("RLIMS_DB_PASSWORD")
    DB_NAME = os.environ.get("RLIMS_DB_NAME", "rlims")