"""RSS summary가 부족할 때 원문 URL에서 본문을 추출하는 유틸리티."""
import logging
import re
from html.parser import HTMLParser
from typing import Optional

import requests

logger = logging.getLogger(__name__)

_SKIP_TAGS = {"script", "style", "nav", "footer", "header", "aside", "noscript", "iframe"}

# config.yaml의 content_fetcher 섹션이 없을 때 사용하는 기본값
_DEFAULT_MIN_SUMMARY_LENGTH = 150
_DEFAULT_MAX_CONTENT_LENGTH = 2000
_DEFAULT_TIMEOUT = 8


class _TextExtractor(HTMLParser):
    """HTML 태그를 제거하고 텍스트만 추출하는 파서."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag.lower() in _SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            text = data.strip()
            if len(text) > 20:  # 짧은 라벨/버튼 텍스트 무시
                self.chunks.append(text)


def fetch_content_if_needed(
    url: str,
    current_summary: str,
    config: Optional[dict] = None,
) -> str:
    """summary가 짧을 때만 원문을 fetch하여 본문을 반환한다.

    Args:
        url: 기사 원문 URL
        current_summary: 현재 RSS에서 가져온 summary
        config: 전체 config dict (없으면 기본값 사용)

    Returns:
        fetch한 본문 또는 원래 summary
    """
    cf_config = (config or {}).get("content_fetcher", {})
    min_length: int = cf_config.get("min_summary_length", _DEFAULT_MIN_SUMMARY_LENGTH)
    max_length: int = cf_config.get("max_content_length", _DEFAULT_MAX_CONTENT_LENGTH)
    timeout: int = cf_config.get("timeout", _DEFAULT_TIMEOUT)

    if len(current_summary) >= min_length:
        return current_summary

    # arXiv 논문은 이미 abstract가 summary에 포함되어 있으므로 fetch 불필요
    if "arxiv.org" in url:
        return current_summary

    fetched = _fetch_url(url, timeout=timeout, max_length=max_length)
    if fetched and len(fetched) > len(current_summary):
        logger.debug("원문 fetch 성공 (%d자): %s", len(fetched), url[:60])
        return fetched

    return current_summary


def _fetch_url(url: str, timeout: int, max_length: int) -> Optional[str]:
    """URL에서 텍스트 본문을 추출한다."""
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            allow_redirects=True,
        )
        resp.raise_for_status()

        content_type = resp.headers.get("content-type", "")
        if "html" not in content_type:
            return None

        parser = _TextExtractor()
        parser.feed(resp.text)

        text = " ".join(parser.chunks)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:max_length] if text else None

    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else 0
        if status in (403, 429):
            logger.warning("원문 fetch 차단 (%d) — bot detection 가능성: %s", status, url[:80])
        elif status == 404:
            logger.info("원문 fetch 404 (dead link): %s", url[:80])
        else:
            logger.debug("원문 fetch HTTP 오류 (%d): %s", status, url[:80])
        return None

    except Exception as e:
        logger.debug("원문 fetch 실패 (%s): %s", url[:60], e)
        return None
