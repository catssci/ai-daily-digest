"""다중 전문가 관점으로 기사를 분석하는 Analyst Team Agent."""
import logging
from typing import Dict, List

from src.agents.gemini_utils import GeminiClient
from src.models.article import Article

logger = logging.getLogger(__name__)

# Analyst 페르소나 정의
_PERSONAS: Dict[str, dict] = {
    "tech": {
        "name": "🔬 기술 분석가",
        "focus": "모델 아키텍처, 학습 기법, 인프라, 시스템 설계",
        "instruction": "기술적 혁신과 한계를 분석하세요. 성능 수치, 아키텍처 변화, 기술 스택 영향에 집중.",
    },
    "business": {
        "name": "💼 비즈니스 분석가",
        "focus": "시장 영향, 기업 전략, 경쟁 구도, 채용 트렌드",
        "instruction": "비즈니스 영향을 분석하세요. 시장 점유율 변화, 수익 모델, 경쟁 전략에 집중.",
    },
    "research": {
        "name": "📚 연구 분석가",
        "focus": "학술 기여, 방법론 혁신, 연구 트렌드",
        "instruction": "학술적 의미를 분석하세요. 방법론 발전, 벤치마크 결과, 연구 방향에 집중.",
    },
}


class AnalystTeam:
    """다중 전문가 페르소나로 기사 배치를 분석하는 Agent."""

    def __init__(self, config: dict) -> None:
        self.config = config
        at_config = config.get("analyst_team", {})
        self.enabled: bool = at_config.get("enabled", True)
        self.active_personas: List[str] = at_config.get("personas", ["tech", "business", "research"])
        model = config.get("gemini", {}).get("models", {}).get("analyst")
        self.client = GeminiClient(config, model_override=model)

    def run(self, articles: List[Article]) -> List[Article]:
        """전체 기사 배치에 대해 다관점 분석을 수행한다."""
        if not self.enabled:
            logger.info("Analyst Team 비활성화됨")
            return articles

        if not articles:
            return articles

        logger.info("Analyst Team 시작: %d개 기사, %d개 페르소나", len(articles), len(self.active_personas))

        # 배치 방식: 각 페르소나별로 전체 기사를 한 번에 분석 (API 호출 최소화)
        all_opinions: Dict[int, List[dict]] = {i: [] for i in range(len(articles))}

        for persona_key in self.active_personas:
            persona = _PERSONAS.get(persona_key)
            if not persona:
                continue

            opinions = self._analyze_batch(articles, persona_key, persona)
            for idx, opinion in opinions.items():
                if 0 <= idx < len(articles):
                    all_opinions[idx].append(opinion)

        # 기사에 analyst_opinions 할당
        for idx, article in enumerate(articles):
            article.analyst_opinions = all_opinions.get(idx, [])

        total = sum(len(ops) for ops in all_opinions.values())
        logger.info("Analyst Team 완료: 총 %d개 의견 생성", total)
        return articles

    def _analyze_batch(self, articles: List[Article], persona_key: str, persona: dict) -> Dict[int, dict]:
        """한 페르소나가 전체 기사 배치를 분석한다. 1 API 호출."""
        articles_text = ""
        for i, a in enumerate(articles):
            summary = a.ai_summary or a.summary or a.title
            articles_text += f"\n{i}. [{a.source}] {a.title}\n   요약: {summary[:150]}\n"

        prompt = f"""당신은 {persona['name']}입니다.
전문 분야: {persona['focus']}

{persona['instruction']}

아래 기사 목록을 분석하고, 각 기사에 대해 당신의 전문 관점에서 핵심 인사이트를 제공하세요.

기사 목록:
{articles_text}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "analyses": [
    {{"index": 0, "perspective": "이 기사에 대한 당신의 전문 관점 인사이트 (1-2문장)"}},
    {{"index": 1, "perspective": "..."}}
  ]
}}

규칙:
- 모든 기사에 대해 분석 제공 (건너뛰지 말 것)
- 각 perspective는 한국어로 1-2문장
- 당신의 전문 분야({persona['focus']})에 집중
- 다른 관점(기술/비즈니스/연구)은 다른 분석가가 담당하므로 자기 분야만 깊게
- 해당 기사와 당신 분야의 관련성이 낮으면 "해당 분야 직접 관련성 낮음" 으로 짧게"""

        try:
            result = self.client.generate_json(prompt, required_keys=["analyses"])
            analyses = result.get("analyses", [])

            opinions: Dict[int, dict] = {}
            for item in analyses:
                idx = item.get("index")
                perspective = item.get("perspective", "")
                if idx is not None and perspective:
                    opinions[int(idx)] = {
                        "persona": persona["name"],
                        "persona_key": persona_key,
                        "perspective": perspective,
                    }

            logger.info("%s 분석 완료: %d개 기사 처리", persona["name"], len(opinions))
            return opinions
        except Exception as e:
            logger.error("%s 분석 실패: %s", persona["name"], e)
            return {}
