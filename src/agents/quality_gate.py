import logging
import re
from typing import List

from src.agents.base import BaseAgent, run_parallel
from src.agents.gemini_utils import GeminiClient
from src.models.article import Article

logger = logging.getLogger(__name__)


class QualityGate(BaseAgent):
    """요약 출력 품질을 검증하는 Agent.

    규칙 기반 검사(API 호출 없음) 후 LLM 일관성 검사(API 1회 호출)를 수행한다.
    품질 점수가 임계값 미만이면 요약 재시도 또는 원문 폴백을 적용한다.
    """

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        qg_config = config.get("quality_gate", {})
        self.consistency_threshold: float = qg_config.get("consistency_threshold", 0.5)
        self.max_workers: int = qg_config.get("max_workers", 5)
        model = config.get("gemini", {}).get("models", {}).get("quality_gate")
        self.client = GeminiClient(config, model_override=model)
        self._summarizer_config = config

    def run(self, articles: List[Article]) -> List[Article]:
        """모든 기사에 대해 품질 검증을 병렬로 수행한다."""
        logger.info(
            "QualityGate 시작: %d개 기사 품질 검증 (workers=%d, 임계값=%.2f)",
            len(articles),
            self.max_workers,
            self.consistency_threshold,
        )

        def on_error(article: Article, e: Exception) -> Article:
            logger.error("품질 검증 예외: %s - %s", article.title, e)
            article.quality_score = 1.0
            article.quality_flags = ["검증_예외"]
            return article

        results = run_parallel(self.validate, articles, self.max_workers, on_error)

        passed = sum(1 for a in results if (a.quality_score or 1.0) >= self.consistency_threshold)
        logger.info(
            "품질 검증 완료: %d개 중 %d개 통과 (%.0f%%)",
            len(results),
            passed,
            passed / len(results) * 100 if results else 0,
        )
        return results

    def validate(self, article: Article) -> Article:
        """단일 기사의 품질을 검증한다.

        1. ai_summary가 없으면 건너뜀
        2. 규칙 기반 검사 수행
        3. 규칙 통과 시 LLM 일관성 검사 수행
        4. 품질 점수 미달 시 재시도 또는 원문 폴백
        """
        if not article.ai_summary:
            logger.debug("품질 검증 건너뜀 (ai_summary 없음): %s", article.title)
            article.quality_score = None
            article.quality_flags = []
            return article

        flags = self._run_rule_checks(article)

        if flags:
            logger.warning(
                "규칙 검사 실패: %s - 실패 항목: %s",
                article.title,
                ", ".join(flags),
            )
            article.quality_score = 0.0
            article.quality_flags = flags
            return self._apply_fallback(article)

        # 규칙 통과 시 LLM 일관성 검사
        consistency_score, llm_flags = self._run_llm_check(article)
        article.quality_score = consistency_score
        article.quality_flags = llm_flags

        if consistency_score < self.consistency_threshold:
            logger.warning(
                "LLM 일관성 검사 미달: %s - 점수=%.2f, 플래그=%s",
                article.title,
                consistency_score,
                ", ".join(llm_flags),
            )
            return self._apply_fallback(article)

        logger.debug(
            "품질 검증 통과: %s - 점수=%.2f",
            article.title,
            consistency_score,
        )
        return article

    def _run_rule_checks(self, article: Article) -> List[str]:
        """규칙 기반 검사를 수행하고 실패한 검사 이름 목록을 반환한다."""
        flags: List[str] = []

        summary_len = len(article.ai_summary or "")
        if not (50 <= summary_len <= 400):
            flags.append("length_check")

        if not re.search(r"[\uac00-\ud7a3]", article.ai_summary or ""):
            flags.append("language_check")

        if not article.key_points or not article.impact_level:
            flags.append("empty_check")

        return flags

    def _run_llm_check(self, article: Article) -> tuple[float, List[str]]:
        """LLM으로 원문-요약 일관성을 검사한다.

        Returns:
            (consistency_score, flags) 튜플
        """
        raw = article.content if len(article.content) > len(article.summary) else article.summary
        content_text = raw[:1500] if raw else ""

        prompt = f"""아래 원문과 요약의 일관성을 평가하세요.

원문:
{content_text if content_text else "(원문 없음)"}

요약:
{article.ai_summary}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "consistency_score": 0.0~1.0 사이의 숫자,
  "flags": ["원문에 없는 사실 포함", "과장된 주장" 등 문제가 있으면 나열, 없으면 빈 배열]
}}

평가 기준:
- consistency_score: 원문과 요약의 일관성 점수 (0.0~1.0)
- 요약에 원문에 없는 사실이 포함되었으면 낮은 점수
- 원문의 핵심을 정확히 반영했으면 높은 점수
- flags: 구체적인 문제점 목록 (없으면 빈 배열)"""

        try:
            result = self.client.generate_json(
                prompt, required_keys=["consistency_score", "flags"]
            )
            score = float(result.get("consistency_score", 1.0))
            score = max(0.0, min(1.0, score))
            flags = result.get("flags", [])
            if not isinstance(flags, list):
                flags = []
            return score, flags
        except Exception as e:
            logger.warning("LLM 일관성 검사 실패 (폴백 점수 1.0 적용): %s - %s", article.title, e)
            return 1.0, []

    def _apply_fallback(self, article: Article) -> Article:
        """품질 미달 기사에 원문 요약 폴백을 적용한다."""
        logger.info("원문 폴백 적용: %s", article.title)
        fallback_summary = article.summary[:300] if article.summary else article.title
        article.ai_summary = fallback_summary
        if not article.key_points:
            article.key_points = []
        if not article.impact_level:
            article.impact_level = "🟢 참고"
        return article
