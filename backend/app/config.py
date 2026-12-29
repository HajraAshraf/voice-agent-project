from datetime import timedelta
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Local development keeps all settings in one .env at the project root.
# In production the file doesn't exist and real environment variables are used.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str

    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    livekit_agent_name: str = "support-agent"
    # The agent registers under this name too (lk agent dev reads the same variable),
    # so the backend's calls reach the running agent and not some other copy.
    # Leave it empty in production: empty means LiveKit Cloud's "production" deployment.
    livekit_agent_deployment: str = ""
    # The agent sends this with every tool request, so only the agent can act on a call.
    # Make one with: openssl rand -hex 32
    agent_api_key: str
    # Lets the admin page add and remove the PDFs the agent answers from. Empty turns the
    # admin API off. Make one with: openssl rand -hex 32
    admin_api_key: str = ""

    # Limits for the public demo, because every call minute uses paid speech and AI models.
    # The agent hangs up at max_call_seconds. Days are counted from midnight UTC.
    max_call_seconds: int = 180
    calls_per_customer_per_day: int = 3
    calls_per_day: int = 10

    # Changes the agent makes to orders. A refund above the limit waits for a person to
    # approve it on the admin page. A read-back the customer hasn't said yes to within
    # request_minutes lapses, and one call can make at most actions_per_call changes.
    refund_review_above_rupees: int = 10_000
    request_minutes: int = 5
    actions_per_call: int = 3

    session_days: int = 7
    call_token_minutes: int = 15
    # Browsers only send a Secure cookie over HTTPS, so this is off for localhost.
    cookie_secure: bool = False

    @property
    def session_lifetime(self) -> timedelta:
        return timedelta(days=self.session_days)

    @property
    def call_token_lifetime(self) -> timedelta:
        return timedelta(minutes=self.call_token_minutes)


settings = Settings()
