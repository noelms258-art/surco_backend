from datetime import timedelta
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    DATABASE_URL = os.getenv("DATABASE_URL")

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

    DEBUG = os.getenv("DEBUG", "False").lower() == "true"

    # Opcional
    JSON_SORT_KEYS = False