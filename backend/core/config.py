from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/watersportskaki"
    SECRET_KEY: str = "change-me-in-production"
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:8081"]
    NEA_BASE_URL: str = "https://api-open.data.gov.sg/v2/real-time/api"
    CHECKIN_RADIUS_METRES: int = 300
    # The hourly wind outlook on the Right now page. Off until you turn it on (WSK_HOURLY_OUTLOOK=1).
    WSK_HOURLY_OUTLOOK: bool = False
    # MET Norway requires every request to say who is asking, with a way to contact us.
    MET_USER_AGENT: str = "WaterSportsKaki/1.0 https://www.watersportskaki.sg"
    MET_BASE_URL: str = "https://api.met.no/weatherapi/locationforecast/2.0/compact"

    class Config:
        env_file = ".env"

settings = Settings()
