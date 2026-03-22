"""생성된 Digest에 대해 자연어 질의응답하는 Q&A Agent."""
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

from google.genai import types

from src.agents.gemini_utils import GeminiClient

logger = logging.getLogger(__name__)


class QAAgent:
    """Digest JSON 데이터를 기반으로 자연어 질의에 응답하는 Agent."""

    def __init__(self, config: dict) -> None:
        self.config = config
        qa_config = config.get("qa", {})
        self.enabled: bool = qa_config.get("enabled", False)
        self.max_context_articles: int = qa_config.get("max_context_articles", 20)
        self.max_history: int = qa_config.get("max_history", 10)
        self.digest_dir = Path(config.get("output", {}).get("directory", "digests"))
        model = config.get("gemini", {}).get("models", {}).get("qa")
        self.client = GeminiClient(config, model_override=model)
        self.history: List[dict] = []  # {"role": "user"/"assistant", "content": str}

    def ask(self, question: str, target_date: Optional[str] = None) -> str:
        """질문에 대해 Digest 데이터를 기반으로 응답한다."""
        if not self.enabled:
            return "Q&A 기능이 비활성화되어 있습니다. config.yaml에서 qa.enabled를 true로 설정하세요."

        if not target_date:
            target_date = date.today().isoformat()

        context = self._load_context(target_date)
        if not context:
            return f"{target_date} 날짜의 다이제스트를 찾을 수 없습니다."

        # 대화 이력 구성
        history_text = ""
        if self.history:
            recent = self.history[-self.max_history :]
            for msg in recent:
                role = "사용자" if msg["role"] == "user" else "AI"
                history_text += f"\n{role}: {msg['content']}"

        prompt = f"""당신은 AI Daily Digest의 Q&A 어시스턴트입니다.
아래 다이제스트 데이터를 기반으로 사용자 질문에 정확하고 유용하게 답변하세요.

날짜: {target_date}
기사 수: {len(context.get('articles', []))}

다이제스트 데이터:
{self._format_context(context)}

{"대화 이력:" + history_text if history_text else ""}

사용자 질문: {question}

답변 규칙:
- 한국어로 답변
- 다이제스트에 있는 정보만 사용 (추측 금지)
- 구체적 기사를 언급할 때 제목과 출처를 포함
- 요청에 맞게 요약, 비교, 추천 등 다양한 형태로 답변
- 다이제스트에 없는 정보를 물으면 "해당 정보는 오늘 다이제스트에 포함되지 않았습니다"라고 안내"""

        try:
            response = self.client._client.models.generate_content(
                model=self.client.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.5),
            )
            answer = response.text.strip()

            self.history.append({"role": "user", "content": question})
            self.history.append({"role": "assistant", "content": answer})

            logger.info("Q&A 응답 생성: '%s' → %d자", question[:50], len(answer))
            return answer
        except Exception as e:
            logger.error("Q&A 응답 실패: %s", e)
            return f"응답 생성 중 오류가 발생했습니다: {e}"

    def _load_context(self, target_date: str) -> Optional[dict]:
        """특정 날짜의 Digest JSON을 로드한다."""
        json_path = self.digest_dir / f"{target_date}.json"
        if not json_path.exists():
            for days_back in range(1, 4):
                d = (
                    date.fromisoformat(target_date) - timedelta(days=days_back)
                ).isoformat()
                alt_path = self.digest_dir / f"{d}.json"
                if alt_path.exists():
                    json_path = alt_path
                    break
            else:
                return None

        try:
            return json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error("Digest JSON 로드 실패: %s", e)
            return None

    def _format_context(self, data: dict) -> str:
        """Digest 데이터를 LLM 컨텍스트 문자열로 변환한다."""
        lines = []

        # Big Picture
        bp = data.get("big_picture")
        if bp:
            lines.append(f"[Big Picture] {bp.get('one_liner', '')}")
            for t in bp.get("themes", []):
                lines.append(
                    f"  테마: {t.get('title', '')} — {t.get('description', '')}"
                )

        # 기사 목록
        articles = data.get("articles", [])[: self.max_context_articles]
        for i, a in enumerate(articles, 1):
            impact = a.get("impact_level", "")
            lines.append(
                f"\n[기사 {i}] {a.get('title', '')} ({a.get('source', '')})"
            )
            lines.append(f"  임팩트: {impact}")
            lines.append(f"  요약: {a.get('summary', '')[:200]}")
            if a.get("key_points"):
                for kp in a["key_points"][:3]:
                    lines.append(f"  - {kp}")
            if a.get("deep_dive"):
                dd = a["deep_dive"]
                lines.append(
                    f"  [Deep Dive] {dd.get('practical_impact', '')[:150]}"
                )

        # 트렌드
        trend = data.get("trend")
        if trend:
            lines.append(f"\n[트렌드] {trend.get('summary', '')}")
            lines.append(f"  급상승: {', '.join(trend.get('rising', []))}")

        return "\n".join(lines)

    def clear_history(self) -> None:
        """대화 이력을 초기화한다."""
        self.history.clear()
        logger.info("Q&A 대화 이력 초기화")
