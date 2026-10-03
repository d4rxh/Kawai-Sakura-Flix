import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
from curl_cffi.requests import AsyncSession
from .base import BaseProvider

logger = logging.getLogger(__name__)

class MegaplayProvider(BaseProvider):
    def __init__(self):
        self.base_url = "https://megaplay.buzz"
        self.anikoto_url = "https://anikotoapi.site"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://megaplay.buzz/",
            "Accept": "application/json, text/plain, */*",
        }

    def _map_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        series_id = item.get("id") or item.get("s_id") or ""
        title = item.get("title") or item.get("titles") or "Untitled"
        poster = item.get("poster") or item.get("background_image") or ""
        banner = item.get("background_image") or poster
        ani_id = item.get("ani_id")
        mal_id = item.get("mal_id")
        total_eps = int(item.get("episodes", 0)) if str(item.get("episodes", "0")).isdigit() else 0

        sub = item.get("is_sub", 0)
        dub = item.get("is_dub", 0)

        slug = item.get("slug") or f"series-{series_id}"

        return {
            "id": f"megaplay|{series_id}",
            "slug": slug,
            "series_id": series_id,
            "title": title,
            "name": title,
            "poster": poster,
            "image": poster,
            "banner": banner,
            "description": item.get("description", ""),
            "type": "TV",
            "format": "TV",
            "status": item.get("status", "Releasing"),
            "year": item.get("year", ""),
            "episodes": {
                "sub": sub if isinstance(sub, int) else 0,
                "dub": dub if isinstance(dub, int) else 0,
                "eps": total_eps
            },
            "anilist_id": ani_id,
            "mal_id": mal_id,
            "rating": item.get("rating", ""),
            "can_watch": True
        }

    async def scrape_home(self) -> Dict[str, Any]:
        url = f"{self.anikoto_url}/recent-anime?page=1&per_page=24"
        async with AsyncSession(impersonate="chrome120") as session:
            try:
                resp = await session.get(url, headers=self.headers, timeout=10)
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    mapped = [self._map_item(item) for item in data if isinstance(item, dict)]
                    spotlight = mapped[:6]
                    trending = mapped
                    latest = mapped
                    return {
                        "spotlight": spotlight,
                        "trending": trending,
                        "latestEpisode": latest,
                        "top10": {"week": trending[:10]},
                        "topAiring": trending[:10],
                        "topUpcoming": []
                    }
            except Exception as e:
                logger.error(f"Error fetching MegaPlay/Anikoto home: {e}")

        return {"spotlight": [], "trending": [], "latestEpisode": [], "top10": {"week": []}, "topAiring": []}

    async def scrape_search(self, query: str) -> List[Dict[str, Any]]:
        # Fetch recent and filter in-memory as Anikoto search endpoint is not public
        url = f"{self.anikoto_url}/recent-anime?page=1&per_page=50"
        async with AsyncSession(impersonate="chrome120") as session:
            try:
                resp = await session.get(url, headers=self.headers, timeout=10)
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    q_lower = query.lower()
                    filtered = [
                        self._map_item(item) for item in data
                        if isinstance(item, dict) and (
                            q_lower in item.get("title", "").lower() or
                            q_lower in item.get("slug", "").lower() or
                            q_lower in item.get("titles", "").lower()
                        )
                    ]
                    return filtered
            except Exception as e:
                logger.error(f"Error searching MegaPlay/Anikoto: {e}")
        return []

    async def scrape_details(self, slug: str) -> Dict[str, Any]:
        clean_id = slug.replace("megaplay|", "").strip()
        series_id = clean_id
        if not clean_id.isdigit():
            # Try to extract numbers from slug
            m = re.findall(r"\d+", clean_id)
            if m:
                series_id = m[-1]

        url = f"{self.anikoto_url}/series/{series_id}"
        async with AsyncSession(impersonate="chrome120") as session:
            try:
                resp = await session.get(url, headers=self.headers, timeout=10)
                if resp.status_code == 200:
                    raw = resp.json()
                    data = raw.get("data", {})
                    anime_info = data.get("anime", {})
                    raw_episodes = data.get("episodes", [])

                    mapped_episodes = []
                    for ep in raw_episodes:
                        ep_num = ep.get("number") or 1
                        embed_id = ep.get("episode_embed_id") or ""
                        ani_id = anime_info.get("ani_id") or ""
                        mal_id = anime_info.get("mal_id") or ""
                        composite_id = f"megaplay|{series_id}?ep={ep_num}&embed={embed_id}&ani={ani_id}&mal={mal_id}"
                        mapped_episodes.append({
                            "id": composite_id,
                            "episodeId": composite_id,
                            "title": ep.get("title") or f"Episode {ep_num}",
                            "name": ep.get("title") or f"Episode {ep_num}",
                            "number": float(ep_num),
                            "episodeNo": float(ep_num),
                            "season": "Season 1",
                            "isFiller": False,
                            "playable": True
                        })

                    title = anime_info.get("title") or "Untitled"
                    poster = anime_info.get("poster") or ""

                    return {
                        "id": f"megaplay|{series_id}",
                        "slug": anime_info.get("slug") or series_id,
                        "title": title,
                        "name": title,
                        "description": anime_info.get("description", ""),
                        "thumbnail": poster,
                        "image": poster,
                        "poster": poster,
                        "banner": anime_info.get("background_image") or poster,
                        "genres": anime_info.get("terms_by_type", {}).get("genre", []),
                        "status": anime_info.get("status", "Finished"),
                        "type": "TV",
                        "anilist_id": anime_info.get("ani_id"),
                        "mal_id": anime_info.get("mal_id"),
                        "episodes": mapped_episodes,
                        "totalEpisodes": len(mapped_episodes),
                        "hasSub": True,
                        "hasDub": bool(anime_info.get("is_dub", 0) > 0),
                        "information": {
                            "status": anime_info.get("status", "Finished"),
                            "type": "TV"
                        }
                    }
            except Exception as e:
                logger.error(f"Error fetching MegaPlay series {series_id}: {e}")

        return {
            "id": f"megaplay|{slug}",
            "title": slug,
            "episodes": [],
            "totalEpisodes": 0
        }

    async def scrape_episodes(self, anime_id: str, page: int = 1) -> List[Dict[str, Any]]:
        details = await self.scrape_details(anime_id)
        return details.get("episodes", [])

    async def scrape_episode(self, episode_id: str) -> Dict[str, Any]:
        # Parse params
        raw = episode_id.replace("megaplay|", "")
        ep_num = 1
        embed_id = ""
        anilist_id = ""
        mal_id = ""

        if "?" in raw:
            params = raw.split("?", 1)[1]
            for p in params.split("&"):
                if "=" in p:
                    k, v = p.split("=", 1)
                    if k in ("ep", "episode"):
                        try: ep_num = int(float(v))
                        except Exception: pass
                    elif k in ("embed", "episode_embed_id"):
                        embed_id = v
                    elif k in ("ani", "anilist_id"):
                        anilist_id = v
                    elif k in ("mal", "mal_id"):
                        mal_id = v

        sources = []
        import urllib.parse

        # 1. Direct embed ID if available
        if embed_id:
            s2_sub = f"https://megaplay.buzz/stream/s-2/{embed_id}/sub?autoplay=1"
            s2_dub = f"https://megaplay.buzz/stream/s-2/{embed_id}/dub?autoplay=1"
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(s2_sub)}",
                "isM3U8": False,
                "quality": "MegaPlay (SUB)",
                "name": "MegaPlay (SUB)",
                "server": "MegaPlay-Embed-SUB"
            })
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(s2_dub)}",
                "isM3U8": False,
                "quality": "MegaPlay (DUB)",
                "name": "MegaPlay (DUB)",
                "server": "MegaPlay-Embed-DUB"
            })

        # 2. AniList ID endpoint
        if anilist_id:
            ani_sub = f"https://megaplay.buzz/stream/ani/{anilist_id}/{ep_num}/sub?autoplay=1"
            ani_dub = f"https://megaplay.buzz/stream/ani/{anilist_id}/{ep_num}/dub?autoplay=1"
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(ani_sub)}",
                "isM3U8": False,
                "quality": "MegaPlay AniList (SUB)",
                "name": "MegaPlay AniList (SUB)",
                "server": "MegaPlay-Ani-SUB"
            })
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(ani_dub)}",
                "isM3U8": False,
                "quality": "MegaPlay AniList (DUB)",
                "name": "MegaPlay AniList (DUB)",
                "server": "MegaPlay-Ani-DUB"
            })

        # 3. MAL ID endpoint
        if mal_id:
            mal_sub = f"https://megaplay.buzz/stream/mal/{mal_id}/{ep_num}/sub?autoplay=1"
            mal_dub = f"https://megaplay.buzz/stream/mal/{mal_id}/{ep_num}/dub?autoplay=1"
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(mal_sub)}",
                "isM3U8": False,
                "quality": "MegaPlay MAL (SUB)",
                "name": "MegaPlay MAL (SUB)",
                "server": "MegaPlay-MAL-SUB"
            })
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(mal_dub)}",
                "isM3U8": False,
                "quality": "MegaPlay MAL (DUB)",
                "name": "MegaPlay MAL (DUB)",
                "server": "MegaPlay-MAL-DUB"
            })

        fallback_id = embed_id or "1"
        fallback_target = f"https://megaplay.buzz/stream/s-2/{fallback_id}/sub?autoplay=1"
        main_url = sources[0]["url"] if sources else f"/api/python/embed?url={urllib.parse.quote(fallback_target)}"

        return {
            "video_player": main_url,
            "m3u8_link": None,
            "servers": sources,
            "sources": sources,
            "headers": {
                "Referer": "https://megaplay.buzz/"
            }
        }
