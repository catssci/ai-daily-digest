"""날짜 간 중복 기사를 방지하는 트래커."""
import json
import logging
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Optional

from src.models.article import Article

logger = logging.getLogger(__name__)

_DEFAULT_SEEN_FILE = "digests/.seen_urls.json"
_DEFAULT_RETENTION_DAYS = 7
_TITLE_SIMILARITY_THRESHOLD = 0.85


def _get_seen_path(config: Optional[dict]) -> Path:
    pub_config = (config or {}).get("publishers", {})
    return Path(pub_config.get("seen_file", _DEFAULT_SEEN_FILE))


def _get_retention_days(config: Optional[dict]) -> int:
    pub_config = (config or {}).get("publishers", {})
    return int(pub_config.get("seen_retention_days", _DEFAULT_RETENTION_DAYS))


def load_seen(config: Optional[dict] = None) -> dict:
    """seen URL 기록을 로드한다. {url: {"date": iso_date_str, "title": title_str}}"""
    path = _get_seen_path(config)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("seen 파일 로드 실패: %s", e)
        return {}


def save_seen(seen: dict, config: Optional[dict] = None) -> None:
    """seen URL 기록을 저장하고 오래된 항목을 정리한다."""
    retention_days = _get_retention_days(config)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
    pruned = {}
    for url, val in seen.items():
        d = val["date"] if isinstance(val, dict) else val
        if d >= cutoff:
            pruned[url] = val
    path = _get_seen_path(config)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(pruned, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        logger.warning("seen 파일 저장 실패: %s", e)


def filter_seen(articles: List[Article], config: Optional[dict] = None) -> List[Article]:
    """이전 digest에 이미 등장한 기사를 제거한다."""
    seen = load_seen(config)

    seen_titles = [
        val["title"]
        for val in seen.values()
        if isinstance(val, dict) and val.get("title")
    ]

    fresh = []
    url_removed = 0
    title_removed = 0

    for a in articles:
        if a.link in seen:
            url_removed += 1
            continue

        title_duplicate = False
        for seen_title in seen_titles:
            ratio = SequenceMatcher(None, a.title.lower(), seen_title.lower()).ratio()
            if ratio >= _TITLE_SIMILARITY_THRESHOLD:
                title_duplicate = True
                break

        if title_duplicate:
            title_removed += 1
            continue

        fresh.append(a)

    if url_removed:
        logger.info("cross-day URL 중복 제거: %d개 기사 제외", url_removed)
    if title_removed:
        logger.info("cross-day 제목 유사도 중복 제거: %d개 기사 제외", title_removed)

    return fresh


def mark_seen(articles: List[Article], config: Optional[dict] = None) -> None:
    """발행된 기사 URL을 seen으로 기록한다."""
    seen = load_seen(config)
    today = datetime.now(timezone.utc).isoformat()
    for a in articles:
        seen[a.link] = {"date": today, "title": a.title}
    save_seen(seen, config)
    logger.info("seen 기록 저장: %d개 URL", len(articles))
