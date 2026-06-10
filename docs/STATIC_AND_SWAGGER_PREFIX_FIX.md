# Static + Swagger behind /crm_call

FastAPI is not initialized with `root_path`, because that can break static route matching in this deployment.

Instead:
- `RootPathPrefixMiddleware` strips `/crm_call` before routing.
- `/crm_call/static/...` becomes `/static/...`.
- Custom `/docs` returns Swagger UI with `openapi_url=/crm_call/openapi.json`.

Checks:
```bash
curl -I http://127.0.0.1:8750/static/css/app.css
curl -I http://127.0.0.1:8750/crm_call/static/css/app.css
curl -I http://127.0.0.1:8750/crm_call/openapi.json
```
