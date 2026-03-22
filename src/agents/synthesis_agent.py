import logging
from typing import List, Optional

from src.agents.gemini_utils import GeminiClient
from src.models.article import Article
from src.models.reports import SynthesisReport, Theme

logger = logging.getLogger(__name__)


class CrossArticleSynthesisAgent:
    """오늘의 기사 전체를 한 번에 분석해 Big Picture를 합성하는 Agent.

    기사 목록을 단일 Gemini 호출로 처리하여 공통 테마, 대립 구도,
    오늘을 대표하는 한 문장을 생성한다.
    BaseAgent를 상속하지 않음 — 반환 타입이 List[Article]이 아닌 Optional[SynthesisReport].
    """

    def __init__(self, config: dict) -> None:
        self.config = config
        model = config.get("gemini", {}).get("models", {}).get("synthesis")
        self.client = GeminiClient(config, model_override=model)

    def run(self, articles: List[Article]) -> Optional[SynthesisReport]:
        """기사 목록을 받아 SynthesisReport를 반환한다. 실패 시 None 반환."""
        if not articles:
            return None

        logger.info("CrossArticleSynthesisAgent 시작: %d개 기사 분석", len(articles))

        article_list = "\n".join(
            f"{idx}. [{a.source}] {a.title}"
            # SummarizerAgent 실행 전 단계 — ai_summary는 아직 None, RSS 원문 summary 사용
            + (f" — {(a.ai_summary or a.summary)[:120]}" if (a.ai_summary or a.summary) else "")
            for idx, a in enumerate(articles, start=1)
        )

        prompt = f"""당신은 AI/LLM 업계 전문 애널리스트입니다.
오늘 수집된 기사 목록을 보고, 전체를 관통하는 Big Picture를 합성하세요.

=== 오늘의 기사 목록 ===
{article_list}

=== 분석 지시 ===
1. 기사들을 가로질러 보이는 핵심 테마 2~3개를 찾으세요.
2. 주목할 경쟁·대립·협력 구도가 있다면 한 문장으로 표현하세요.
3. 오늘 AI 업계를 가장 잘 대표하는 한 문장을 작성하세요.

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "one_liner": "오늘 AI 업계를 한 문장으로 요약 (구체적 사실 포함, 50자 이내)",
  "themes": [
    {{
      "title": "테마명 (10자 이내)",
      "description": "테마 설명 2~3문장. 왜 이것이 오늘의 핵심인지, 어떤 변화를 의미하는지",
      "article_indices": [1, 3, 7]
    }}
  ],
  "tension": "주목할 경쟁·대립·협력 구도 한 문장 (없으면 null)",
  "highlight_indices": [2, 5, 11]
}}

작성 규칙:
- one_liner: 날짜·시간 없이 오늘 일어난 일의 핵심만
- themes: 2~3개, 서로 다른 측면 (중복 금지)
- article_indices: 1-based, 해당 테마를 뒷받침하는 기사 번호
- description: 추상적 언급 금지, 구체적 기업·기술·수치 언급
- highlight_indices: 오늘 반드시 읽어야 할 핵심 기사 최대 3개 (1-based 번호)"""

        try:
            result = self.client.generate_json(
                prompt, required_keys=["one_liner", "themes"],
            )
            themes = [
                Theme(
                    title=t.get("title", ""),
                    description=t.get("description", ""),
                    article_indices=t.get("article_indices", []),
                )
                for t in result.get("themes", [])
            ]
            report = SynthesisReport(
                one_liner=result.get("one_liner", ""),
                themes=themes,
                tension=result.get("tension"),
                highlight_indices=result.get("highlight_indices", []),
            )
            logger.info("Big Picture 합성 완료: %d개 테마", len(themes))
            return report
        except Exception as e:
            logger.error("CrossArticleSynthesisAgent 실패: %s", e)
            return None
