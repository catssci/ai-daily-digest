"""arXiv API에서 최신 AI/ML 논문을 수집하는 수집기."""
import logging
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List
from xml.etree import ElementTree as ET

import requests

from src.collectors.base import BaseCollector
from src.models.article import Article

logger = logging.getLogger(__name__)

_ARXIV_API = "http://export.arxiv.org/api/query"
_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


class ArxivCollector(BaseCollector):
    """arXiv API로 최신 AI/ML 논문을 수집하는 수집기."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        arxiv_config = config.get("arxiv", {})
        self.enabled: bool = arxiv_config.get("enabled", True)
        self.categories: List[str] = arxiv_config.get("categories", ["cs.AI", "cs.CL", "cs.LG"])
        self.max_per_category: int = arxiv_config.get("max_per_category", 10)
        self.timeout: int = arxiv_config.get("timeout", 15)
        hours: int = config.get("collection", {}).get("hours", 24)
        self.cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        output_dir: str = config.get("output", {}).get("directory", "digests")
        self.cache_dir: Path = Path(output_dir) / ".cache"
        os.makedirs(self.cache_dir, exist_ok=True)

    def collect(self) -> List[Article]:
        """arXiv에서 카테고리별 최신 논문을 수집한다."""
        if not self.enabled:
            logger.info("arXiv 수집이 비활성화되어 있습니다.")
            return []

        seen_ids: set[str] = set()
        articles: List[Article] = []

        for category in self.categories:
            try:
                cat_articles = self._fetch_category(category, seen_ids)
                articles.extend(cat_articles)
                logger.info("arXiv %s에서 %d개 논문 수집", category, len(cat_articles))
            except Exception as e:
                logger.warning("arXiv 수집 실패 (%s): %s", category, e)

        logger.info("arXiv 총 %d개 논문 수집 완료", len(articles))
        return articles

    def _cache_path(self, category: str) -> Path:
        """카테고리와 오늘 날짜로 캐시 파일 경로를 반환한다."""
        today = date.today().isoformat()
        return self.cache_dir / f"arxiv_{category}_{today}.xml"

    def _fetch_category(self, category: str, seen_ids: set[str]) -> List[Article]:
        """단일 카테고리에서 최신 논문을 가져온다."""
        cache_file = self._cache_path(category)
        if cache_file.exists():
            logger.info("arXiv %s 캐시 사용: %s", category, cache_file)
            xml_text = cache_file.read_text(encoding="utf-8")
        else:
            params = {
                "search_query": f"cat:{category}",
                "start": 0,
                "max_results": self.max_per_category * 2,  # cutoff 필터 여유분
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            }
            resp = requests.get(_ARXIV_API, params=params, timeout=self.timeout)
            resp.raise_for_status()
            xml_text = resp.text
            cache_file.write_text(xml_text, encoding="utf-8")

        root = ET.fromstring(xml_text)
        articles: List[Article] = []

        for entry in root.findall("atom:entry", _NS):
            article = self._parse_entry(entry, category, seen_ids)
            if article:
                articles.append(article)
            if len(articles) >= self.max_per_category:
                break

        return articles

    def _parse_entry(self, entry: ET.Element, category: str, seen_ids: set[str]) -> Article | None:
        arxiv_id = (entry.findtext("atom:id", "", _NS) or "").strip()
        if arxiv_id in seen_ids:
            return None
        seen_ids.add(arxiv_id)

        # 발행일 파싱
        published_str = entry.findtext("atom:published", "", _NS) or ""
        try:
            published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
        except Exception:
            published = datetime.now(timezone.utc)

        if published < self.cutoff:
            return None

        title = (entry.findtext("atom:title", "", _NS) or "").strip().replace("\n", " ")
        summary = (entry.findtext("atom:summary", "", _NS) or "").strip().replace("\n", " ")
        link = arxiv_id  # arXiv ID URL이 곧 링크

        # PDF 링크로 교체
        for link_el in entry.findall("atom:link", _NS):
            if link_el.get("type") == "text/html":
                link = link_el.get("href", link)
                break

        # 저자
        authors = [
            (a.findtext("atom:name", "", _NS) or "").strip()
            for a in entry.findall("atom:author", _NS)
        ]
        author_str = ", ".join(authors[:3])
        if len(authors) > 3:
            author_str += " et al."

        return Article(
            source=f"arXiv ({category})",
            title=title,
            link=link,
            published=published,
            summary=f"[{author_str}] {summary}"[:1000],
            priority="high",
        )
