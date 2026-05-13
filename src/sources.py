"""URL corpus for the FastAPI Docs Copilot.

Eight representative pages from the official FastAPI documentation. The
ingestion pipeline reads `DEFAULT_URLS` when no explicit URL list is passed
to `run_ingest`.
"""

DEFAULT_URLS: list[str] = [
    "https://fastapi.tiangolo.com/tutorial/first-steps/",
    "https://fastapi.tiangolo.com/tutorial/path-params/",
    "https://fastapi.tiangolo.com/tutorial/query-params/",
    "https://fastapi.tiangolo.com/tutorial/body/",
    "https://fastapi.tiangolo.com/tutorial/response-model/",
    "https://fastapi.tiangolo.com/tutorial/dependencies/",
    "https://fastapi.tiangolo.com/tutorial/security/",
    "https://fastapi.tiangolo.com/deployment/",
]
