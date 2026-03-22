"""🔴 즉시 대응 기사 발견 시 웹훅으로 알림을 전송한다."""
import json
import logging
from typing import List, Optional

import requests

from src.models.article import Article

logger = logging.getLogger(__name__)


def notify_high_impact(articles: List[Article], config: dict) -> None:
    """🔴 즉시 대응 기사가 있으면 웹훅으로 알림을 보낸다."""
    notifier_config = config.get("notifier", {})
    webhook_url = notifier_config.get("webhook_url", "")
    if not webhook_url:
        return

    red_articles = [a for a in articles if a.impact_level and "🔴" in a.impact_level]
    if not red_articles:
        return

    text_lines = [f"🔴 *AI Daily Digest — 즉시 대응 {len(red_articles)}건*\n"]
    for a in red_articles:
        action = f"\n   → {a.action}" if a.action else ""
        text_lines.append(f"• *{a.title}* ({a.source}){action}\n  {a.link}")

    payload = {"text": "\n".join(text_lines)}

    try:
        resp = requests.post(
            webhook_url,
            json=payload,
            timeout=10,
        )
        if resp.ok:
            logger.info("웹훅 알림 전송 완료: 🔴 %d건", len(red_articles))
        else:
            logger.warning("웹훅 알림 실패 (HTTP %d): %s", resp.status_code, resp.text[:200])
    except Exception as e:
        logger.warning("웹훅 알림 전송 예외: %s", e)
