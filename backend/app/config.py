import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./votex.db")
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY", "local-development-only-replace-before-deployment"
)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60
