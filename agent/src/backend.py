"""The agent's only way to see or change customer data, or to search the store's policies:
the backend's tool endpoints.

The backend works out the customer from the call ID and writes every request to its tool
log, so the agent never needs, and never gets, database access.
"""

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger("support-agent")


class BackendUnavailable(Exception):
    """The backend couldn't be reached, or refused the agent."""


class ToolRefused(Exception):
    """The tool ran but couldn't do what was asked. The message is for the language model."""

    def __init__(self, message: str, summary: str) -> None:
        super().__init__(message)
        self.summary = summary


class Backend:
    def __init__(self, call_id: str) -> None:
        self.call_id = call_id
        key = os.environ.get("AGENT_API_KEY", "")
        if not key:
            logger.warning("AGENT_API_KEY is not set, so the agent can't look anything up")
        self._client = httpx.AsyncClient(
            base_url=os.environ.get("BACKEND_URL", "http://localhost:8000"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=httpx.Timeout(5.0),
        )

    async def use_tool(self, tool: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """Returns the tool's result and a one-line summary for the customer's screen."""
        try:
            response = await self._client.post(
                f"/agent/tools/{tool}", json={"call_id": self.call_id, "arguments": arguments}
            )
        except httpx.HTTPError as error:
            raise BackendUnavailable(f"backend not reachable: {error!r}") from error
        if response.status_code != 200:
            raise BackendUnavailable(f"backend answered {response.status_code}: {response.text}")
        body = response.json()
        if not body["ok"]:
            raise ToolRefused(body["error"], body["summary"])
        return body["result"], body["summary"]

    async def context(self) -> dict[str, Any] | None:
        """The customer's first name and notes from their last few calls. None if the backend
        can't be reached: the call goes ahead without them."""
        try:
            response = await self._client.get(f"/agent/calls/{self.call_id}/context")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            logger.warning("couldn't get the call's context", exc_info=True)
            return None

    async def call_ended(self, summary: str | None = None) -> None:
        """Mark the call over, leaving a note for the customer's next call if there is one."""
        try:
            await self._client.post(
                f"/agent/calls/{self.call_id}/ended",
                json={"summary": summary} if summary else None,
            )
        except httpx.HTTPError:
            logger.warning("couldn't tell the backend the call ended", exc_info=True)

    async def close(self) -> None:
        await self._client.aclose()
