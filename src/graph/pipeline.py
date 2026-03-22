"""LangGraph StateGraph 파이프라인 구성.

조건부 라우팅:
  - 수집 후 기사 없으면 → 조기 종료
  - 필터 후 기사 없으면 → 조기 종료
  - QG 실패 시 → 재요약 피드백 루프 (최대 1회)
  - 🔴 기사 유무에 따라 → Deep Dive 실행/스킵
  - 분석 Agent들 → 병렬 fan-out / fan-in

그래프 구조:
  collect → filter → personalize → synthesis(병렬) + summarize(병렬)
  → quality_gate → (재시도?) → deep_dive/verification/analyst(조건부)
  → publish
"""
import logging
import time

from langgraph.graph import END, StateGraph

from src.graph.state import DigestState
from src.graph.nodes import (
    collect_node,
    delta_node,
    filter_node,
    personalize_node,
    synthesis_node,
    summarize_node,
    quality_gate_node,
    deep_dive_node,
    verification_node,
    analyst_node,
    publish_node,
    should_continue_after_collect,
    should_continue_after_filter,
    should_retry_qg,
)

logger = logging.getLogger(__name__)


def build_pipeline() -> StateGraph:
    """LangGraph 파이프라인을 구성하여 반환한다."""

    graph = StateGraph(DigestState)

    # ── 노드 등록 ────────────────────────────────────────────────────────────
    graph.add_node("collect", collect_node)
    graph.add_node("filter", filter_node)
    graph.add_node("personalize", personalize_node)
    graph.add_node("delta", delta_node)
    graph.add_node("synthesis", synthesis_node)
    graph.add_node("summarize", summarize_node)
    graph.add_node("quality_gate", quality_gate_node)
    graph.add_node("deep_dive", deep_dive_node)
    graph.add_node("verification", verification_node)
    graph.add_node("analyst", analyst_node)
    graph.add_node("publish", publish_node)

    # ── 엣지 연결 ────────────────────────────────────────────────────────────

    # 시작: collect
    graph.set_entry_point("collect")

    # collect → 조건부: 기사 있으면 filter, 없으면 END
    graph.add_conditional_edges(
        "collect",
        should_continue_after_collect,
        {"filter": "filter", "end": END},
    )

    # filter → 조건부: 기사 있으면 personalize, 없으면 END
    graph.add_conditional_edges(
        "filter",
        should_continue_after_filter,
        {"continue": "personalize", "end": END},
    )

    # personalize → delta + synthesis (병렬)
    # delta는 filtered 기사만 필요하므로 synthesis와 동시에 실행
    graph.add_edge("personalize", "delta")
    graph.add_edge("personalize", "synthesis")
    graph.add_edge("delta", "summarize")
    graph.add_edge("synthesis", "summarize")

    # summarize → quality_gate
    graph.add_edge("summarize", "quality_gate")

    # quality_gate → 조건부: 재시도 or 분석 진행
    graph.add_conditional_edges(
        "quality_gate",
        should_retry_qg,
        {
            "retry_summarize": "summarize",   # 피드백 루프!
            "continue": "deep_dive",
        },
    )

    # 분석 노드들: 순차 체인 (deep_dive → verification → analyst → publish)
    # deep_dive는 내부에서 🔴 기사 없으면 스킵
    graph.add_edge("deep_dive", "verification")
    graph.add_edge("verification", "analyst")
    graph.add_edge("analyst", "publish")

    # publish → END
    graph.add_edge("publish", END)

    return graph


def run_pipeline(config: dict) -> dict:
    """파이프라인을 빌드하고 실행한다."""
    pipeline_start = time.perf_counter()

    graph = build_pipeline()
    app = graph.compile()

    initial_state: DigestState = {
        "config": config,
        "raw_articles": [],
        "meta": {},
        "filtered": [],
        "rejected": [],
        "synthesis": None,
        "trend": None,
        "delta": None,
        "summarized": [],
        "qg_retry_count": 0,
        "qg_failed_indices": [],
        "deep_dive_done": False,
        "verification_done": False,
        "analyst_done": False,
        "output_path": "",
        "today": "",
    }

    logger.info("═══ LangGraph 파이프라인 시작 ═══")
    final_state = app.invoke(initial_state)

    elapsed = time.perf_counter() - pipeline_start
    logger.info(
        "═══ LangGraph 파이프라인 완료 ═══\n"
        "  출력: %s\n"
        "  기사: %d개\n"
        "  소요: %.1f초",
        final_state.get("output_path", "없음"),
        len(final_state.get("summarized", [])),
        elapsed,
    )
    return final_state
