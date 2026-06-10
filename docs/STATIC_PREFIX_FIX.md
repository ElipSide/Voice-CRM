# Static files behind /crm_call

The prefix middleware now strips `/crm_call` for every request, including static assets:

```text
/crm_call/static/css/app.css -> /static/css/app.css
/crm_call/static/js/app.js  -> /static/js/app.js
```

This prevents 404 errors when nginx forwards the prefix to uvicorn.
