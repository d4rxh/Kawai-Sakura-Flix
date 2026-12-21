import asyncio
from bs4 import BeautifulSoup
from curl_cffi.requests import AsyncSession
from fastapi import HTTPException
import logging
from .base import BaseProvider

class AnimesaltProvider(BaseProvider):
    def __init__(self):
        self.base_url = "https://animesalt.cx"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.base_url + "/"
        }
        self.logger = logging.getLogger(__name__)

    async def fetch_page(self, url: str):
        try:
            async with AsyncSession(impersonate="chrome120") as session:
                response = await session.get(url, headers=self.headers, timeout=15)
                if response.status_code == 404:
                    raise HTTPException(status_code=404, detail="Page not found")
                if response.status_code != 200:
                    raise HTTPException(status_code=response.status_code, detail="Failed to fetch page")
                return response.text
        except Exception as e:
            if isinstance(e, HTTPException):
                raise e
            self.logger.error(f"Error fetching {url}: {e}")
            raise HTTPException(status_code=500, detail=str(e))

    async def fetch_season_html(self, post_id: str, season_num: str, referer: str):
        url = f"{self.base_url}/wp-admin/admin-ajax.php?action=action_select_season&season={season_num}&post={post_id}"
        try:
            async with AsyncSession(impersonate="chrome120") as session:
                r = await session.get(url, headers={"User-Agent": self.headers["User-Agent"], "Referer": referer}, timeout=15)
                if r.status_code == 200:
                    return season_num, r.text
        except Exception as e:
            self.logger.error(f"Error fetching season {season_num}: {e}")
        return season_num, ""

    def _extract_image(self, img_tag):
        if not img_tag:
            return None
        src = img_tag.get('data-src') or img_tag.get('src')
        if src and src.startswith('//'):
            src = 'https:' + src
        return src

    def _extract_anime_list(self, soup, selector):
        animes = []
        items = soup.select(selector)
        for item in items:
            title_elem = item.select_one("h2, h3, .title, .entry-title")
            link_elem = item.select_one("a.lnk-blk")
            img_elem = item.select_one("img")
            
            if link_elem and link_elem.get("href"):
                title = title_elem.text.strip() if title_elem else ""
                if not title and img_elem and img_elem.get("alt"):
                    title = img_elem.get("alt").replace("Image ", "").strip()
                    
                animes.append({
                    "title": title,
                    "url": link_elem["href"],
                    "slug": link_elem["href"].strip("/").split("/")[-1],
                    "image": self._extract_image(img_elem)
                })
        return animes

    def _extract_episodes(self, soup_or_html, season_num=None):
        if isinstance(soup_or_html, str):
            soup = BeautifulSoup(soup_or_html, "lxml")
        else:
            soup = soup_or_html
            
        episodes = []
        ep_items = soup.select("article.episodes")
        for item in ep_items:
            ep_num = item.select_one(".num-epi")
            ep_title = item.select_one(".entry-title")
            ep_link = item.parent.select_one("a.lnk-blk") or item.select_one("a.lnk-blk")
            img_elem = item.select_one("img")
            
            ep_url = ep_link["href"] if ep_link else ""
            
            ep_data = {
                "number": ep_num.text.strip() if ep_num else "",
                "title": ep_title.text.strip() if ep_title else "",
                "url": ep_url,
                "id": ep_url.strip("/").split("/")[-1] if ep_url else "",
                "thumbnail": self._extract_image(img_elem)
            }
            if season_num is not None:
                ep_data["season"] = season_num
                
            episodes.append(ep_data)
        return episodes

    async def scrape_home(self):
        html = await self.fetch_page(self.base_url)
        soup = BeautifulSoup(html, "lxml")
        result = {}
        sections = soup.select("section")
        for section in sections:
            header = section.select_one("h2, h3, .title, .section-title")
            if header:
                section_name = header.text.strip()
                if not section_name:
                    continue
                key = section_name.lower().replace(" ", "_").replace("»", "").strip("_")
                animes = self._extract_anime_list(section, "article.post, .item, .post")
                if animes:
                    result[key] = animes
        return result

    async def scrape_search(self, query: str):
        url = f"{self.base_url}/?s={query}"
        html = await self.fetch_page(url)
        soup = BeautifulSoup(html, "lxml")
        return self._extract_anime_list(soup, "article.post")

    async def scrape_category(self, category: str, page: int = 1):
        if category == "movie":
            url = f"{self.base_url}/movies/page/{page}/"
        else:
            # Animesalt uses /category/language/... or other structures
            url = f"{self.base_url}/category/language/{category}/page/{page}/"
            
        try:
            html = await self.fetch_page(url)
            soup = BeautifulSoup(html, "lxml")
            results = self._extract_anime_list(soup, "article.post")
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
        # Find categories/genres in sidebar or footer
        links = soup.select("a[href*='/category/']")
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
        url = f"{self.base_url}/series/{slug}/"
        is_movie = False
        html = ""
        try:
            html = await self.fetch_page(url)
        except HTTPException as e:
            if e.status_code == 404:
                try:
                    url = f"{self.base_url}/movies/{slug}/"
                    html = await self.fetch_page(url)
                    is_movie = True
                except Exception:
                    raise HTTPException(status_code=404, detail="Anime/Movie not found")
            else:
                raise e
                
        soup = BeautifulSoup(html, "lxml")
        title_elem = soup.select_one("h1")
        title = title_elem.text.strip() if title_elem else ""
        desc_elem = soup.select_one("#overview-text p")
        description = desc_elem.text.strip() if desc_elem else ""
        
        genres = []
        genre_headers = soup.select("h4")
        for header in genre_headers:
            if "Genres" in header.text:
                genre_links = header.parent.select("a")
                genres = [g.text.strip() for g in genre_links]
                break
                
        thumbnail_elem = soup.select_one(".bd > div:first-child img")
        thumbnail = self._extract_image(thumbnail_elem)
        
        episodes = []
        movie_players = []
        
        if is_movie:
            iframes = soup.select("iframe")
            for iframe in iframes:
                src = iframe.get('data-src') or iframe.get('src')
                if src and "animesalt.ac" not in src and "youtube.com" not in src:
                    movie_players.append(src)
            episodes = self._extract_episodes(soup, "1")
        else:
            season_btns = soup.select(".season-btn")
            if season_btns:
                post_id = season_btns[0].get("data-post")
                season_nums = [btn.get("data-season") for btn in season_btns]
                tasks = [self.fetch_season_html(post_id, s, url) for s in season_nums]
                results = await asyncio.gather(*tasks)
                episodes_dict = {}
                for s_num, s_html in results:
                    if s_html:
                        episodes_dict[s_num] = self._extract_episodes(s_html, s_num)
                for s_num in sorted(episodes_dict.keys(), key=lambda x: int(x) if x.isdigit() else x):
                    episodes.extend(episodes_dict[s_num])
            else:
                episodes = self._extract_episodes(soup, "1")
            
        if is_movie and not episodes:
            episodes.append({
                "number": "1",
                "title": title,
                "url": f"{self.base_url}/movies/{slug}/",
                "id": slug,
                "is_movie": True
            })

        return {
            "title": title,
            "description": description,
            "genres": genres,
            "thumbnail": thumbnail,
            "is_movie": is_movie,
            "episodes": episodes,
            "movie_players": movie_players
        }

    async def scrape_episodes(self, anime_id: str, page: int = 1):
        return {"success": False, "message": "Not supported for this provider"}

    async def scrape_episode(self, episode_id: str):
        try:
            url = f"{self.base_url}/episode/{episode_id}/"
            html = await self.fetch_page(url)
        except HTTPException as e:
            if e.status_code == 404:
                url = f"{self.base_url}/movies/{episode_id}/"
                html = await self.fetch_page(url)
            else:
                raise e

        soup = BeautifulSoup(html, "lxml")
        iframe = soup.select_one("iframe")
        video_url = iframe["src"] if iframe else None
        m3u8_link = video_url if video_url and "m3u8" in video_url else None
        prev_episode_id = None
        next_episode_id = None
        for a in soup.find_all("a", href=True):
            html_str = str(a)
            if "19 20 9 12 19 4 19 20" in html_str:
                prev_episode_id = a["href"].strip("/").split("/")[-1]
            elif "5 4 15 12 5 20 5 4" in html_str:
                next_episode_id = a["href"].strip("/").split("/")[-1]
        return {
            "video_player": video_url,
            "m3u8_link": m3u8_link,
            "source": url,
            "next_episode_id": next_episode_id,
            "prev_episode_id": prev_episode_id
        }
