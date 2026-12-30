from pathlib import Path


def test_root_serves_studio_and_reader_html(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "WritingRoom" in resp.text
    assert "/static/app.js" in resp.text
    assert "/static/styles.css" in resp.text


def test_static_assets_include_anti_print_and_watermark_styles(client):
    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200
    assert "@media print" in css_resp.text
    assert ".watermark-overlay" in css_resp.text

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200


def test_cors_preflight_allows_configured_origin(client):
    resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert "access-control-allow-origin" in resp.headers


def test_dockerfile_exists_for_cloudflare_container():
    dockerfile = Path("Dockerfile")
    assert dockerfile.exists()
    content = dockerfile.read_text(encoding="utf-8")
    assert "uvicorn" in content
    assert "8080" in content
