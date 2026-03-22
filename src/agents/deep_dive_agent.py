"""🔴 핵심 기사를 자동으로 심층 분석하는 Deep Dive Agent."""
import logging
from typing import List

from src.agents.base import run_parallel
from src.agents.gemini_utils import GeminiClient
from src.collectors.content_fetcher import fetch_content_if_needed
from src.models.article import Article

logger = logging.getLogger(__name__)


class DeepDiveAgent:
    """🔴 핵심 기사를 자동으로 심층 분석하는 Agent."""

    def __init__(self, config: dict) -> None:
        self.config = config
        dd_config = config.get("deep_dive", {})
        self.enabled: bool = dd_config.get("enabled", True)
        self.max_per_day: int = dd_config.get("max_per_day", 3)
        self.max_workers: int = dd_config.get("max_workers", 2)
        self.min_content_length: int = dd_config.get("min_content_length", 200)
        model = config.get("gemini", {}).get("models", {}).get("deep_dive")
        self.client = GeminiClient(config, model_override=model)

    def run(self, articles: List[Article]) -> List[Article]:
        """🔴 임팩트 기사를 선별하여 심층 분석을 수행한다."""
        if not self.enabled:
            logger.info("Deep Dive Agent 비활성화됨")
            return articles

        # 🔴 기사만 선별, max_per_day 제한
        candidates = [a for a in articles if a.impact_level and "🔴" in a.impact_level]
        candidates = candidates[: self.max_per_day]

        if not candidates:
            logger.info("Deep Dive 대상 기사 없음 (🔴 기사 0건)")
            return articles

        logger.info("Deep Dive 시작: %d개 🔴 기사 분석", len(candidates))

        def on_error(article: Article, e: Exception) -> Article:
            logger.error("Deep Dive 실패: %s - %s", article.title, e)
            return article

        analyzed = run_parallel(self._analyze, candidates, self.max_workers, on_error)

        # 분석 결과를 원래 기사 목록에 반영
        analyzed_map = {a.link: a for a in analyzed}
        result = []
        for a in articles:
            if a.link in analyzed_map:
                result.append(analyzed_map[a.link])
            else:
                result.append(a)

        done_count = sum(1 for a in analyzed if a.deep_dive)
        logger.info("Deep Dive 완료: %d/%d개 분석 성공", done_count, len(candidates))
        return result

    def _analyze(self, article: Article) -> Article:
        """단일 기사에 대해 심층 분석을 수행한다."""
        # 1. 원문 본문 확보
        full_text = self._get_full_text(article)

        # 2. Gemini 심층 분석 프롬프트
        prompt = f"""당신은 AI/LLM 분야의 시니어 기술 분석가입니다.
아래 기사를 심층 분석하여 실무자가 바로 활용할 수 있는 인사이트를 제공하세요.

제목: {article.title}
출처: {article.source}
AI 요약: {article.ai_summary or ''}
본문: {full_text[:3000]}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "background": "이 기사의 기술적/산업적 배경 (2-3문장). 왜 지금 이것이 나왔는지.",
  "innovation": "핵심 혁신점 또는 변화 포인트 (2-3문장). 기존 대비 무엇이 다른지.",
  "practical_impact": "실무자/개발자에게 미치는 구체적 영향 (2-3문장). 무엇을 바꿔야 하는지.",
  "related_context": "관련 기술/논문/프로젝트 (2-3개). 함께 살펴볼 것들.",
  "risk_or_limitation": "주의할 점이나 한계 (1-2문장). 과대평가 방지."
}}

작성 규칙:
- 모든 내용은 한국어로 작성
- 추상적 표현 금지, 구체적 기술명/수치/비교 사용
- 기존 요약과 중복되지 않는 새로운 인사이트 위주
- 실무자가 "그래서 나는 뭘 해야 하나"에 답할 수 있어야 함"""

        try:
            result = self.client.generate_json(
                prompt, required_keys=["background", "innovation", "practical_impact"]
            )
            article.deep_dive = {
                "background": result.get("background", ""),
                "innovation": result.get("innovation", ""),
                "practical_impact": result.get("practical_impact", ""),
                "related_context": result.get("related_context", ""),
                "risk_or_limitation": result.get("risk_or_limitation", ""),
            }
            logger.info("Deep Dive 성공: %s", article.title)
        except Exception as e:
            logger.error("Deep Dive API 실패: %s - %s", article.title, e)

        return article

    def _get_full_text(self, article: Article) -> str:
        """기사의 전체 본문을 확보한다."""
        # content_fetcher를 활용하여 본문이 부족하면 원문 fetch 시도
        # min_content_length를 min_summary_length로 활용하여 fetch 여부 결정
        cf_config = self.config.get("content_fetcher", {})
        original_min = cf_config.get("min_summary_length")

        # Deep Dive용으로 더 긴 본문이 필요하므로 임시로 min_length를 높게 설정
        patched_config = {
            **self.config,
            "content_fetcher": {
                **cf_config,
                "min_summary_length": self.min_content_length,
                "max_content_length": cf_config.get("max_content_length", 2000) * 2,
            },
        }

        current_text = article.content if article.content else article.summary
        fetched = fetch_content_if_needed(
            url=article.link,
            current_summary=current_text,
            config=patched_config,
        )

        if fetched and len(fetched) > len(current_text):
            return fetched

        return current_text
