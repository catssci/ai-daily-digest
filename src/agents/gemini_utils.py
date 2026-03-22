import json
import logging
import os
import re
import time

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)


class GeminiClient:
    """google-genai SDK를 통해 Gemini 모델을 호출하는 클라이언트.

    model_override가 주어지면 config의 기본 모델 대신 해당 모델을 사용한다.
    이를 통해 Agent별로 최적의 모델을 선택할 수 있다.

    인증 방식 자동 선택 (우선순위):
    1. GOOGLE_CLOUD_PROJECT 환경변수 존재 → Vertex AI (gcloud ADC 필요)
    2. GEMINI_API_KEY 환경변수 존재 → API Key 방식
    둘 다 없으면 ValueError 발생.
    """

    _shared_client = None  # genai.Client 싱글턴 (인증 1회만)
    _metrics: dict = {}  # {model_name: {calls, total_tokens, prompt_tokens, completion_tokens, total_time_sec}}

    def __init__(self, config: dict, model_override: str | None = None) -> None:
        if GeminiClient._shared_client is None:
            project = os.environ.get("GOOGLE_CLOUD_PROJECT")
            api_key = os.environ.get("GEMINI_API_KEY")

            if project:
                location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
                GeminiClient._shared_client = genai.Client(
                    vertexai=True, project=project, location=location,
                )
                logger.info("Gemini 인증: Vertex AI (project=%s, location=%s)", project, location)
            elif api_key:
                GeminiClient._shared_client = genai.Client(api_key=api_key)
                logger.info("Gemini 인증: API Key")
            else:
                raise ValueError(
                    "Gemini 인증 정보가 없습니다. "
                    "GOOGLE_CLOUD_PROJECT 또는 GEMINI_API_KEY 환경변수를 설정하세요."
                )

        self._client = GeminiClient._shared_client

        gemini_config = config.get("gemini", {})
        self.model_name: str = model_override or gemini_config.get("model", "gemini-2.5-flash")
        self.temperature: float = gemini_config.get("temperature", 0.3)
        self.max_retries: int = gemini_config.get("max_retries", 3)
        self.retry_delay: float = gemini_config.get("retry_delay", 2.0)

        logger.debug("GeminiClient 초기화: model=%s", self.model_name)

    def generate_json(self, prompt: str, required_keys: list[str] | None = None) -> dict:
        """프롬프트를 보내고 JSON dict로 파싱하여 반환한다.

        required_keys가 주어지면 응답에 해당 키가 모두 있는지 검증한다.
        누락 시 재시도하고, 모두 실패하면 마지막 응답을 그대로 반환한다.
        (RuntimeError는 JSON 파싱 자체가 불가능할 때만 발생한다.)
        """
        for attempt in range(1, self.max_retries + 1):
            try:
                t_start = time.time()
                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=self.temperature),
                )
                elapsed = time.time() - t_start

                usage = response.usage_metadata
                prompt_tokens = getattr(usage, "prompt_token_count", 0) or 0
                completion_tokens = getattr(usage, "candidates_token_count", 0) or 0
                total_tokens = getattr(usage, "total_token_count", 0) or (prompt_tokens + completion_tokens)

                m = GeminiClient._metrics.setdefault(
                    self.model_name,
                    {"calls": 0, "total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_time_sec": 0.0},
                )
                m["calls"] += 1
                m["total_tokens"] += total_tokens
                m["prompt_tokens"] += prompt_tokens
                m["completion_tokens"] += completion_tokens
                m["total_time_sec"] += elapsed

                cleaned = self._clean_response(response.text)
                parsed = json.loads(cleaned)
                if required_keys:
                    missing = [k for k in required_keys if k not in parsed]
                    if missing:
                        logger.warning(
                            "Gemini 응답에 필수 키 누락 (시도 %d/%d): %s",
                            attempt, self.max_retries, missing,
                        )
                        if attempt < self.max_retries:
                            time.sleep(self.retry_delay)
                            continue
                return parsed
            except Exception as e:
                logger.warning(
                    "Gemini API 호출 실패 (시도 %d/%d): %s",
                    attempt, self.max_retries, e,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)
        raise RuntimeError(f"Gemini API 호출이 {self.max_retries}회 모두 실패했습니다.")

    @classmethod
    def get_metrics(cls) -> dict:
        """현재까지 누적된 모델별 호출 통계를 반환한다."""
        return dict(cls._metrics)

    @classmethod
    def log_metrics(cls) -> None:
        """모델별 호출 통계를 로그에 요약 출력한다."""
        if not cls._metrics:
            logger.info("Gemini 메트릭: 기록 없음")
            return
        logger.info("=== Gemini 호출 통계 ===")
        for model, m in cls._metrics.items():
            avg_time = m["total_time_sec"] / m["calls"] if m["calls"] else 0.0
            logger.info(
                "  [%s] calls=%d  tokens(total/prompt/completion)=%d/%d/%d  time=%.1fs (avg %.2fs/call)",
                model,
                m["calls"],
                m["total_tokens"],
                m["prompt_tokens"],
                m["completion_tokens"],
                m["total_time_sec"],
                avg_time,
            )

    @classmethod
    def reset_metrics(cls) -> None:
        """누적 통계를 초기화한다."""
        cls._metrics.clear()

    def _clean_response(self, text: str) -> str:
        """마크다운 코드블록을 제거하고 순수 JSON 텍스트를 반환한다."""
        pattern = r"```(?:json)?\s*(.*?)\s*```"
        match = re.search(pattern, text, re.DOTALL)
        if match:
            return match.group(1).strip()
        return text.strip()
