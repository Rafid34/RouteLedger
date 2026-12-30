from pathlib import Path
from xml.etree import ElementTree

from fastapi.testclient import TestClient

from app.main import create_app


def test_api_references_share_theme():
    with TestClient(create_app(), root_path="/lab") as client:
        for path, marker in [("/docs", "SwaggerUIBundle("), ("/redoc", "Redoc.init(")]:
            response = client.get(path)
            assert response.status_code == 200
            assert marker in response.text
            assert "/lab/openapi.json" in response.text
            assert "color-scheme: dark" in response.text
            assert 'font-family: "Times New Roman"' in response.text
            assert "fonts.googleapis.com" not in response.text
        assert client.get("/docs/oauth2-redirect").status_code == 200
        paths = client.get("/openapi.json").json()["paths"]
        assert "/docs" not in paths and "/redoc" not in paths


def test_diagram_theme():
    docs = Path(__file__).resolve().parents[1] / "docs"
    for name in ("architecture.svg", "request-flow.svg"):
        svg = ElementTree.parse(docs / name).getroot()
        assert svg.get("font-family").startswith("Times New Roman")
        assert svg.find("{*}rect").get("fill") == "#101827"
    model = (docs / "data-model.md").read_text(encoding="utf-8")
    assert "theme: dark" in model and "Times New Roman" in model
