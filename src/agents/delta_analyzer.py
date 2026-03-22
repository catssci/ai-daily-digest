"""어제 digest와 오늘 필터링된 기사를 비교하여 변화를 분석한다."""
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import List

from src.agents.gemini_utils import GeminiClient
from src.models.reports import DeltaReport

logger = logging.getLogger(__name__)


def _extract_keywords(articles: list[dict]) -> list[str]:
    """기사 dict 목록에서 제목 기반 키워드를 추출한다."""
    keywords = []
    for a in articles:
        title = a.get("title", "")
        if title:
            keywords.append(title)
    return keywords


def _extract_keywords_from_record(record: dict) -> list[str]:
    """저장된 digest JSON 레코드에서 키워드를 추출한다."""
    keywords = []
    for a in record.get("articles", []):
        title = a.get("title", "")
        if title:
            keywords.append(title)
    return keywords


def _topic_tokens(titles: list[str]) -> set[str]:
    """제목 목록에서 의미 있는 단어 토큰 집합을 반환한다."""
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
        "has", "have", "had", "will", "would", "can", "could", "should",
        "new", "how", "why", "what", "when", "where", "this", "that",
        "as", "up", "it", "its",
    }
    tokens = set()
    for title in titles:
        words = title.lower().replace("-", " ").replace("_", " ").split()
        for word in words:
            cleaned = word.strip(".,!?:;\"'()")
            if len(cleaned) >= 3 and cleaned not in stop_words:
                tokens.add(cleaned)
    return tokens


def _frequency_map(titles: list[str]) -> dict[str, int]:
    """단어별 등장 빈도 맵을 반환한다."""
    freq: dict[str, int] = {}
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
        "has", "have", "had", "will", "would", "can", "could", "should",
        "new", "how", "why", "what", "when", "where", "this", "that",
        "as", "up", "it", "its",
    }
    for title in titles:
        words = title.lower().replace("-", " ").replace("_", " ").split()
        for word in words:
            cleaned = word.strip(".,!?:;\"'()")
            if len(cleaned) >= 3 and cleaned not in stop_words:
                freq[cleaned] = freq.get(cleaned, 0) + 1
    return freq


class DeltaAnalyzer:
    """어제 digest와 오늘 필터링된 기사를 비교하는 Agent."""

    def __init__(self, config: dict) -> None:
        self._config = config
        synthesis_model = config.get("gemini", {}).get("models", {}).get("synthesis")
        self._client = GeminiClient(config, model_override=synthesis_model)
        self._digest_dir = Path(config.get("output", {}).get("directory", "digests"))

    def _load_yesterday_record(self) -> dict | None:
        """어제 날짜의 digest JSON을 로드한다. 없으면 None을 반환한다."""
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        json_fmt = self._config.get("output", {}).get("json_filename_format", "{date}.json")
        json_path = self._digest_dir / json_fmt.format(date=yesterday)

        if not json_path.exists():
            logger.info("어제 digest 없음: %s", json_path)
            return None

        try:
            return json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("어제 digest 로드 실패: %s", e)
            return None

    def run(self, filtered_articles: list[dict]) -> DeltaReport:
        """오늘 필터링된 기사와 어제 digest를 비교하여 DeltaReport를 반환한다."""
        yesterday_record = self._load_yesterday_record()

        today_titles = _extract_keywords(filtered_articles)
        yesterday_titles = _extract_keywords_from_record(yesterday_record) if yesterday_record else []

        today_tokens = _topic_tokens(today_titles)
        yesterday_tokens = _topic_tokens(yesterday_titles)

        new_tokens = today_tokens - yesterday_tokens
        gone_tokens = yesterday_tokens - today_tokens

        today_freq = _frequency_map(today_titles)
        yesterday_freq = _frequency_map(yesterday_titles)

        rising_tokens = {
            token for token in (today_tokens & yesterday_tokens)
            if today_freq.get(token, 0) > yesterday_freq.get(token, 0)
        }

        new_topics = sorted(new_tokens)[:10]
        gone_topics = sorted(gone_tokens)[:10]
        rising_topics = sorted(rising_tokens)[:10]

        summary = self._generate_summary(
            today_titles, yesterday_titles, new_topics, gone_topics, rising_topics
        )

        return DeltaReport(
            new_topics=new_topics,
            gone_topics=gone_topics,
            rising_topics=rising_topics,
            summary=summary,
        )

    def _generate_summary(
        self,
        today_titles: List[str],
        yesterday_titles: List[str],
        new_topics: List[str],
        gone_topics: List[str],
        rising_topics: List[str],
    ) -> str:
        """Gemini를 사용하여 어제 대비 변화를 한국어 2-3문장으로 요약한다."""
        if not today_titles and not yesterday_titles:
            return ""

        today_sample = "\n".join(f"- {t}" for t in today_titles[:15])
        yesterday_sample = "\n".join(f"- {t}" for t in yesterday_titles[:15])
        new_str = ", ".join(new_topics) if new_topics else "없음"
        gone_str = ", ".join(gone_topics) if gone_topics else "없음"
        rising_str = ", ".join(rising_topics) if rising_topics else "없음"

        prompt = f"""다음은 어제와 오늘의 AI/LLM 기술 뉴스 제목 목록입니다.

[오늘 기사]
{today_sample}

[어제 기사]
{yesterday_sample}

[분석 결과]
- 새로 등장한 주제: {new_str}
- 사라진 주제: {gone_str}
- 급상승한 주제: {rising_str}

위 분석을 바탕으로, 어제 대비 오늘 AI 뉴스의 흐름이 어떻게 변했는지 2-3문장으로 한국어로 요약해 주세요.
응답은 JSON 형식으로 반환하세요: {{"summary": "요약 내용"}}"""

        try:
            result = self._client.generate_json(prompt, required_keys=["summary"])
            return result.get("summary", "")
        except Exception as e:
            logger.warning("Delta 요약 생성 실패: %s", e)
            if new_topics:
                return f"오늘은 {', '.join(new_topics[:3])} 관련 새로운 주제가 등장했습니다."
            return ""
