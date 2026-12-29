from fastapi import FastAPI

app = FastAPI(
    title="CourtLab API",
    description="REST API for CourtLab, a computer vision-based tennis forehand analysis platform.",
    version="0.1.0",
)


@app.get("/", summary="Get API information")
def root():
    """Return a welcome message, the API version and the Swagger documentation path."""
    return {
        "message": f"Welcome to {app.title}",
        "version": app.version,
        "docs": app.docs_url,
    }


@app.get("/health", summary="Check API availability")
def health():
    """Confirm that the API can respond to requests without checking external services."""
    return {"status": "healthy", "service": app.title, "version": app.version}
