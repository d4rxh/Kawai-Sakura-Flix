from fastapi import FastAPI, HTTPException, Query, Response, Request
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import os
import sys
import traceback
import urllib.parse
import re

# Add the directory containing python_scraper to sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

try:
    from python_scraper.providers.desidubanime import DesidubanimeProvider
    from python_scraper.providers.animesalt import AnimesaltProvider
    from python_scraper.redis_cache import cache
    IMPORT_SUCCESS = True
    IMPORT_ERROR = None
except Exception as e:
    IMPORT_SUCCESS = False
    IMPORT_ERROR = str(e)
    traceback.print_exc()

app = FastAPI(title="SakuraFlix Anime API", version="2.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

desidubanime = DesidubanimeProvider() if IMPORT_SUCCESS else None
animesalt = AnimesaltProvider() if IMPORT_SUCCESS else None

def map_anime(item, provider_name="desidubanime"):
    slug = item.get("slug") or item.get("id") or ""
    # strip legacy reanime| or megaplay| if any
    if str(slug).startswith("reanime|") or str(slug).startswith("megaplay|"):
        slug = str(slug).split("|", 1)[1]

    title = item.get("title") or item.get("name") or "Untitled"
    img = item.get("image") or item.get("poster") or item.get("thumbnail") or ""
    return {
        "id": f"{provider_name}|{slug}" if not str(slug).startswith(f"{provider_name}|") else slug,
        "title": title,
        "name": title,
        "poster": img,
        "image": img,
        "banner": item.get("banner") or img,
        "description": item.get("description", ""),
        "type": item.get("type", "TV"),
        "format": item.get("format", "TV"),
        "status": item.get("status", "Finished"),
        "rating": item.get("rating", ""),
        "year": item.get("year", ""),
        "episodes": item.get("episodes", {"sub": 0, "dub": 0, "eps": 0})
    }

# ==================== Health & Status ====================
@app.get("/health")
@app.get("/api/python/health")
@app.get("/api/python/test")
async def health():
    redis_alive = False
    if IMPORT_SUCCESS and cache:
        try:
            redis_alive = bool(cache.enabled and cache.client and cache.client.ping())
        except Exception:
            redis_alive = False

    return {
        "status": "online",
        "import_success": IMPORT_SUCCESS,
        "import_error": IMPORT_ERROR,
        "redis_connected": redis_alive,
        "active_providers": ["desidubanime.me", "animesalt.cx"],
        "python_version": sys.version
    }

# ==================== Proxy ====================
@app.get("/proxy")
@app.get("/api/proxy")
async def proxy_url(url: str = Query(...)):
    from curl_cffi.requests import AsyncSession
    async with AsyncSession(impersonate="chrome120") as s:
        try:
            r = await s.get(url, timeout=15)
            content_type = r.headers.get("content-type", "application/json")
            return Response(content=r.content, media_type=content_type)
        except Exception as e:
            return {"success": False, "error": str(e)}

# Legacy no-op stubs
@app.get("/api/megaplay-sources")
@app.get("/api/python/megaplay-sources")
async def megaplay_sources_stub():
    return {"sources": []}

@app.post("/stream/trustWatch")
@app.post("/api/python/stream/trustWatch")
async def trust_watch_stub():
    return {"status": 200, "success": True}

# ==================== Home Page ====================
@app.get("/home")
@app.get("/api/python/home")
async def get_home():
    if not IMPORT_SUCCESS:
        return {"success": False, "error": f"Import failed: {IMPORT_ERROR}"}

    cache_key = "home_data_desi_salt"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    desi_task = desidubanime.scrape_home() if desidubanime else asyncio.sleep(0, result={})
    salt_task = animesalt.scrape_home() if animesalt else asyncio.sleep(0, result={})

    results = await asyncio.gather(desi_task, salt_task, return_exceptions=True)
    desi_home = results[0] if isinstance(results[0], dict) else {}
    salt_home = results[1] if isinstance(results[1], dict) else {}

    # DesiDub sections
    d_spotlight = desi_home.get("spotlight") or []
    d_top_airing = desi_home.get("top_airing") or []
    d_most_popular = desi_home.get("most_popular") or []
    d_completed = desi_home.get("completed_series") or []
    d_latest = desi_home.get("latest_episode") or []
    d_upcoming = desi_home.get("upcoming") or []

    # AnimeSalt sections
    s_fresh = salt_home.get("fresh_drops") or []
    s_onair = salt_home.get("on-air_series_view_more") or []
    s_new = salt_home.get("new_anime_arrivals_view_more") or []
    s_movies = salt_home.get("latest_anime_movies_view_more") or []

    # Spotlight: DesiDub spotlight + AnimeSalt fresh drops
    spotlight_items = [map_anime(a, "desidubanime") for a in d_spotlight[:6]]
    if len(spotlight_items) < 6:
        spotlight_items.extend([map_anime(a, "animesalt") for a in s_fresh[:6 - len(spotlight_items)]])

    # Trending: DesiDub most popular + AnimeSalt on-air
    trending_items = [map_anime(a, "desidubanime") for a in d_most_popular]
    trending_items.extend([map_anime(a, "animesalt") for a in s_onair])

    # Latest Episodes: DesiDub latest + AnimeSalt new arrivals
    latest_items = [map_anime(a, "desidubanime") for a in d_latest]
    latest_items.extend([map_anime(a, "animesalt") for a in s_new])

    # Top 10 (week)
    top10_items = [map_anime(a, "desidubanime") for a in d_top_airing]
    if len(top10_items) < 10:
        top10_items.extend([map_anime(a, "animesalt") for a in s_movies[:10 - len(top10_items)]])

    # Top Airing
    top_airing_items = [map_anime(a, "desidubanime") for a in d_top_airing]
    top_airing_items.extend([map_anime(a, "animesalt") for a in s_onair[:6]])

    result_data = {
        "spotlight": spotlight_items,
        "trending": trending_items,
        "latestEpisode": latest_items,
        "top10": {"week": top10_items},
        "topAiring": top_airing_items,
        "topUpcoming": [map_anime(a, "desidubanime") for a in d_upcoming]
    }

    if spotlight_items or trending_items:
        cache.set(cache_key, result_data, ttl=1800)  # 30 mins

    return {"success": True, "data": result_data, "cached": False}

# ==================== Search ====================
@app.get("/search")
@app.get("/api/python/search")
async def search(q: str = Query(...)):
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    cache_key = f"search_desi_salt:{q.strip().lower()}"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    desi_task = desidubanime.scrape_search(q) if desidubanime else asyncio.sleep(0, result=[])
    salt_task = animesalt.scrape_search(q) if animesalt else asyncio.sleep(0, result=[])

    search_res = await asyncio.gather(desi_task, salt_task, return_exceptions=True)
    desi_results = search_res[0] if isinstance(search_res[0], list) else []
    salt_results = search_res[1] if isinstance(search_res[1], list) else []

    results = []
    for a in desi_results:
        results.append(map_anime(a, "desidubanime"))
    for a in salt_results:
        results.append(map_anime(a, "animesalt"))

    # Deduplicate by normalized title
    seen = set()
    deduped = []
    for r in results:
        key = re.sub(r'[^a-z0-9]', '', r.get("title", "").lower())
        if key and key not in seen:
            seen.add(key)
            deduped.append(r)

    if deduped:
        cache.set(cache_key, deduped, ttl=3600)  # 1 hour

    return {"success": True, "data": deduped, "cached": False}

# ==================== Genres ====================
@app.get("/genres")
@app.get("/api/python/genres")
async def get_genres():
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    cache_key = "genres_list"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": {"genres": cached}}

    genres = []
    if desidubanime:
        try:
            genres = await desidubanime.scrape_genres()
        except Exception:
            pass
    if not genres and animesalt:
        try:
            genres = await animesalt.scrape_genres()
        except Exception:
            pass

    if not genres:
        genres = [
            {"id": "action", "name": "Action"},
            {"id": "adventure", "name": "Adventure"},
            {"id": "comedy", "name": "Comedy"},
            {"id": "drama", "name": "Drama"},
            {"id": "fantasy", "name": "Fantasy"},
            {"id": "horror", "name": "Horror"},
            {"id": "mystery", "name": "Mystery"},
            {"id": "romance", "name": "Romance"},
            {"id": "sci-fi", "name": "Sci-Fi"},
            {"id": "shounen", "name": "Shounen"},
            {"id": "supernatural", "name": "Supernatural"},
            {"id": "thriller", "name": "Thriller"}
        ]

    cache.set(cache_key, genres, ttl=86400)
    return {"success": True, "data": {"genres": genres}}

@app.get("/genre/{id:path}")
@app.get("/api/python/genre/{id:path}")
async def get_genre(id: str, page: int = 1):
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    cache_key = f"genre:{id}:{page}"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    mapped = []
    if desidubanime:
        try:
            d_res = await desidubanime.scrape_category(id, page=page)
            if d_res:
                mapped.extend([map_anime(a, "desidubanime") for a in d_res])
        except Exception:
            pass

    if not mapped and animesalt:
        try:
            s_res = await animesalt.scrape_category(id, page=page)
            if s_res:
                mapped.extend([map_anime(a, "animesalt") for a in s_res])
        except Exception:
            pass

    result_data = {
        "results": mapped,
        "hasNextPage": len(mapped) >= 10
    }

    if mapped:
        cache.set(cache_key, result_data, ttl=3600)

    return {"success": True, "data": result_data, "cached": False}

@app.get("/schedule")
@app.get("/api/python/schedule")
async def get_schedule():
    return {"success": True, "data": {"results": []}}

# ==================== Anime Details ====================
@app.get("/anime/{id:path}")
@app.get("/api/python/anime/{id:path}")
async def get_details(id: str):
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    decoded_id = urllib.parse.unquote(id)
    cache_key = f"anime_details:{decoded_id}"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    if "|" in decoded_id:
        p_name, slug = decoded_id.split("|", 1)
        if p_name in ("reanime", "megaplay"):
            provider_name = None
        else:
            provider_name = p_name
    else:
        provider_name = None
        slug = decoded_id

    data = None
    actual_provider = provider_name

    if provider_name == "animesalt" and animesalt:
        try:
            data = await animesalt.scrape_details(slug)
            actual_provider = "animesalt"
        except Exception as e:
            print(f"Animesalt details error for {slug}: {e}")

    if not data and (provider_name == "desidubanime" or not provider_name) and desidubanime:
        try:
            data = await desidubanime.scrape_details(slug)
            actual_provider = "desidubanime"
        except Exception as e:
            print(f"DesiDub details error for {slug}: {e}")

    if not data and animesalt:
        try:
            data = await animesalt.scrape_details(slug)
            actual_provider = "animesalt"
        except Exception as e:
            print(f"Fallback Animesalt details error for {slug}: {e}")

    if not data:
        return {"success": False, "error": f"Anime not found: {slug}"}

    raw_episodes = data.get("episodes", [])
    title = data.get("title") or slug.replace("-", " ").title()
    poster = data.get("thumbnail") or data.get("image") or data.get("poster") or ""
    banner = data.get("banner") or poster

    mapped_episodes = []
    for idx, ep in enumerate(raw_episodes):
        ep_id = ep.get("id") or ep.get("number")
        if ep_id:
            full_ep_id = f"{actual_provider}|{ep_id}" if not str(ep_id).startswith(f"{actual_provider}|") else str(ep_id)
        else:
            full_ep_id = f"{actual_provider}|{slug}-episode-{idx + 1}"

        ep_num = ep.get("number", idx + 1)
        try:
            if isinstance(ep_num, str):
                m = re.search(r'(\d+)$', ep_num)
                if m:
                    ep_num = int(m.group(1))
        except Exception:
            pass

        mapped_episodes.append({
            "id": full_ep_id,
            "number": ep_num,
            "title": ep.get("title") or f"Episode {ep_num}",
            "thumbnail": ep.get("thumbnail") or poster,
            "season": ep.get("season", "Season 1")
        })

    details_res = {
        "id": f"{actual_provider}|{slug}",
        "slug": slug,
        "title": title,
        "name": title,
        "japaneseTitle": data.get("japaneseTitle", title),
        "description": data.get("description", ""),
        "image": poster,
        "poster": poster,
        "banner": banner,
        "episodes": mapped_episodes,
        "genres": data.get("genres", []),
        "status": data.get("status", "Finished"),
        "type": data.get("type", "Movie" if data.get("is_movie") else "TV"),
        "format": data.get("type", "Movie" if data.get("is_movie") else "TV"),
        "hasSub": True,
        "hasDub": True,
        "totalEpisodes": len(mapped_episodes)
    }

    if mapped_episodes:
        cache.set(cache_key, details_res, ttl=86400)

    return {"success": True, "data": details_res, "cached": False}

# ==================== Stream Endpoint ====================
@app.get("/stream/{id:path}")
@app.get("/api/python/stream/{id:path}")
async def get_stream(id: str, ep: int = None, request: Request = None):
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    decoded_id = urllib.parse.unquote(id)
    query_params = dict(request.query_params) if request else {}
    for k, v in query_params.items():
        if f"{k}=" not in decoded_id:
            sep = "&" if "?" in decoded_id else "?"
            decoded_id = f"{decoded_id}{sep}{k}={v}"

    if ep is not None and "?ep=" not in decoded_id and "&ep=" not in decoded_id:
        sep = "&" if "?" in decoded_id else "?"
        decoded_id = f"{decoded_id}{sep}ep={ep}"

    cache_key = f"stream:{decoded_id}"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    if "|" in decoded_id:
        p_name, ep_id = decoded_id.split("|", 1)
        if p_name in ("reanime", "megaplay"):
            provider_name = None
        else:
            provider_name = p_name
    else:
        provider_name = None
        ep_id = decoded_id

    # Extract episode number
    ep_num = ep
    if ep_num is None:
        m = re.search(r'[?&]ep=(\d+)', decoded_id)
        if m:
            try: ep_num = int(m.group(1))
            except Exception: pass
    if ep_num is None:
        m = re.search(r'[-x](\d+)$', ep_id.split("?")[0])
        if m:
            try: ep_num = int(m.group(1))
            except Exception: pass
    if ep_num is None:
        m = re.search(r'-episode-(\d+)', ep_id)
        if m:
            try: ep_num = int(m.group(1))
            except Exception: pass
    if ep_num is None:
        ep_num = 1

    clean_ep_id = ep_id.split("?")[0].strip("/")
    sources = []

    # 1. Primary: DesiDub direct scrape if specified or attempted
    if (provider_name == "desidubanime" or not provider_name) and desidubanime:
        try:
            d_data = await desidubanime.scrape_episode(clean_ep_id)
            for s in d_data.get("servers", []):
                s_name = s.get("name") or "Server"
                s_url = s.get("url") or ""
                if s_url and not any(x["url"] == s_url for x in sources):
                    sources.append({
                        "name": s_name,
                        "quality": s_name,
                        "server": s_name,
                        "url": s_url,
                        "isM3U8": "m3u8" in s_url.lower()
                    })
        except Exception as e:
            print(f"DesiDub direct stream error: {e}")

    # 2. Primary: AnimeSalt direct scrape if specified or attempted
    if (provider_name == "animesalt" or not provider_name or not sources) and animesalt:
        try:
            s_data = await animesalt.scrape_episode(clean_ep_id)
            v_url = s_data.get("video_player")
            if v_url and not any(x["url"] == v_url for x in sources):
                sources.append({
                    "name": "AnimeSalt",
                    "quality": "AnimeSalt",
                    "server": "AnimeSalt",
                    "url": v_url,
                    "isM3U8": "m3u8" in v_url.lower()
                })
        except Exception as e:
            print(f"AnimeSalt direct stream error: {e}")

    # 3. Cross-provider fallback to maximize working servers
    base_slug = re.sub(r'-(?:episode-\d+|\d+x\d+|\d+)$', '', clean_ep_id).strip("-")

    # If DesiDub has no direct embed servers, search DesiDub with title
    has_desi_embeds = any(s.get("server") in ("VMoly", "Mirror", "Streamp2p", "Abyss") for s in sources)
    if not has_desi_embeds and desidubanime:
        try:
            q_clean = base_slug.replace("-", " ")
            search_items = await desidubanime.scrape_search(q_clean)
            for item in (search_items or [])[:2]:
                dt = await desidubanime.scrape_details(item.get("slug"))
                for ep_item in dt.get("episodes", []):
                    ep_no = str(ep_item.get("number", "")).lower().replace("episode", "").strip()
                    if ep_no == str(ep_num) or (ep_num == 1 and len(dt.get("episodes", [])) == 1):
                        r = await desidubanime.scrape_episode(ep_item.get("id"))
                        for s in r.get("servers", []):
                            s_url = s.get("url") or ""
                            if s_url and not any(x["url"] == s_url for x in sources):
                                sources.append({
                                    "name": s.get("name") or "Server",
                                    "quality": s.get("name") or "Server",
                                    "server": s.get("name") or "Server",
                                    "url": s_url,
                                    "isM3U8": "m3u8" in s_url.lower()
                                })
                        break
                if any(s.get("server") in ("VMoly", "Mirror", "Streamp2p", "Abyss") for s in sources):
                    break
        except Exception as e:
            print(f"DesiDub cross-search error: {e}")

    # If AnimeSalt has no server, try searching AnimeSalt with title
    has_salt_embed = any(s.get("server") == "AnimeSalt" for s in sources)
    if not has_salt_embed and animesalt:
        try:
            salt_cand = f"{base_slug}-1x{ep_num}"
            sr = await animesalt.scrape_episode(salt_cand)
            if sr.get("video_player"):
                sources.append({
                    "name": "AnimeSalt",
                    "quality": "AnimeSalt",
                    "server": "AnimeSalt",
                    "url": sr["video_player"],
                    "isM3U8": "m3u8" in sr["video_player"].lower()
                })
            else:
                salt_search = await animesalt.scrape_search(base_slug.replace("-", " "))
                if salt_search:
                    first_salt = salt_search[0].get("slug")
                    sr2 = await animesalt.scrape_episode(f"{first_salt}-1x{ep_num}")
                    if sr2.get("video_player"):
                        sources.append({
                            "name": "AnimeSalt",
                            "quality": "AnimeSalt",
                            "server": "AnimeSalt",
                            "url": sr2["video_player"],
                            "isM3U8": "m3u8" in sr2["video_player"].lower()
                        })
        except Exception as e:
            print(f"AnimeSalt cross-search error: {e}")

    stream_res = {
        "headers": {"Referer": "https://www.desidubanime.me/"},
        "sources": sources,
        "servers": sources
    }

    if stream_res["sources"]:
        cache.set(cache_key, stream_res, ttl=1800)  # 30 mins

    return {"success": True, "data": stream_res, "cached": False}

# ==================== Category Fallback ====================
@app.get("/{category:path}")
@app.get("/api/python/{category:path}")
async def get_category(category: str, page: int = 1):
    if not IMPORT_SUCCESS:
        return {"success": False, "error": "Import failed"}

    cache_key = f"category:{category}:{page}"
    cached = cache.get(cache_key)
    if cached:
        return {"success": True, "data": cached, "cached": True}

    results = []
    if desidubanime:
        try:
            d_res = await desidubanime.scrape_category(category, page=page)
            if d_res:
                results.extend([map_anime(a, "desidubanime") for a in d_res])
        except Exception:
            pass

    if not results and animesalt:
        try:
            s_res = await animesalt.scrape_category(category, page=page)
            if s_res:
                results.extend([map_anime(a, "animesalt") for a in s_res])
        except Exception:
            pass

    res = {
        "results": results,
        "hasNextPage": len(results) >= 10
    }
    if results:
        cache.set(cache_key, res, ttl=3600)
    return {"success": True, "data": res, "cached": False}
