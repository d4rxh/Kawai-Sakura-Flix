import os
from .providers.desidubanime import DesidubanimeProvider
from .providers.animesalt import AnimesaltProvider
from .redis_cache import cache

ACTIVE_PROVIDER_NAME = os.getenv("ACTIVE_PROVIDER", "desidubanime").lower()

desidub_provider = DesidubanimeProvider()
animesalt_provider = AnimesaltProvider()

def get_provider(name: str = ACTIVE_PROVIDER_NAME):
    if name == "animesalt":
        return animesalt_provider
    return desidub_provider

provider = get_provider()

async def scrape_home():
    cache_key = f"home:{ACTIVE_PROVIDER_NAME}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    data = await provider.scrape_home()
    if data and (data.get("spotlight") or data.get("top_10") or data.get("fresh_drops")):
        cache.set(cache_key, data, ttl=1800)  # 30 mins
    return data

async def scrape_search(query: str):
    cache_key = f"search:{ACTIVE_PROVIDER_NAME}:{query.lower().strip()}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    data = await provider.scrape_search(query)
    if data:
        cache.set(cache_key, data, ttl=3600)  # 1 hour
    return data

async def scrape_details(slug: str):
    cache_key = f"details:{slug}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    
    if slug.startswith("animesalt|"):
        data = await animesalt_provider.scrape_details(slug.replace("animesalt|", ""))
    else:
        clean = slug.replace("desidubanime|", "")
        data = await desidub_provider.scrape_details(clean)
        
    if data and data.get("title") and data.get("title") != "Untitled":
        cache.set(cache_key, data, ttl=86400)  # 24 hours
    return data

async def scrape_episodes(anime_id: str, page: int = 1):
    cache_key = f"episodes:{anime_id}:{page}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    if anime_id.startswith("animesalt|"):
        data = await animesalt_provider.scrape_episodes(anime_id.replace("animesalt|", ""), page)
    else:
        clean = anime_id.replace("desidubanime|", "")
        data = await desidub_provider.scrape_episodes(clean, page)
    if data:
        cache.set(cache_key, data, ttl=3600)  # 1 hour
    return data

async def scrape_episode(episode_id: str):
    cache_key = f"stream:{episode_id}"
    cached = cache.get(cache_key)
    if cached:
        return cached
    if episode_id.startswith("animesalt|"):
        data = await animesalt_provider.scrape_episode(episode_id.replace("animesalt|", ""))
    else:
        clean = episode_id.replace("desidubanime|", "")
        data = await desidub_provider.scrape_episode(clean)
    if data:
        cache.set(cache_key, data, ttl=1800)  # 30 mins
    return data

async def scrape_stream(episode_id: str):
    return await scrape_episode(episode_id)
