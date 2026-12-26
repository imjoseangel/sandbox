import json

from starlette.testclient import TestClient

from app.main import create_app


def test_merged_mcps_json_crud_and_health(tmp_path):
    cfg_file = tmp_path / "mcp_servers.json"
    cfg_file.write_text(json.dumps({"mcpServers": {}}))

    test_app = create_app(config_path=str(cfg_file))
    client = TestClient(test_app)

    assert client.get("/healthz").json() == {"status": "OK"}
    assert client.get("/mcps").json() == {"mcpServers": {}}

    # Register HTTP server using standard serverUrl + headers + disabled=True
    r = client.post(
        "/mcps/github",
        json={
            "serverUrl": "https://api.githubcopilot.com/mcp/",
            "headers": {"Authorization": "Bearer test_token"},
            "disabled": True,
            "cache_ttl_seconds": 30,
        },
    )
    assert r.status_code == 201
    assert r.json()["name"] == "github"
    assert r.json()["reload"]["status"] == "reloaded"

    # Register stdio server using command + args
    r = client.post(
        "/mcps/playwright",
        json={
            "command": "npx",
            "args": ["@playwright/mcp@latest"],
            "disabled": True,
        },
    )
    assert r.status_code == 201
    assert "playwright" in client.get("/mcps").json()["mcpServers"]

    # Update & Delete
    r = client.put("/mcps/github", json={"max_concurrency": 4})
    assert r.status_code == 200
    assert r.json()["server"]["max_concurrency"] == 4

    r = client.delete("/mcps/github")
    assert r.status_code == 200
    assert r.json()["deleted"] == "github"
    assert "github" not in client.get("/mcps").json()["mcpServers"]
