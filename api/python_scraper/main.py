from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse
import logging
import os

# Get absolute path for templates
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

from .scraper import scrape_home, scrape_search, scrape_details, scrape_episodes, scrape_episode, scrape_stream, ACTIVE_PROVIDER_NAME
from .docsv2_html import DOCSV2_HTML

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

app = FastAPI(
    title="AnimeSalt API",
    description="An unofficial scraper API for animesalt.ac",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail},
    )

@app.exception_handler(Exception)
async def generic_exception_handler(request, exc):
    logging.error(f"Unhandled error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"},
    )

@app.get("/")
async def root():
    """Serve the Home page."""
    home_path = os.path.join(TEMPLATES_DIR, "home.html")
    if os.path.exists(home_path):
        return FileResponse(home_path)
    return {"message": "Welcome to the AnimeSalt API. Visit /docsv2 for documentation.", "provider": ACTIVE_PROVIDER_NAME}

@app.get("/docsv2", response_class=HTMLResponse)
async def get_docsv2():
    """Serve the Smart Docs V2 frontend."""
    return HTMLResponse(content=DOCSV2_HTML)

@app.get("/api/config")
async def get_config():
    return {"active_provider": ACTIVE_PROVIDER_NAME}

@app.get("/api/home")
async def get_home(response: Response):
    """Scrape latest anime, trending, and featured sections."""
    response.headers["Cache-Control"] = "public, s-maxage=3600, stale-while-revalidate=86400"
    data = await scrape_home()
    return {"success": True, "data": data}

@app.get("/api/search")
async def get_search(response: Response, q: str = Query(..., description="Search query")):
    """Scrape search results dynamically."""
    response.headers["Cache-Control"] = "public, s-maxage=3600, stale-while-revalidate=86400"
    data = await scrape_search(q)
    return {"success": True, "query": q, "results": data}

@app.get("/api/anime/{slug}")
async def get_anime_details(response: Response, slug: str):
    """Scrape Title, Description, Genres, Episodes list, Thumbnail."""
    response.headers["Cache-Control"] = "public, s-maxage=43200, stale-while-revalidate=86400"
    data = await scrape_details(slug)
    return {"success": True, "data": data}

@app.get("/api/episodes/{anime_id}")
async def get_episodes(response: Response, anime_id: str, page: int = Query(1, description="Page number")):
    """Fetch episodes for a specific anime ID/season."""
    response.headers["Cache-Control"] = "public, s-maxage=86400, stale-while-revalidate=86400"
    data = await scrape_episodes(anime_id, page)
    return {"success": True, "data": data}

@app.get("/api/episode/{episode_id}")
async def get_episode(response: Response, episode_id: str):
    """Extract video player or iframe. If m3u8 link exists, return it."""
    response.headers["Cache-Control"] = "public, s-maxage=86400, stale-while-revalidate=86400"
    data = await scrape_episode(episode_id)
    return {"success": True, "data": data}

@app.get("/api/stream/{episode_id}")
async def get_stream(response: Response, episode_id: str):
    """Extract stream servers and download links for an episode."""
    data = await scrape_stream(episode_id)
    return {"success": True, "data": data}
