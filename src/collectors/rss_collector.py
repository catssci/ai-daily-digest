import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import feedparser
import requests

from src.collectors.base import BaseCollector
from src.collectors.content_fetcher import fetch_content_if_needed
from src.models.article import Article

logger = logging.getLogger(__name__)


class RSSCollector(BaseCollector):
    """RSS 피드에서 기사를 수집하는 수집기."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self.feeds: List[dict] = config.get("rss_feeds", [])
        collection = config.get("collection", {})
        self.hours: int = collection.get("rss_hours", collection.get("hours", 168))
        self.max_per_source: int = collection.get("max_articles_per_source", 20)
        self.feed_timeout: int = collection.get("feed_timeout", 10)
        self.max_workers: int = collection.get("rss_max_workers", 5)
        self.failed_feeds: List[str] = []

    def collect(self) -> List[Article]:
        """모든 RSS 피드에서 기사를 병렬로 수집한다."""
        self.failed_feeds = []
        articles: List[Article] = []

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_feed = {
                executor.submit(self._parse_feed, feed_info): feed_info
                for feed_info in self.feeds
            }
            for future in as_completed(future_to_feed):
                feed_info = future_to_feed[future]
                try:
                    feed_articles = future.result()
                    articles.extend(feed_articles)
                    logger.info(
                        "%s에서 %d개 기사 수집", feed_info["name"], len(feed_articles)
                    )
                except Exception as e:
                    self.failed_feeds.append(feed_info["name"])
                    logger.warning(
                        "RSS 피드 수집 실패: %s - %s", feed_info.get("name", "unknown"), e
                    )

        logger.info(
            "RSS 총 %d개 기사 수집 완료 (실패: %d개 피드)",
            len(articles), len(self.failed_feeds),
        )
        return articles

    def _fetch_feed(self, url: str) -> feedparser.FeedParserDict:
        """requests로 피드를 fetch한 뒤 feedparser로 파싱한다.

        feedparser.parse(url)은 자체 timeout이 없어 hang이 발생할 수 있다.
        requests로 먼저 fetch해 timeout을 적용한 뒤 bytes를 feedparser에 넘긴다.
        """
        resp = requests.get(
            url,
            timeout=self.feed_timeout,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "application/rss+xml,application/xml,text/xml,*/*;q=0.8",
            },
        )
        resp.raise_for_status()
        return feedparser.parse(resp.content)

    def _parse_feed(self, feed_info: dict) -> List[Article]:
        """단일 RSS 피드를 파싱하여 Article 리스트를 반환한다."""
        feed = self._fetch_feed(feed_info["url"])
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.hours)
        articles: List[Article] = []

        for entry in feed.entries:
            if len(articles) >= self.max_per_source:
                break

            published = self._parse_published(entry)
            if published and published < cutoff:
                logger.debug("오래된 entry 스킵 (cutoff 이전): %s", entry.get("link", ""))
                continue

            link = entry.get("link", "")
            raw_summary = entry.get("summary", "")
            raw_content = entry.get("content", [{}])[0].get("value", "") if entry.get("content") else ""

            best_text = raw_content or raw_summary
            enriched = fetch_content_if_needed(link, best_text, self.config)

            article = Article(
                source=feed_info["name"],
                title=entry.get("title", ""),
                link=link,
                published=published or datetime.now(timezone.utc),
                summary=enriched,
                content=raw_content,
                priority=feed_info.get("priority", "medium"),
            )
            articles.append(article)

        return articles

    def _parse_published(self, entry: feedparser.FeedParserDict) -> Optional[datetime]:
        """feedparser 엔트리에서 발행 시간을 파싱한다."""
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            try:
                dt = datetime(*entry.published_parsed[:6])
                return dt.replace(tzinfo=timezone.utc)
            except Exception as e:
                logger.warning("날짜 파싱 실패: %s", e)
        return None
