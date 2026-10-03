import asyncio
import json
import logging
import re
import urllib.parse
from typing import Any, Dict, List, Optional
from curl_cffi.requests import AsyncSession
from fastapi import HTTPException
from .base import BaseProvider

logger = logging.getLogger(__name__)

def unflatten_sveltekit(node_data: Any) -> Any:
    if not isinstance(node_data, list) or not node_data:
        return node_data
    lookup = node_data

    def resolve(idx: Any, depth: int = 0) -> Any:
        if depth > 40:
            return None
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(lookup):
            return idx
        val = lookup[idx]
        if isinstance(val, dict):
            return {k: resolve(v, depth + 1) for k, v in val.items()}
        elif isinstance(val, list):
            return [resolve(x, depth + 1) for x in val]
        return val

    return resolve(0)

class ReanimeProvider(BaseProvider):
    def __init__(self):
        self.base_url = "https://reanime.to"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://reanime.to/",
            "Accept": "application/json, text/plain, */*",
        }

    def _extract_title(self, title_obj: Any) -> str:
        if isinstance(title_obj, str):
            return title_obj
        if isinstance(title_obj, dict):
            return (
                title_obj.get("english")
                or title_obj.get("user_preferred")
                or title_obj.get("romaji")
                or title_obj.get("native")
                or "Untitled"
            )
        return "Untitled"

    def _extract_image(self, img_obj: Any) -> str:
        if isinstance(img_obj, str):
            return img_obj
        if isinstance(img_obj, dict):
            return (
                img_obj.get("extra_large")
                or img_obj.get("large")
                or img_obj.get("medium")
                or img_obj.get("small")
                or ""
            )
        return ""

    def _map_anime_item(self, item: Dict[str, Any]) -> Dict[str, Any]:
        anime_id = item.get("anime_id") or item.get("id") or ""
        title_str = self._extract_title(item.get("title"))
        poster_str = self._extract_image(item.get("cover_image")) or item.get("banner_image") or ""
        banner_str = item.get("banner_image") or poster_str

        subbed = item.get("subbed") or 0
        dubbed = item.get("dubbed") or 0
        total_eps = item.get("episodes") or item.get("episodes_total") or max(subbed, dubbed)

        return {
            "id": f"reanime|{anime_id}",
            "slug": anime_id,
            "title": title_str,
            "name": title_str,
            "poster": poster_str,
            "image": poster_str,
            "banner": banner_str,
            "description": item.get("description", ""),
            "type": item.get("format", "TV"),
            "format": item.get("format", "TV"),
            "status": item.get("status", "Releasing"),
            "rating": item.get("rating", ""),
            "year": item.get("season_year", ""),
            "episodes": {
                "sub": subbed,
                "dub": dubbed,
                "eps": total_eps
            },
            "anilist_id": item.get("anilist_id"),
            "mal_id": item.get("mal_id"),
            "can_watch": item.get("can_watch", True)
        }

    async def scrape_home(self) -> Dict[str, Any]:
        url = f"{self.base_url}/__data.json"
        async with AsyncSession(impersonate="chrome120") as session:
            try:
                resp = await session.get(url, headers=self.headers, timeout=12)
                if resp.status_code != 200:
                    raise Exception(f"HTTP {resp.status_code}")
                data = resp.json()
            except Exception as e:
                logger.error(f"Error fetching reanime home: {e}")
                return {"spotlight": [], "trending": [], "latestEpisode": [], "top10": {"week": []}, "topAiring": []}

        trending_raw = []
        latest_raw = []

        for node in data.get("nodes", []):
            if node and node.get("type") == "data" and "data" in node:
                res = unflatten_sveltekit(node["data"])
                if isinstance(res, dict):
                    if "trending" in res and isinstance(res["trending"], list):
                        trending_raw = res["trending"]
                    if "latestAired" in res and isinstance(res["latestAired"], list):
                        latest_raw = res["latestAired"]

        trending = [self._map_anime_item(a) for a in trending_raw if isinstance(a, dict)]
        latest = [self._map_anime_item(a) for a in latest_raw if isinstance(a, dict)]

        # Spotlight takes the first 6 trending items
        spotlight = trending[:6] if trending else latest[:6]
        top10 = trending[:10]
        topAiring = trending[:12]

        return {
            "spotlight": spotlight,
            "trending": trending,
            "latestEpisode": latest,
            "top10": {"week": top10},
            "topAiring": topAiring,
            "topUpcoming": []
        }

    async def scrape_search(self, query: str, page: int = 1, limit: int = 24) -> List[Dict[str, Any]]:
        offset = (page - 1) * limit
        url = f"{self.base_url}/api/v1/search?limit={limit}&offset={offset}&q={query}"
        async with AsyncSession(impersonate="chrome120") as session:
            try:
                resp = await session.get(url, headers=self.headers, timeout=10)
                if resp.status_code != 200:
                    return []
                data = resp.json()
                results = data.get("results") or data.get("hits") or []
                return [self._map_anime_item(a) for a in results if isinstance(a, dict)]
            except Exception as e:
                logger.error(f"Error searching reanime: {e}")
                return []

    async def scrape_details(self, slug: str) -> Dict[str, Any]:
        # Clean slug if prefixed
        clean_slug = slug.replace("reanime|", "").split("?")[0].strip()
        details_url = f"{self.base_url}/api/v1/anime/{clean_slug}"
        watch_url = f"{self.base_url}/watch/{clean_slug}/__data.json"

        async with AsyncSession(impersonate="chrome120") as session:
            # 1. Fetch info
            details_resp = None
            try:
                details_resp = await session.get(details_url, headers=self.headers, timeout=12)
            except Exception as e:
                logger.error(f"Details request failed for {clean_slug}: {e}")

            data = {}
            if details_resp and details_resp.status_code == 200:
                try:
                    data = details_resp.json()
                except Exception:
                    data = {}

        if not data:
            # Fallback: search for clean_slug if direct lookup failed
            search_query = clean_slug.replace("-", " ").strip()
            if search_query:
                search_results = await self.scrape_search(search_query, limit=5)
                if search_results:
                    matched_slug = search_results[0].get("slug")
                    if matched_slug and matched_slug != clean_slug:
                        logger.info(f"Fallback matched slug '{clean_slug}' -> '{matched_slug}'")
                        return await self.scrape_details(matched_slug)

        async with AsyncSession(impersonate="chrome120") as session:
            # 2. Fetch episodes list from watch page
            episodes = []
            try:
                watch_resp = await session.get(watch_url, headers=self.headers, timeout=12)
                if watch_resp.status_code == 200:
                    watch_data = watch_resp.json()
                    for node in watch_data.get("nodes", []):
                        if node and node.get("type") == "data" and "data" in node:
                            res = unflatten_sveltekit(node["data"])
                            if isinstance(res, dict) and "episodes" in res and isinstance(res["episodes"], list):
                                for ep in res["episodes"]:
                                    if not isinstance(ep, dict):
                                        continue
                                    ep_num = ep.get("episode_number") or ep.get("number") or 1
                                    ep_title = ep.get("title") or f"Episode {ep_num}"
                                    anilist_id = data.get("anilist_id") or ""
                                    mal_id = data.get("mal_id") or ""
                                    composite_id = f"reanime|{clean_slug}?ep={ep_num}&ani={anilist_id}&mal={mal_id}"
                                    episodes.append({
                                        "id": composite_id,
                                        "episodeId": composite_id,
                                        "title": ep_title,
                                        "name": ep_title,
                                        "number": float(ep_num),
                                        "episodeNo": float(ep_num),
                                        "season": "Season 1",
                                        "isFiller": bool(ep.get("is_filler", False)),
                                        "playable": bool(ep.get("playable", True))
                                    })
                                break
            except Exception as e:
                logger.warn(f"Failed to fetch episodes from watch page for {clean_slug}: {e}")

            # Fallback episodes if watch page had none
            if not episodes:
                total = data.get("episodes_total") or data.get("episodes") or data.get("subbed") or 1
                anilist_id = data.get("anilist_id") or ""
                mal_id = data.get("mal_id") or ""
                for i in range(1, int(total) + 1):
                    composite_id = f"reanime|{clean_slug}?ep={i}&ani={anilist_id}&mal={mal_id}"
                    episodes.append({
                        "id": composite_id,
                        "episodeId": composite_id,
                        "title": f"Episode {i}",
                        "name": f"Episode {i}",
                        "number": float(i),
                        "episodeNo": float(i),
                        "season": "Season 1",
                        "isFiller": False,
                        "playable": True
                    })

            title_str = self._extract_title(data.get("title"))
            poster_str = self._extract_image(data.get("cover_image")) or data.get("banner_image") or ""
            banner_str = data.get("banner_image") or poster_str

            # Determine season label for current anime
            curr_season_label = "Season 1"
            s_match = re.search(r'\b(?:Season|Part|Cour)\s*(\d+)\b', title_str, re.I)
            if s_match:
                curr_season_label = f"Season {s_match.group(1)}"
            elif "2nd" in title_str.lower():
                curr_season_label = "Season 2"
            elif "3rd" in title_str.lower():
                curr_season_label = "Season 3"
            elif "4th" in title_str.lower():
                curr_season_label = "Season 4"

            for ep in episodes:
                ep["season"] = curr_season_label

            related_animes = []
            try:
                franchise_name = re.sub(r':.*$', '', title_str)
                franchise_name = re.sub(r' -.*$', '', franchise_name)
                franchise_name = re.sub(r'\b(Season|Part|Cour|2nd|3rd|4th|5th)\b.*$', '', franchise_name, flags=re.I).strip()
                if franchise_name and len(franchise_name) > 3:
                    f_results = await self.scrape_search(franchise_name, limit=6)
                    for item in f_results:
                        f_slug = item.get("slug")
                        if not f_slug or f_slug == clean_slug:
                            continue
                        f_mapped = {
                            "id": f"reanime|{f_slug}",
                            "title": item.get("title", ""),
                            "name": item.get("title", ""),
                            "image": item.get("poster") or item.get("image") or "",
                            "poster": item.get("poster") or item.get("image") or "",
                            "type": item.get("type", "TV"),
                            "episodes": item.get("episodes", {"sub": 0, "dub": 0, "eps": 0})
                        }
                        related_animes.append(f_mapped)

                    # If current season has only 1 or 2 episodes and franchise has other seasons,
                    # merge episodes from previous/other seasons
                    if len(episodes) <= 2 and related_animes:
                        merged_episodes = list(episodes)
                        for rel in related_animes[:3]:
                            rel_slug = rel["id"].replace("reanime|", "")
                            try:
                                rel_watch_url = f"{self.base_url}/watch/{rel_slug}/__data.json"
                                async with AsyncSession(impersonate="chrome120") as s_sess:
                                    w_resp = await s_sess.get(rel_watch_url, headers=self.headers, timeout=6)
                                    if w_resp.status_code == 200:
                                        for node in w_resp.json().get("nodes", []):
                                            if node and node.get("type") == "data" and "data" in node:
                                                res_data = unflatten_sveltekit(node["data"])
                                                if isinstance(res_data, dict) and "episodes" in res_data:
                                                    r_title = rel.get("title", "")
                                                    r_season = "Season 1"
                                                    r_match = re.search(r'\b(?:Season|Part|Cour)\s*(\d+)\b', r_title, re.I)
                                                    if r_match:
                                                        r_season = f"Season {r_match.group(1)}"
                                                    elif "2nd" in r_title.lower():
                                                        r_season = "Season 2"
                                                    elif "3rd" in r_title.lower():
                                                        r_season = "Season 3"
                                                    elif "4th" in r_title.lower():
                                                        r_season = "Season 4"

                                                    for ep in res_data["episodes"]:
                                                        if isinstance(ep, dict):
                                                            ep_num = ep.get("episode_number") or ep.get("number") or 1
                                                            ep_title = ep.get("title") or f"Episode {ep_num}"
                                                            comp_id = f"reanime|{rel_slug}?ep={ep_num}"
                                                            merged_episodes.append({
                                                                "id": comp_id,
                                                                "episodeId": comp_id,
                                                                "title": ep_title,
                                                                "name": ep_title,
                                                                "number": float(ep_num),
                                                                "episodeNo": float(ep_num),
                                                                "season": r_season,
                                                                "isFiller": bool(ep.get("is_filler", False)),
                                                                "playable": True
                                                            })
                                                    break
                            except Exception:
                                pass

                        if len(merged_episodes) > len(episodes):
                            episodes = sorted(merged_episodes, key=lambda x: (x.get("season", "Season 1"), x.get("number", 0)))
            except Exception as e:
                logger.warn(f"Franchise merge error: {e}")

            return {
                "id": f"reanime|{clean_slug}",
                "slug": clean_slug,
                "title": title_str,
                "name": title_str,
                "japaneseTitle": data.get("title", {}).get("native", title_str) if isinstance(data.get("title"), dict) else title_str,
                "description": data.get("description", ""),
                "thumbnail": poster_str,
                "image": poster_str,
                "poster": poster_str,
                "banner": banner_str,
                "genres": data.get("genres", []),
                "status": data.get("status", "Finished"),
                "type": data.get("format", "TV"),
                "anilist_id": data.get("anilist_id"),
                "mal_id": data.get("mal_id"),
                "episodes": episodes,
                "totalEpisodes": len(episodes),
                "relatedAnime": related_animes,
                "relatedAnimes": related_animes,
                "recommendations": related_animes,
                "hasSub": True,
                "hasDub": bool(data.get("dubbed", 0) > 0),
                "information": {
                    "status": data.get("status", "Finished"),
                    "type": data.get("format", "TV"),
                    "score": data.get("average_score"),
                    "rating": data.get("rating", "")
                }
            }

    async def scrape_episodes(self, anime_id: str, page: int = 1) -> List[Dict[str, Any]]:
        details = await self.scrape_details(anime_id)
        return details.get("episodes", [])

    async def scrape_episode(self, episode_id: str) -> Dict[str, Any]:
        """
        Extract stream servers: FlixCloud HD-1/HD-2 + MegaPlay AniList/MAL sub/dub
        """
        # Parse episode_id
        # e.g.: "reanime|bleach-p76y5k?ep=1&ani=269&mal=269"
        raw = episode_id.replace("reanime|", "")
        slug = raw.split("?")[0]
        
        ep_num = 1
        anilist_id = None
        mal_id = None

        if "?" in raw:
            params_part = raw.split("?", 1)[1]
            for param in params_part.split("&"):
                if "=" in param:
                    k, v = param.split("=", 1)
                    if k in ("ep", "episode"):
                        try: ep_num = int(float(v))
                        except Exception: pass
                    elif k in ("ani", "anilist", "anilist_id"):
                        try: anilist_id = int(v)
                        except Exception: pass
                    elif k in ("mal", "mal_id"):
                        try: mal_id = int(v)
                        except Exception: pass

        # If anilist_id is missing, look it up from anime details
        if not anilist_id:
            try:
                details = await self.scrape_details(slug)
                anilist_id = details.get("anilist_id")
                mal_id = details.get("mal_id")
            except Exception as e:
                logger.warn(f"Failed to lookup anilist ID for {slug}: {e}")

        sources = []
        import urllib.parse

        # 1. Add MegaPlay servers first (proxied through /embed with polyfill to ensure flawless playback)
        if anilist_id:
            ani_sub = f"https://megaplay.buzz/stream/ani/{anilist_id}/{ep_num}/sub?autoplay=1"
            ani_dub = f"https://megaplay.buzz/stream/ani/{anilist_id}/{ep_num}/dub?autoplay=1"
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(ani_sub)}",
                "isM3U8": False,
                "quality": "MegaPlay (SUB)",
                "name": "MegaPlay (SUB)",
                "server": "MegaPlay-SUB"
            })
            sources.append({
                "url": f"/api/python/embed?url={urllib.parse.quote(ani_dub)}",
                "isM3U8": False,
                "quality": "MegaPlay (DUB)",
                "name": "MegaPlay (DUB)",
                "server": "MegaPlay-DUB"
            })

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

        # 2. Add FlixCloud servers (HD servers from reanime)
        if anilist_id:
            flix_url = f"{self.base_url}/api/flix/{anilist_id}/{ep_num}"
            async with AsyncSession(impersonate="chrome120") as session:
                try:
                    resp = await session.get(flix_url, headers=self.headers, timeout=8)
                    if resp.status_code == 200:
                        flix_data = resp.json()
                        for srv in flix_data.get("servers", []):
                            data_link = srv.get("dataLink")
                            if data_link:
                                srv_name = srv.get("serverName", "HD")
                                data_type = srv.get("dataType", "sub").upper()
                                sources.append({
                                    "url": f"/api/python/embed?url={urllib.parse.quote(data_link)}",
                                    "isM3U8": False,
                                    "quality": f"FlixCloud {srv_name} ({data_type})",
                                    "name": f"FlixCloud {srv_name} ({data_type})",
                                    "server": f"FlixCloud-{srv_name}-{data_type}"
                                })
                except Exception as e:
                    logger.warn(f"FlixCloud fetch failed for {anilist_id}/{ep_num}: {e}")

        main_url = sources[0]["url"] if sources else ""

        return {
            "video_player": main_url,
            "m3u8_link": main_url if "m3u8" in main_url.lower() else None,
            "servers": sources,
            "sources": sources,
            "headers": {
                "Referer": "https://megaplay.buzz/"
            }
        }

    async def scrape_genres(self) -> List[Dict[str, str]]:
        genres = [
            "Action", "Adventure", "Comedy", "Drama", "Fantasy",
            "Horror", "Mystery", "Romance", "Sci-Fi", "Slice of Life",
            "Sports", "Supernatural", "Suspense", "Thriller"
        ]
        return [{"id": g.lower().replace(" ", "-"), "name": g} for g in genres]

    async def scrape_category(self, category: str, page: int = 1) -> List[Dict[str, Any]]:
        # Map common categories to search keywords
        cat_map = {
            "top-airing": "action",
            "most-popular": "shounen",
            "movie": "movie",
            "trending": "adventure"
        }
        query = cat_map.get(category.lower(), category)
        return await self.scrape_search(query, page=page, limit=20)
