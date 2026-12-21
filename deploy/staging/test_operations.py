import asyncio
import json

import httpx
import pytest
from starlette.responses import JSONResponse, PlainTextResponse

from deploy.staging.app import BODY_LIMIT, DeterministicGenerator, Operations


async def dispatch(app, path, **kwargs):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        return await client.post(path, **kwargs)


def test_deadline_keeps_the_slot_until_work_finishes():
    async def run():
        waiting, release = asyncio.Event(), asyncio.Event()

        async def slow(scope, receive, send):
            waiting.set()
            await release.wait()
            await JSONResponse({}, status_code=202)(scope, receive, send)

        app = Operations(slow, slots=1, deadline=0.03)
        first = asyncio.create_task(dispatch(app, "/answer"))
        await waiting.wait()
        assert (await first).status_code == 504
        blocked = await dispatch(app, "/answer")
        assert blocked.status_code == 503
        assert blocked.json()["detail"] == "Staging API is busy."
        release.set()
        await asyncio.gather(*app.jobs)
        assert (await dispatch(app, "/answer")).status_code == 202

    asyncio.run(run())


def test_api_body_limit_and_unknown_route_before_dispatch():
    async def run():
        async def unused(scope, receive, send):
            pytest.fail("Rejected request reached the application")

        app = Operations(unused)
        assert (await dispatch(app, "/answer", content=b"x" * (BODY_LIMIT + 1))).status_code == 413
        response = await dispatch(app, "/unexpected")
        assert response.status_code == 404
        assert response.headers["content-type"] == "application/json"
        assert len(response.headers["x-request-id"]) == 32

    asyncio.run(run())


def test_malformed_internal_response_fails_without_echoing_its_body():
    async def run():
        async def malformed(scope, receive, send):
            await PlainTextResponse("untrusted response body")(scope, receive, send)

        response = await dispatch(Operations(malformed), "/answer")
        assert response.status_code == 500
        assert response.json() == {"detail": "Staging API request failed."}

    asyncio.run(run())


def test_fixture_uses_first_admitted_id_and_no_provider_usage():
    generator = DeterministicGenerator()
    message = {"content": json.dumps({"evidence": [{"id": "S3"}, {"id": "S4"}]})}
    completion = generator.generate([message], None, None)
    assert generator.provider == "deterministic-staging"
    assert completion.usage is completion.model is None
    assert json.loads(completion.content)["citation_ids"] == ["S3"]
