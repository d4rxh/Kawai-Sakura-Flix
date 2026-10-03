from abc import ABC, abstractmethod

class BaseProvider(ABC):
    @abstractmethod
    async def scrape_home(self):
        pass

    @abstractmethod
    async def scrape_search(self, query: str):
        pass

    @abstractmethod
    async def scrape_details(self, slug: str):
        pass

    @abstractmethod
    async def scrape_episodes(self, anime_id: str, page: int = 1):
        pass

    @abstractmethod
    async def scrape_episode(self, episode_id: str):
        pass
