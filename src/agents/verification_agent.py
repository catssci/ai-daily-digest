import logging
from difflib import SequenceMatcher
from typing import List

from src.agents.base import BaseAgent
from src.agents.gemini_utils import GeminiClient
from src.models.article import Article

logger = logging.getLogger(__name__)


class VerificationAgent(BaseAgent):
    """동일 사건을 여러 소스에서 교차 확인하여 신뢰도를 부여하는 Agent."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        vc = config.get("verification", {})
        self.enabled: bool = vc.get("enabled", True)
        self.similarity_threshold: float = vc.get("similarity_threshold", 0.6)
        model = config.get("gemini", {}).get("models", {}).get("verification")
        self.client = GeminiClient(config, model_override=model)

    def run(self, articles: List[Article]) -> List[Article]:
        """기사 간 교차 검증을 수행하고 신뢰도 라벨을 부여한다."""
        if not self.enabled:
            logger.info("VerificationAgent: 비활성화, 스킵")
            return articles

        logger.info("VerificationAgent 시작: %d개 기사 처리", len(articles))

        # Step 1: 관련 기사 그룹 탐색
        groups = self._find_related_groups(articles)

        # Step 2: 그룹별 일관성 검증
        for group in groups:
            if len(group) >= 2:
                self._verify_group(group)

        # Step 3: 그룹에 포함되지 않은 단독 소스 기사 처리
        grouped_links = {a.link for group in groups for a in group}
        for a in articles:
            if a.link not in grouped_links:
                a.confidence = "single_source"
                a.corroborating_sources = []

        confirmed = sum(1 for a in articles if a.confidence == "confirmed")
        conflicting = sum(1 for a in articles if a.confidence == "conflicting")
        single = sum(1 for a in articles if a.confidence == "single_source")
        logger.info(
            "교차 검증 완료: confirmed=%d, conflicting=%d, single_source=%d",
            confirmed, conflicting, single,
        )

        return articles

    def _find_related_groups(self, articles: List[Article]) -> List[List[Article]]:
        """제목 유사도 기반으로 관련 기사 그룹을 찾는다."""
        used: set[int] = set()
        groups: List[List[Article]] = []

        for i, a in enumerate(articles):
            if i in used:
                continue
            group = [a]
            used.add(i)
            for j, b in enumerate(articles):
                if j in used or j <= i:
                    continue
                ratio = SequenceMatcher(None, a.title.lower(), b.title.lower()).ratio()
                if ratio >= self.similarity_threshold:
                    group.append(b)
                    used.add(j)
            if len(group) >= 2:
                groups.append(group)

        logger.info("관련 기사 그룹 발견: %d개 그룹", len(groups))
        return groups

    def _verify_group(self, group: List[Article]) -> None:
        """그룹 내 기사들의 정보 일관성을 검증한다."""
        articles_text = ""
        for i, a in enumerate(group, 1):
            summary = a.ai_summary or a.summary
            articles_text += f"\n기사 {i} [{a.source}]: {a.title}\n요약: {summary[:200]}\n"

        prompt = f"""다음은 같은 사건/주제를 다룬 것으로 보이는 기사들입니다.
{articles_text}

이 기사들이 서로 일관된 정보를 제공하는지 분석해주세요.

반드시 아래 JSON 형식으로만 응답하세요:
{{"consistency": "confirmed" 또는 "conflicting", "reason": "판단 이유 1문장"}}

- confirmed: 핵심 사실이 일치함
- conflicting: 중요한 사실에서 불일치가 있음"""

        try:
            result = self.client.generate_json(prompt, required_keys=["consistency"])
            consistency = result.get("consistency", "confirmed")

            sources = [a.source for a in group]
            for a in group:
                a.confidence = consistency
                a.corroborating_sources = [s for s in sources if s != a.source]

            logger.info(
                "그룹 검증 결과: %s (%d개 기사, 소스: %s)",
                consistency, len(group), ", ".join(sources),
            )
        except Exception as e:
            logger.error("교차 검증 실패: %s", e)
            for a in group:
                a.confidence = "single_source"
                a.corroborating_sources = []
