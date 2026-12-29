from httpx import AsyncClient

TEST_SECRET = "test-secret-that-is-long-enough-for-hs256"
TEST_AGENT_KEY = "test-agent-key"
TEST_ADMIN_KEY = "test-admin-key"
DEMO_PASSWORD = "voice-demo"


async def log_in(client: AsyncClient, email: str, password: str = DEMO_PASSWORD):
    return await client.post("/auth/login", json={"email": email, "password": password})
