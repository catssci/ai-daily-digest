import logging
from typing import List

from src.agents.base import BaseAgent, run_parallel
from src.agents.gemini_utils import GeminiClient
from src.models.article import Article

logger = logging.getLogger(__name__)


class SummarizerAgent(BaseAgent):
    """기사를 한국어로 요약하고 인사이트를 추출하는 Agent."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        summarization = config.get("summarization", {})
        self.max_summary_length: int = summarization.get("max_summary_length", 300)
        self.min_content_length: int = summarization.get("min_content_length", 80)
        self.max_workers: int = config.get("gemini", {}).get("max_workers", 5)
        model = config.get("gemini", {}).get("models", {}).get("summarizer")
        self.client = GeminiClient(config, model_override=model)

    def run(self, articles: List[Article], synthesis_context: str = None) -> List[Article]:
        """모든 기사에 대해 인사이트 요약을 병렬로 생성한다."""
        logger.info("SummarizerAgent 시작: %d개 기사 병렬 요약 (workers=%d)", len(articles), self.max_workers)

        def on_error(article: Article, e: Exception) -> Article:
            logger.error("요약 예외: %s - %s", article.title, e)
            article.ai_summary = article.summary
            article.key_points = []
            return article

        import functools
        summarize_fn = functools.partial(self._summarize, synthesis_context=synthesis_context)
        results = run_parallel(summarize_fn, articles, self.max_workers, on_error)
        logger.info("요약 완료: %d개 기사", len(results))
        return results

    def _summarize(self, article: Article, synthesis_context: str = None) -> Article:
        """Gemini API로 기사의 인사이트를 추출한다."""
        raw = article.content if len(article.content) > len(article.summary) else article.summary
        content_text = raw[:1500] if raw else ""

        has_content = len(content_text.strip()) >= self.min_content_length

        context_section = ""
        if synthesis_context:
            context_section = f"""
오늘의 전체 맥락:
{synthesis_context}

위 전체 맥락을 참고하여 이 기사가 오늘 AI 업계 전체 흐름에서 어떤 위치를 차지하는지 반영하세요.
"""

        prompt = f"""당신은 AI/LLM 기술 동향을 분석하는 시니어 리서처입니다.
아래 기사를 읽고 실무자·개발자 관점에서 핵심 인사이트를 추출하세요.

제목: {article.title}
출처: {article.source}
내용: {content_text if has_content else "(내용 없음 — 제목과 출처 기반으로 추론하세요)"}
{context_section}
반드시 아래 JSON 형식으로만 응답하세요:
{{
  "summary": "무엇이 왜 중요한지 중심으로 {self.max_summary_length}자 이내 한국어 작성",
  "significance": "이 뉴스가 AI/LLM 업계 또는 개발자에게 갖는 시사점을 1~2문장으로",
  "key_points": [
    "구체적 사실·수치·변화 중심 포인트",
    "기술적 또는 비즈니스적 함의 포인트",
    "실무자가 주목해야 할 액션 또는 리스크 포인트"
  ],
  "impact_level": "🔴 즉시 | 🟡 주시 | 🟢 참고 중 하나만",
  "action": "실무자가 지금 해야 할 구체적 행동 1문장 (동사로 시작)",
  "category": "모델출시 | 연구 | 오픈소스 | 비즈니스 | 안전규제 | 도구 중 하나만",
  "tldr": "30자 이내 핵심 한줄 (예: GPT-5 출시, 성능 2배 향상)"
}}

작성 규칙:
- summary: 단순 사실 나열 금지. "무엇이 달라졌는지, 왜 주목해야 하는지" 위주로 작성
- significance: 업계 트렌드·경쟁 구도·기술 변화 맥락에서 한 문장으로 핵심만
- key_points: 3개가 서로 다른 측면을 다룰 것 (중복·반복 절대 금지)
- impact_level 기준:
  * 🔴 즉시 = 지금 당장 확인·테스트해야 할 변화 (새 모델 출시, API 변경, 보안 이슈)
  * 🟡 주시 = 1~2주 내 영향 가능성 (기업 전략 변화, 연구 돌파구, 중요 발표)
  * 🟢 참고 = 배경 지식·장기 트렌드 (학술 논문, 방법론 소개, 업계 동향)
- action: 추상적 조언 금지. "~을 테스트해보세요", "~문서를 확인하세요" 등 구체적 행동
- category 기준:
  * 모델출시 = 새 모델/버전 발표, API 업데이트
  * 연구 = 학술 논문, 새로운 방법론
  * 오픈소스 = 오픈소스 프로젝트 릴리즈, 프레임워크 업데이트
  * 비즈니스 = 기업 전략, 인수합병, 투자, 시장 동향
  * 안전규제 = AI 안전, 규제, 윤리
  * 도구 = 개발 도구, 인프라, 튜토리얼
- tldr: 핵심 팩트만 30자 이내로 압축. 주어+동사+목적어 구조
- 수치·비교·이전 버전 대비 변화를 포함하면 더 좋음
- 내용이 부족하면 제목과 출처를 기반으로 합리적으로 추론하여 작성
- 기술 용어(LLM, RAG, fine-tuning 등)는 원문 그대로 사용"""

        try:
            result = self.client.generate_json(
                prompt, required_keys=["summary", "impact_level"],
            )
            article.ai_summary = result.get("summary", "")
            article.significance = result.get("significance", "")
            article.key_points = result.get("key_points", [])
            article.impact_level = result.get("impact_level", "🟢 참고")
            article.action = result.get("action", "")
            article.category = result.get("category", "도구")
            article.tldr = result.get("tldr", "")
        except Exception as e:
            logger.error("요약 실패: %s - %s", article.title, e)
            article.ai_summary = article.summary[:300] if article.summary else ""
            article.significance = ""
            article.key_points = []
            article.impact_level = "🟢 참고"
            article.action = ""
            article.category = "도구"
            article.tldr = ""

        return article
