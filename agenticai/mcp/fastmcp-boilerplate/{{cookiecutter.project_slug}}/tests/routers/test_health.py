import pytest
from httpx2 import Response
from starlette import status
from starlette.testclient import TestClient

from app.routers.k8s_health import mcp


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path,status_code,response_text",
    [
        ("/healthz", status.HTTP_200_OK, '{"status":"OK"}'),
        ("/readyz", status.HTTP_200_OK, '{"status":"OK"}'),
        ("/foo", status.HTTP_404_NOT_FOUND, "Not Found"),
    ],
)
async def test_readiness_check_endpoint(
    path: str,
    status_code: int,
    response_text: str,
):
    # GIVEN
    app = mcp.http_app()
    api_client = TestClient(app=app)

    # WHEN
    data = api_client.get(path)

    # THEN
    assert data.status_code == status_code
    assert isinstance(data, Response)
    assert data.text == response_text
