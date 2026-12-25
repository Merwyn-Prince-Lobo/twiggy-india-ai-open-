import logging
from pathlib import Path

from dotenv import load_dotenv

logging.getLogger("httpx2").setLevel(logging.WARNING)
load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)