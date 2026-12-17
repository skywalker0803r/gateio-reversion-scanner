import os

from dotenv import load_dotenv


load_dotenv()


def env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def env_int(name: str, default: int) -> int:
    return int(os.getenv(name, str(default)))


TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
INTERVAL = os.getenv("INTERVAL", "1h")
MIN_QUOTE_VOLUME_USDT = env_float("MIN_QUOTE_VOLUME_USDT", 1_000_000)
BB_LEN = env_int("BB_LEN", 20)
BB_STD = env_float("BB_STD", 2.5)
RSI_LEN = env_int("RSI_LEN", 14)
TOP_N = env_int("TOP_N", 10)
BASE_URL = "https://api.gateio.ws/api/v4"
