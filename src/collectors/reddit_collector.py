"""Reddit에서 AI/LLM 관련 인기 게시물을 수집하는 수집기."""

import logging
import time
from datetime import datetime, timezone
from typing import List, Set

import requests

from src.collectors.base import BaseCollector
from src.models.article import Article

logger = logging.getLogger(__name__)

_REDDIT_JSON_SUFFIX = "/top.json"


class RedditCollector(BaseCollector):
    """Reddit 서브레딧에서 AI/LLM 관련 인기 게시물을 수집하는 수집기."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        reddit_config = config.get("reddit", {})
        self.enabled: bool = reddit_config.get("enabled", True)
        self.subreddits: List[dict] = reddit_config.get("subreddits", [])
        self.min_score: int = reddit_config.get("min_score", 20)
        self.limit: int = reddit_config.get("limit", 20)
        self.timeout: int = reddit_config.get("timeout", 10)
        hours: int = config.get("collection", {}).get("hours", 24)
        self.cutoff_ts: int = int(time.time()) - hours * 3600

    def collect(self) -> List[Article]:
        """Reddit 서브레딧에서 인기 게시물을 수집한다."""
        if not self.enabled:
            logger.info("Reddit 수집이 비활성화되어 있습니다.")
            return []

        if not self.subreddits:
            logger.info("Reddit 서브레딧이 설정되지 않았습니다.")
            return []

        seen_urls: Set[str] = set()
        articles: List[Article] = []

        for sub_info in self.subreddits:
            try:
                sub_articles = self._fetch_subreddit(sub_info, seen_urls)
                articles.extend(sub_articles)
                logger.info(
                    "Reddit r/%s에서 %d개 게시물 수집",
                    sub_info["name"], len(sub_articles),
                )
            except Exception as e:
                logger.warning(
                    "Reddit r/%s 수집 실패: %s", sub_info.get("name", "?"), e,
                )

        logger.info("Reddit 총 %d개 게시물 수집 완료", len(articles))
        return articles

    def _fetch_subreddit(
        self, sub_info: dict, seen_urls: Set[str],
    ) -> List[Article]:
        """단일 서브레딧에서 인기 게시물을 가져온다."""
        name = sub_info["name"]
        url = f"https://www.reddit.com/r/{name}{_REDDIT_JSON_SUFFIX}"
        params = {"t": "day", "limit": self.limit}
        headers = {"User-Agent": "AIDigestBot/1.0 (Reddit Reader)"}

        resp = requests.get(url, params=params, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()

        articles: List[Article] = []
        for child in data.get("data", {}).get("children", []):
            article = self._parse_post(child.get("data", {}), sub_info, seen_urls)
            if article:
                articles.append(article)

        return articles

    def _parse_post(
        self, post: dict, sub_info: dict, seen_urls: Set[str],
    ) -> Article | None:
        """Reddit 게시물을 Article로 변환한다."""
        score = post.get("score", 0)
        if score < self.min_score:
            return None

        created_utc = post.get("created_utc", 0)
        if created_utc < self.cutoff_ts:
            return None

        # 외부 링크가 있으면 그것을 사용, 없으면 Reddit 댓글 페이지
        url = post.get("url", "")
        is_self = post.get("is_self", False)
        permalink = f"https://www.reddit.com{post.get('permalink', '')}"
        link = permalink if is_self else (url or permalink)

        if link in seen_urls:
            return None
        seen_urls.add(link)

        published = datetime.fromtimestamp(created_utc, tz=timezone.utc)
        title = post.get("title", "")
        selftext = post.get("selftext", "")[:500] if is_self else ""
        num_comments = post.get("num_comments", 0)
        subreddit_name = sub_info["name"]

        summary = selftext or f"Reddit r/{subreddit_name} | {score} upvotes, {num_comments} comments"

        return Article(
            source=f"Reddit r/{subreddit_name}",
            title=title,
            link=link,
            published=published,
            summary=summary,
            score=score,
            priority=sub_info.get("priority", "medium"),
        )
