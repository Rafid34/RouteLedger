"""Run the real SDK in a fresh interpreter with network access denied from startup."""

import asyncio
import subprocess
import sys
from pathlib import Path


def test_litellm_mock_offline():
    subprocess.run([sys.executable, "-m", "tests.test_providers"], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=90)


async def exercise_gateway():
    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport, AsyncClient

    from app.main import create_app

    async with LifespanManager(create_app()) as manager:
        async with AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://test") as client:
            for question, tier in [("Hello", "economy"), ("Design a system", "standard"),
                                   ("Prove it", "premium")]:
                chat = {"model": "auto", "messages": [{"role": "user", "content": question}],
                        "max_completion_tokens": 1}
                response = await client.post("/v1/chat/completions", json=chat)
                assert response.status_code == 200
                body = response.json()
                assert body["model"] == tier
                assert body["choices"][0]["message"]["content"] == "OK"
                assert body["usage_source"] == "simulated"
                assert body["usage"]["completion_tokens"] == 1
                assert body["usage"]["prompt_tokens"] == (len(question) + 3) // 4 + 4


if __name__ == "__main__":
    import socket

    network_events = []

    def block_network(event, args):
        # Windows asyncio needs a loopback socket pair for its event loop.
        if event == "socket.getaddrinfo" or (
            event == "socket.connect" and args[0].family in (socket.AF_INET, socket.AF_INET6)
            and args[1][0] not in ("127.0.0.1", "::1")
        ):
            network_events.append(event)
            raise RuntimeError("External network disabled in SDK integration test")

    sys.addaudithook(block_network)
    asyncio.run(exercise_gateway())
    assert not network_events, network_events
