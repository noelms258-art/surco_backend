import os
from dotenv import load_dotenv

load_dotenv()

SIE_X_BASE_URL = os.getenv("SIE_X_BASE_URL", "")
SIE_X_NOMBRE_APP = os.getenv("SIE_X_NOMBRE_APP", "SURCO")
SIE_X_TIMEOUT = 30