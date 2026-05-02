"""
Configuration settings for backend application.
"""

import os
from pathlib import Path

# Data storage directory
BASE_DATA_DIR = Path(os.getenv("PPG_DATA_DIR", "./data"))
RECORDS_DIR = BASE_DATA_DIR / "records"

# Database
DB_DIR = BASE_DATA_DIR / "db"
DB_FILE = DB_DIR / "heart_rate.db"
DATABASE_URL = f"sqlite+aiosqlite:///{DB_FILE}"

# Backend settings
HOST = os.getenv("PPG_HOST", "0.0.0.0")
PORT = int(os.getenv("PPG_PORT", "8000"))
RELOAD = os.getenv("PPG_RELOAD", "True").lower() == "true"

# Simulator settings
SIMULATOR_POST_URL = f"http://localhost:{PORT}/api/device/push"

# Recording settings
MAX_RECORDING_POINTS = 180000  # 1 hour @ 50Hz
SAMPLE_RATE = 50  # Hz


def ensure_directories():
    """Create necessary directories if they don't exist."""
    BASE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)


# Initialize directories on import
ensure_directories()
