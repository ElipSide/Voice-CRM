# Swagger/OpenAPI behind /crm_call

FastAPI is initialized with:

```python
app = FastAPI(..., root_path=settings.APP_ROOT_PATH)
```

This makes Swagger UI request:

```text
/crm_call/openapi.json
```

instead of:

```text
/openapi.json
```

when CRM is opened behind nginx at `/crm_call`.
