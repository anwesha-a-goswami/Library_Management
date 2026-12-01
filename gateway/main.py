import json
from html import escape
from typing import Iterable

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response

from microservices.common import settings

app = FastAPI(
    title="Library Management API Gateway",
    description="Single entry point for the five library microservices.",
    version="1.0.0",
    docs_url=None,
)
origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

services = {
    "auth": settings.auth_service_url,
    "books": settings.catalogue_service_url,
    "members": settings.auth_service_url,
    "loans": settings.circulation_service_url,
    "fines": settings.fine_service_url,
    "reports": settings.reporting_service_url,
}

documentation_services = {
    "auth_membership": ("Auth & Membership", settings.auth_service_url),
    "catalogue": ("Catalogue", settings.catalogue_service_url),
    "circulation": ("Circulation", settings.circulation_service_url),
    "fine_management": ("Fine Management", settings.fine_service_url),
    "reporting": ("Reporting", settings.reporting_service_url),
    "gateway_health": ("Gateway Health", None),
}

health_services = {
    "auth_membership": settings.auth_service_url,
    "catalogue": settings.catalogue_service_url,
    "circulation": settings.circulation_service_url,
    "fine_management": settings.fine_service_url,
    "reporting": settings.reporting_service_url,
}


@app.get("/docs", include_in_schema=False)
async def gateway_docs() -> HTMLResponse:
    return await render_gateway_docs("gateway_health")


@app.get("/docs/{service_name}", include_in_schema=False)
async def gateway_service_docs(service_name: str) -> HTMLResponse:
    if service_name not in documentation_services:
        raise HTTPException(status_code=404, detail="Service documentation not found")
    return await render_gateway_docs(service_name)


async def render_gateway_docs(selected_service: str) -> HTMLResponse:
    options = "\n".join(
        f'<option value="{service_name}"'
        f'{" selected" if service_name == selected_service else ""}>'
        f"{escape(display_name)}</option>"
        for service_name, (display_name, _) in documentation_services.items()
    )
    return HTMLResponse(f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Library Management API Gateway - Swagger UI</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  <style>
    .service-selector {{ padding: 1rem 2rem; background: #1b1b1b; color: white; }}
    .service-selector label {{ margin-right: 0.75rem; font-weight: 600; }}
    .service-selector select {{ min-width: 220px; padding: 0.45rem; }}
  </style>
</head>
<body>
  <div class="service-selector">
    <label for="service-select">Library service</label>
    <select id="service-select">{options}</select>
  </div>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    const serviceSelect = document.getElementById("service-select");
    function showServiceDocs(serviceName) {{
      document.getElementById("swagger-ui").replaceChildren();
      SwaggerUIBundle({{
        url: "/service-openapi/" + encodeURIComponent(serviceName) + ".json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        persistAuthorization: true,
        presets: [
          SwaggerUIBundle.presets.apis,
          SwaggerUIBundle.SwaggerUIStandalonePreset
        ],
        layout: "BaseLayout"
      }});
    }}
    serviceSelect.addEventListener("change", function () {{
      window.history.pushState(
        {{}},
        "",
        "/docs/" + encodeURIComponent(serviceSelect.value)
      );
      showServiceDocs(serviceSelect.value);
    }});
    window.addEventListener("popstate", function () {{
      const serviceName = window.location.pathname.split("/").pop();
      if (Object.prototype.hasOwnProperty.call(
          {json.dumps(list(documentation_services.keys()))}, serviceName
      )) {{
        serviceSelect.value = serviceName;
        showServiceDocs(serviceName);
      }}
    }});
    showServiceDocs(serviceSelect.value);
  </script>
</body>
</html>""")


@app.get("/service-openapi/{service_name}.json", include_in_schema=False)
async def service_openapi(service_name: str) -> Response:
    service = documentation_services.get(service_name)
    if not service:
        raise HTTPException(status_code=404, detail="Service documentation not found")

    _, base_url = service
    if service_name == "gateway_health":
        return JSONResponse(content={
            "openapi": "3.1.0",
            "info": {"title": "Library System Health", "version": "1.0.0"},
            "paths": {
                "/health": {
                    "get": {
                        "summary": "Check the health of the API Gateway and all microservices",
                        "operationId": "gateway_health_check",
                        "responses": {
                            "200": {
                                "description": "Health status for all five microservices",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "service": {"type": "string"},
                                                "status": {
                                                    "type": "string",
                                                    "enum": ["ok", "degraded"],
                                                },
                                                "services": {
                                                    "type": "object",
                                                    "additionalProperties": {
                                                        "type": "string",
                                                        "enum": ["ok", "unavailable"],
                                                    },
                                                },
                                            },
                                            "required": ["service", "status", "services"],
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        })

    if not base_url:
        raise HTTPException(status_code=404, detail="Service documentation not found")
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(f"{base_url.rstrip('/')}/openapi.json")
            response.raise_for_status()
    except httpx.HTTPError:
        return JSONResponse(
            status_code=503,
            content={"detail": {
                "code": "service_unavailable",
                "message": "The selected service documentation is unavailable",
            }},
        )

    specification = response.json()
    specification["paths"] = {
        path: operations for path, operations in specification.get("paths", {}).items()
        if not path.startswith("/internal/")
    }
    return JSONResponse(content=specification)


async def forward(request: Request, service_name: str, path: str = "") -> Response:
    if path.startswith("internal/"):
        return Response(status_code=404, content='{"detail":"Not found"}',
                        media_type="application/json")
    base_url = services[service_name].rstrip("/")
    suffix = f"/{path}" if path else ""
    url = f"{base_url}/{service_name}{suffix}"
    headers = {
        key: value for key, value in request.headers.items()
        if key.lower() not in {"host", "content-length", "connection"}
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            upstream = await client.request(
                request.method, url, params=request.url.query,
                content=await request.body(), headers=headers,
            )
    except httpx.HTTPError:
        return Response(
            content='{"detail":{"code":"service_unavailable","message":"The requested service is unavailable"}}',
            status_code=503, media_type="application/json",
        )
    excluded = {"content-encoding", "transfer-encoding", "connection", "content-length"}
    response_headers = {key: value for key, value in upstream.headers.items()
                        if key.lower() not in excluded}
    return Response(content=upstream.content, status_code=upstream.status_code,
                    headers=response_headers)


def add_proxy_routes(prefix: str, methods: Iterable[str]) -> None:
    async def proxy_root(request: Request) -> Response:
        return await forward(request, prefix)

    async def proxy_path(request: Request, path: str) -> Response:
        return await forward(request, prefix, path)

    app.add_api_route(f"/{prefix}", proxy_root, methods=list(methods), include_in_schema=False)
    app.add_api_route(f"/{prefix}/{{path:path}}", proxy_path,
                      methods=list(methods), include_in_schema=False)


for prefix in services:
    add_proxy_routes(prefix, ("GET", "POST", "PUT", "PATCH", "DELETE"))


@app.get("/health")
async def health() -> dict:
    results = {}
    async with httpx.AsyncClient(timeout=4) as client:
        for name, base_url in health_services.items():
            try:
                response = await client.get(f"{base_url}/health")
                results[name] = "ok" if response.is_success else "unavailable"
            except httpx.HTTPError:
                results[name] = "unavailable"
    return {"service": "api-gateway", "services": results,
            "status": "ok" if all(value == "ok" for value in results.values()) else "degraded"}
