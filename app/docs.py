"""Shared presentation for the two built-in API references."""

from fastapi import FastAPI, Request
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import HTMLResponse

STYLE = """
<style>
html { color-scheme: dark; background: #101827; }
body { margin: 0; color: #edf2fa; background: #101827; }
body, body * { font-family: "Times New Roman", Times, serif !important; }

.swagger-ui :is(.info .title, .info p, .opblock-tag, .opblock-summary-path,
    .opblock-summary-description, .opblock-description-wrapper p, .opblock-title_normal,
    .opblock-section-header h4, .opblock-section-header label, .responses-inner h4,
    .responses-inner h5, .response-col_status, .response-col_links, .response-col_description,
    .parameter__name, .parameter__type, .parameter__in, .parameter__deprecated,
    .model, .model-title, .model-title__text, .prop-name, .prop-format, .tab li,
    .btn, label, table thead tr th, table thead tr td, section.models h4, .renderedMarkdown p) {
    color: #edf2fa;
}
.swagger-ui :is(.opblock .opblock-section-header, .model-box, .dialog-ux .modal-ux,
    select, input[type], textarea, .body-param__text, .btn) {
    background-color: #1c2b40;
    color: #edf2fa;
    border-color: #647d99;
}
.swagger-ui :is(section.models, .opblock-tag, table thead tr th, table thead tr td) {
    border-color: #425979;
}
.swagger-ui :is(.info a, a.link, .prop-type, .parameter__extension, .parameter__default) {
    color: #8fcaff;
}
.swagger-ui :is(.model-toggle, select, .expand-operation, .opblock-control-arrow,
    .models-control, .model-box-control) svg { fill: #edf2fa; }
.swagger-ui .model-toggle::after { filter: invert(1); }
.swagger-ui select { background-image: none; appearance: auto; }
.swagger-ui .opblock .opblock-summary-method { color: #101827; text-shadow: none; }
.swagger-ui .btn.execute { background: #285da0; }
.swagger-ui .highlight-code pre, .swagger-ui .microlight { background: #0a1120 !important; }
</style>
"""

REDOC_INIT = """
<script>
Redoc.init(document.getElementById('reference').dataset.url, {
  theme: {
    colors: {
      primary: { main: '#8fcaff' },
      text: { primary: '#edf2fa', secondary: '#c1d0e4' },
      border: { dark: '#647d99', light: '#425979' },
      http: { get: '#247356', post: '#285da0' }
    },
    sidebar: { backgroundColor: '#1c2b40', textColor: '#edf2fa', activeTextColor: '#8fcaff' },
    rightPanel: { backgroundColor: '#0a1120', textColor: '#edf2fa' },
    codeBlock: { backgroundColor: '#101827' },
    typography: { code: { color: '#87e5cf', backgroundColor: '#1c2b40' } }
  }
}, document.getElementById('reference'));
</script>
"""


def install_docs(app: FastAPI) -> None:
    @app.get("/docs", include_in_schema=False)
    async def swagger(request: Request):
        root = request.scope.get("root_path", "").rstrip("/")
        page = get_swagger_ui_html(
            openapi_url=root + app.openapi_url,
            title=f"{app.title} - Swagger UI",
            oauth2_redirect_url=root + app.swagger_ui_oauth2_redirect_url,
        )
        return HTMLResponse(page.body.decode().replace("</head>", STYLE + "</head>"))

    @app.get(app.swagger_ui_oauth2_redirect_url, include_in_schema=False)
    async def oauth_redirect():
        return get_swagger_ui_oauth2_redirect_html()

    @app.get("/redoc", include_in_schema=False)
    async def redoc(request: Request):
        root = request.scope.get("root_path", "").rstrip("/")
        page = get_redoc_html(
            openapi_url=root + app.openapi_url,
            title=f"{app.title} - ReDoc",
            with_google_fonts=False,
        )
        # Initialize manually so ReDoc receives its palette before rendering.
        html = page.body.decode().replace("</head>", STYLE + "</head>")
        html = html.replace("<redoc spec-url=", '<div id="reference" data-url=')
        html = html.replace("</redoc>", "</div>").replace("</body>", REDOC_INIT + "</body>")
        return HTMLResponse(html)
