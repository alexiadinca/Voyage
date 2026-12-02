from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuration loaded from environment variables / backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    environment: str = "development"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Supabase (server-side only – never expose the service role key to the browser)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    database_url: str = ""

    # Brevo API (emails sent by the backend, such as the welcome email)
    brevo_api_key: str = ""
    brevo_api_url: str = "https://api.brevo.com/v3"
    brevo_sender_email: str = ""
    brevo_sender_name: str = "Voyage"

    # Public address of the web app, used for links in emails
    app_url: str = "http://localhost:3000"

    # OpenAI (assistant)
    openai_api_key: str = ""
    openai_model: str = ""

    # External data services
    open_meteo_base_url: str = "https://api.open-meteo.com/v1"
    overpass_api_url: str = "https://overpass-api.de/api/interpreter"
    weather_rain_threshold: int = 60

    # ML
    model_artifact_path: str = "../ml/artifacts/destination_ranker.joblib"

    # Trip planning rules
    trip_max_duration_days: int = 7

    # Admin panel bootstrap accounts (comma-separated, case-insensitive)
    admin_emails: str = ""

    @property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(
            email.strip().lower() for email in self.admin_emails.split(",") if email.strip()
        )


settings = Settings()
