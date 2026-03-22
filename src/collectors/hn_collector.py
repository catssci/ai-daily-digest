import logging
import time
from datetime import datetime, timezone
from typing import List, Optional, Set

import requests

from src.collectors.base import BaseCollector
from src.models.article import Article

logger = logging.getLogger(__name__)

HN_ALGOLIA_API = "https://hn.algolia.com/api/v1/search"


class HNCollector(BaseCollector):
    """Hacker News에서 AI/LLM 관련 기사를 수집하는 수집기."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        hn_config = config.get("hacker_news", {})
        self.enabled: bool = hn_config.get("enabled", True)
        self.keywords: List[str] = hn_config.get("keywords", [])
        self.min_score: int = hn_config.get("min_score", 10)
        self.limit: int = hn_config.get("limit", 100)
        self.timeout: int = hn_config.get("timeout", 10)
        hours: int = config.get("collection", {}).get("hours", 24)
        self.cutoff_ts: int = int(time.time()) - hours * 3600

    def collect(self) -> List[Article]:
        """Hacker News에서 키워드 기반으로 기사를 수집한다."""
        if not self.enabled:
            logger.info("Hacker News 수집이 비활성화되어 있습니다.")
            return []

        seen_urls: Set[str] = set()
        articles: List[Article] = []

        for keyword in self.keywords:
            try:
                keyword_articles = self._search_keyword(keyword, seen_urls)
                articles.extend(keyword_articles)
            except Exception as e:
                logger.warning("HN 키워드 검색 실패: %s - %s", keyword, e)

        logger.info("Hacker News 총 %d개 기사 수집 완료", len(articles))
        return articles

    def _search_keyword(self, keyword: str, seen_urls: Set[str]) -> List[Article]:
        """단일 키워드로 HN Algolia API를 검색한다."""
        params = {
            "query": keyword,
            "tags": "story",
            "numericFilters": f"points>{self.min_score},created_at_i>{self.cutoff_ts}",
            "hitsPerPage": self.limit,
        }

        response = requests.get(HN_ALGOLIA_API, params=params, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()

        articles: List[Article] = []
        for hit in data.get("hits", []):
            article = self._parse_hit(hit, seen_urls)
            if article:
                articles.append(article)

        return articles

    def _parse_hit(self, hit: dict, seen_urls: Set[str]) -> Optional[Article]:
        """HN API 결과 하나를 Article로 변환한다."""
        url = hit.get("url", "")
        if not url:
            url = f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"

        if url in seen_urls:
            return None
        seen_urls.add(url)

        created_at = hit.get("created_at_i")
        published = (
            datetime.fromtimestamp(created_at, tz=timezone.utc)
            if created_at
            else datetime.now(timezone.utc)
        )

        return Article(
            source="Hacker News",
            title=hit.get("title", ""),
            link=url,
            published=published,
            summary=hit.get("story_text", "") or "",
            score=hit.get("points"),
            priority="medium",
        )
