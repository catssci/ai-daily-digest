"""LangGraph 파이프라인 공유 상태 정의."""
from typing import List, Optional, TypedDict


class DigestState(TypedDict, total=False):
    """파이프라인 전체에서 공유되는 상태."""

    # 설정
    config: dict

    # 수집 결과
    raw_articles: List[dict]         # 수집된 전체 기사 (Article dict)
    meta: dict                       # 수집 메타데이터

    # 필터링 결과
    filtered: List[dict]             # 필터 통과 기사
    rejected: List[dict]             # 필터 탈락 기사

    # Phase 1: Big Picture + 트렌드 + Delta
    synthesis: Optional[dict]        # SynthesisReport dict
    trend: Optional[dict]            # TrendReport dict
    delta: Optional[dict]            # DeltaReport dict

    # 요약 결과
    summarized: List[dict]           # 요약 완료 기사

    # 품질 검증
    qg_retry_count: int              # QG 재시도 횟수
    qg_failed_indices: List[int]     # QG 실패 기사 인덱스

    # 분석 결과
    deep_dive_done: bool
    verification_done: bool
    analyst_done: bool

    # 발행 결과
    output_path: str
    today: str
