import asyncio
import json
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
from fastapi import HTTPException
import logging
from .base import BaseProvider

class DesidubanimeProvider(BaseProvider):
    def __init__(self):
        self.base_url = "https://www.desidubanime.me"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.5 Safari/605.1.15",
            "Referer": self.base_url + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Connection": "keep-alive"
        }
        self.logger = logging.getLogger(__name__)

    async def fetch_page(self, url: str):
        try:
            async with AsyncSession(impersonate="safari15_5") as session:
                response = await session.get(url, headers=self.headers, timeout=20)
                if response.status_code == 404:
                    raise HTTPException(status_code=404, detail="Page not found")
                if response.status_code != 200:
                    raise HTTPException(status_code=response.status_code, detail=f"Failed to fetch page. Status: {response.status_code}, URL: {url}")
                return response.text
        except Exception as e:
            if isinstance(e, HTTPException):
                raise e
            self.logger.error(f"Error fetching {url}: {e}")
            raise HTTPException(status_code=500, detail=str(e))

    def _extract_image(self, img_tag):
        if not img_tag:
            return None
        src = img_tag.get('data-src') or img_tag.get('src')
        if src and src.startswith('//'):
            src = 'https:' + src
        return src

    async def scrape_home(self):
        html = await self.fetch_page(self.base_url)
        soup = BeautifulSoup(html, "lxml")
        result = {}
        
        def extract_anime_list(container, selector="a[href*='/anime/']"):
            animes = []
            links = container.select(selector)
            seen = set()
            for link in links:
                url = link.get("href")
                if not url or url in seen: continue
                seen.add(url)
                
                img = link.select_one("img")
                if not img and link.parent:
                    img = link.parent.select_one("img")
                if not img and link.parent and link.parent.parent:
                    img = link.parent.parent.select_one("img")
                
                title = ""
                if img and img.get("alt"):
                    title = img.get("alt").strip()
                
                if not title:
                    t_elem = link.parent.select_one("h3, .title, span")
                    if t_elem: title = t_elem.text.strip()
                    
                if title and "http" in url:
                    slug = url.strip("/").split("/")[-1]
                    if "/watch/" in url and "-episode-" in slug:
                        slug = slug.split("-episode-")[0]
                        url = f"{self.base_url}/anime/{slug}/"
                        
                    animes.append({
                        "title": title,
                        "url": url,
                        "slug": slug,
                        "image": self._extract_image(img)
                    })
            return animes

        # Spotlight
        spotlight_container = soup.select_one(".desidub-spotlight, .swiper-wrapper, #slider")
        if spotlight_container:
            result["spotlight"] = extract_anime_list(spotlight_container)
            
        # Top 10
        top10_container = soup.select_one(".top10, .ranking, .top-10")
        if top10_container:
            result["top_10"] = extract_anime_list(top10_container)
            
        # All other sections
        sections = soup.select("section, div.mb-6, div.mt-5")
        for s in sections:
            h = s.select_one("h1, h2, h3")
            if not h: continue
            heading = h.text.strip()
            if not heading or heading == "Watch Now" or len(heading) > 30: continue
            
            key = heading.lower().replace(" ", "_").replace("!", "")
            animes = extract_anime_list(s)
            if animes:
                result[key] = animes
                
        return result

    async def scrape_search(self, query: str):
        url = "https://www.desidubanime.me/wp-admin/admin-ajax.php"
        animes = []
        seen_slugs = set()

        # Step 1: Try AJAX Search (Best for specific titles and has images)
        try:
            async with AsyncSession(impersonate="safari15_5") as session:
                # We fetch up to 3 pages to get "all anime" as requested
                for page in range(1, 4):
                    params = {
                        "action": "advanced_search",
                        "s_keyword": query,
                        "orderby": "popular",
                        "order": "DESC",
                        "page": str(page)
                    }
                    try:
                        data = r.json()
                    except Exception:
                        break
                    if not isinstance(data, dict) or not data.get("success"):
                        break
                    
                    html_content = data.get("data", {}).get("html", "")
                    if not html_content.strip(): break
                    
                    soup = BeautifulSoup(html_content, "lxml")
                    cards = soup.select("article")
                    if not cards: break
                    
                    for card in cards:
                        # Extract title and link
                        link_tag = card.select_one("h3 a") or card.select_one("a")
                        if not link_tag: continue
                        
                        href = link_tag.get("href", "")
                        if not href: continue
                        
                        slug = href.strip("/").split("/")[-1]
                        if slug in seen_slugs: continue
                        seen_slugs.add(slug)
                        
                        # Clean title
                        title = link_tag.text.strip().replace("\n", " ").replace("\t", "")
                        
                        # Extract Image
                        img_tag = card.select_one("img")
                        image = self._extract_image(img_tag)
                        
                        animes.append({
                            "title": title,
                            "url": href,
                            "slug": slug,
                            "image": image
                        })
                    
                    # If less than 12 cards, it's probably the last page
                    if len(cards) < 12: break
        except Exception as e:
            self.logger.error(f"AJAX search failed: {e}")

        # Step 2: Merge with REST API (Catch anything AJAX missed)
        try:
            rest_url = f"{self.base_url}/wp-json/wp/v2/anime?search={query}&per_page=100&_embed"
            rest_text = await self.fetch_page(rest_url)
            rest_data = json.loads(rest_text)
            if isinstance(rest_data, list):
                for item in rest_data:
                    link = item.get('link', '')
                    slug = link.strip("/").split("/")[-1]
                    if slug not in seen_slugs:
                        seen_slugs.add(slug)
                        
                        # Extract title
                        title = item.get('title', {}).get('rendered', '')
                        
                        # Extract image from _embedded
                        image = None
                        try:
                            image = item.get("_embedded", {}).get("wp:featuredmedia", [{}])[0].get("source_url")
                        except: pass
                        
                        animes.append({
                            "title": title,
                            "url": link,
                            "slug": slug,
                            "image": image
                        })
        except Exception as e:
             self.logger.error(f"REST API search failed: {e}")

        return animes

    async def scrape_category(self, category: str, page: int = 1):
        # Handle genres and special categories
        if category == "movie":
            url = f"{self.base_url}/genre/animation/page/{page}/"
        elif category == "trending" or category == "popular":
            # Desidub doesn't have a specific trending page, use animation genre as fallback
            url = f"{self.base_url}/genre/animation/page/{page}/"
        else:
            url = f"{self.base_url}/genre/{category}/page/{page}/"
        
        try:
            html = await self.fetch_page(url)
            soup = BeautifulSoup(html, "lxml")
            container = soup.select_one(".post-items, .content, #archive-content")
            if not container: container = soup
            results = self._extract_anime_list(container)
            if results: return results
            # If no results in category page, try search
            return await self.scrape_search(category)
        except Exception:
            # Fallback to search if category fails
            return await self.scrape_search(category)

    async def scrape_genres(self):
        html = await self.fetch_page(self.base_url)
        soup = BeautifulSoup(html, "lxml")
        genres = []
        links = soup.select("a[href*='/genre/']")
        seen = set()
        for link in links:
            name = link.text.strip()
            url = link.get("href", "")
            slug = url.strip("/").split("/")[-1]
            if slug and slug not in seen and name:
                seen.add(slug)
                genres.append({"id": slug, "name": name})
        return genres

    async def scrape_details(self, slug: str):
        url = f"{self.base_url}/anime/{slug}/"
        try:
            html = await self.fetch_page(url)
        except HTTPException as e:
            if e.status_code == 404:
                # It might be an episode slug returned from search. Try watch endpoint.
                try:
                    watch_url = f"{self.base_url}/watch/{slug}/"
                    watch_html = await self.fetch_page(watch_url)
                    watch_soup = BeautifulSoup(watch_html, "lxml")
                    anime_link = watch_soup.select_one("a[href*='/anime/']")
                    if anime_link:
                        real_slug = anime_link.get("href").strip("/").split("/")[-1]
                        url = f"{self.base_url}/anime/{real_slug}/"
                        html = await self.fetch_page(url)
                    else:
                        raise e
                except Exception:
                    raise e
            else:
                raise e

        soup = BeautifulSoup(html, "lxml")
        
        title = soup.select_one("h1").text.strip() if soup.select_one("h1") else ""
        title = title.split("\n")[0]
        
        desc_elem = soup.select_one("section[aria-label='Anime Overview']")
        desc = "\n".join([p.text.strip() for p in desc_elem.select("p")]) if desc_elem else ""
        
        info_container = soup.select_one(".flex.gap-2.text-sm.text-text.mb-4")
        genres = [a.text.strip() for a in info_container.select("a[href*='/genre/']")] if info_container else []
        
        poster = soup.select_one("img.w-full.h-full.object-cover") or soup.select_one(".poster img")
        if not poster:
            for img in soup.select("img"):
                if "logo" not in img.get("src", "").lower() and "banner" not in img.get("src", "").lower():
                    poster = img
                    break
        thumbnail = self._extract_image(poster)
        
        # Extract Seasons
        seasons = []
        season_buttons = soup.select("#seasonButtonsContainer button[data-season], button[data-season]")
        seen_seasons = set()
        for btn in season_buttons:
            s_id = btn.get("data-season")
            s_name = btn.text.strip()
            if s_id and s_id not in seen_seasons and s_name:
                seen_seasons.add(s_id)
                seasons.append({
                    "id": s_id,
                    "name": s_name
                })
        
        # Extract Information Block
        information = {}
        for info_div in soup.select("dl div"):
            dt = info_div.select_one("dt")
            dd = info_div.select_one("dd")
            if dt and dd:
                key = dt.text.strip().lower().replace(" ", "_")
                val = dd.text.strip()
                information[key] = val
        
        # Merge episodes from all seasons into the details for frontend compatibility
        all_episodes = []
        if seasons:
            season_tasks = [self.scrape_episodes(s["id"]) for s in seasons]
            season_results = await asyncio.gather(*season_tasks, return_exceptions=True)
            for s, ep_data in zip(seasons, season_results):
                if isinstance(ep_data, dict) and ep_data.get("success"):
                    for ep in ep_data.get("episodes", []):
                        ep["season"] = s["name"]
                        all_episodes.append(ep)
        
        is_movie = len(all_episodes) <= 1 and any(x in title.lower() for x in ["movie", "film"])
        if is_movie and not all_episodes:
            all_episodes.append({
                "id": slug,
                "number": "1",
                "title": title,
                "url": url,
                "isFiller": False
            })
            
        return {
            "title": title,
            "description": desc,
            "genres": genres,
            "thumbnail": thumbnail,
            "seasons": seasons,
            "information": information,
            "episodes": all_episodes,
            "is_movie": is_movie
        }
        
    async def scrape_episodes(self, anime_id: str, page: int = 1):
        all_episodes = []
        try:
            async with AsyncSession(impersonate="safari15_5") as session:
                for current_page in range(1, 20): # Up to 20 pages
                    url = f"{self.base_url}/wp-admin/admin-ajax.php?action=get_episodes&anime_id={anime_id}&page={current_page}"
                    response = await session.get(url, headers=self.headers, timeout=15)
                    data = response.json()
                    
                    if not data.get("success"): break
                    episodes_data = data.get("data", {}).get("episodes", [])
                    if not episodes_data: break
                    
                    for ep in episodes_data:
                        if isinstance(ep, dict):
                            ep_num_str = ep.get("number", f"Episode {len(all_episodes)+1}")
                            ep_url = ep.get("url", "")
                            if not ep_url and ep.get("parent_slug"):
                                ep_num = ep_num_str.split(" ")[-1] if " " in ep_num_str else ep_num_str
                                ep_url = f"{self.base_url}/watch/{ep.get('parent_slug')}-episode-{ep_num}/"
                                
                            actual_title = ep.get("title", "")
                            full_title = f"{ep_num_str}: {actual_title}" if actual_title else ep_num_str

                            all_episodes.append({
                                "number": ep_num_str,
                                "title": full_title,
                                "thumbnail": ep.get("thumbnail"),
                                "url": ep_url,
                                "id": ep_url.strip("/").split("/")[-1] if ep_url else ""
                            })
                        elif isinstance(ep, str):
                            ep_soup = BeautifulSoup(ep, "lxml")
                            a_tag = ep_soup.select_one("a")
                            if a_tag:
                                ep_url = a_tag.get("href", "")
                                title_tag = ep_soup.select_one(".title, .num-epi")
                                ep_num_str = title_tag.text.strip() if title_tag else f"Episode {len(all_episodes)+1}"
                                all_episodes.append({
                                    "number": ep_num_str,
                                    "title": ep_num_str,
                                    "url": ep_url,
                                    "id": ep_url.strip("/").split("/")[-1] if ep_url else ""
                                })
            
            import re
            def get_ep_num(item):
                nums = re.findall(r'\d+', item.get('number', '0'))
                return int(nums[-1]) if nums else 0
            
            all_episodes.sort(key=get_ep_num)
            
            return {
                "success": True,
                "anime_id": anime_id,
                "episodes": all_episodes
            }
        except Exception as e:
            self.logger.error(f"Error scraping episodes: {e}")
            return {"success": False, "message": "Failed to get episodes from API"}

    async def scrape_episode(self, episode_id: str):
        url = f"{self.base_url}/watch/{episode_id}/"
        html = await self.fetch_page(url)
        soup = BeautifulSoup(html, "lxml")
        
        iframe = soup.select_one("iframe")
        video_url = iframe.get("src") if iframe else None
        
        import base64
        servers = []
        for item in soup.select("span[data-embed-id], div[data-embed-id]"):
            embed_id = item.get("data-embed-id", "")
            parts = embed_id.split(":")
            
            decoded_url = ""
            if len(parts) > 1:
                try:
                    # Pad base64 if needed
                    b64_str = parts[1]
                    b64_str += "=" * ((4 - len(b64_str) % 4) % 4)
                    decoded_url = base64.b64decode(b64_str).decode('utf-8')
                    # if it's an iframe, try to extract src
                    if "<iframe" in decoded_url.lower():
                        iframe_soup = BeautifulSoup(decoded_url, "lxml")
                        iframe_tag = iframe_soup.select_one("iframe")
                        if iframe_tag and iframe_tag.get("src"):
                            decoded_url = iframe_tag.get("src")
                except Exception as e:
                    self.logger.error(f"Base64 decode failed for {parts[1]}: {e}")
                    
            name = item.text.strip()
            if not name and len(parts) > 0:
                try:
                    b64_name = parts[0]
                    b64_name += "=" * ((4 - len(b64_name) % 4) % 4)
                    name = base64.b64decode(b64_name).decode('utf-8')
                except:
                    pass
                    
            servers.append({
                "name": name,
                "url": decoded_url,
                "data_embed": embed_id
            })

        # Sort servers so VMoly is always first if available
        servers.sort(key=lambda x: 0 if "vmoly" in x.get("name", "").lower() else 1)

        downloads = []
        start_idx = html.find("<!-- start download -->")
        end_idx = html.find("<!-- end download -->")
        
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            dl_html = html[start_idx:end_idx]
            dl_soup = BeautifulSoup(dl_html, "lxml")
            for a in dl_soup.select("a"):
                href = a.get("href")
                if href:
                    downloads.append({
                        "name": a.text.strip() or "Download",
                        "url": href
                    })
                    
        # Fallback: look for download buttons/links anywhere else on the page
        if not downloads:
            for a in soup.select("a.download, a[href*='drive'], a[href*='mega'], a[download]"):
                href = a.get("href")
                if href and "http" in href:
                    # avoid adding duplicates
                    if not any(d["url"] == href for d in downloads):
                        downloads.append({
                            "name": a.text.strip() or "Download Link",
                            "url": href
                        })

        # Extract estimated next episode time
        next_episode_time = None
        countdown_span = soup.select_one("span[data-countdown]")
        if countdown_span:
            next_episode_time = countdown_span.get("data-countdown")

        # Extract prev/next episode IDs
        prev_episode_id = None
        next_episode_id = None
        
        # Look for buttons/links with previous/next
        for a in soup.select("a[href*='/watch/']"):
            text = a.text.lower()
            if "prev" in text:
                prev_episode_id = a.get("href").strip("/").split("/")[-1]
            elif "next" in text:
                next_episode_id = a.get("href").strip("/").split("/")[-1]

        return {
            "video_player": video_url,
            "source": url,
            "servers": servers,
            "downloads": downloads,
            "next_episode_time": next_episode_time,
            "prev_episode_id": prev_episode_id,
            "next_episode_id": next_episode_id
        }
