"""AI Daily Digest Q&A CLI.

사용법:
    python qa_cli.py                    # 오늘 날짜로 Q&A
    python qa_cli.py 2026-03-19         # 특정 날짜로 Q&A
"""
import sys

from src.config import get_config
from src.agents.qa_agent import QAAgent
from src.logging_setup import setup_logging


def main() -> None:
    setup_logging()
    config = get_config()

    # Q&A 강제 활성화
    if "qa" not in config:
        config["qa"] = {}
    config["qa"]["enabled"] = True

    agent = QAAgent(config)
    target_date = sys.argv[1] if len(sys.argv) > 1 else None

    date_label = target_date or "오늘"
    print(f"\n🤖 AI Daily Digest Q&A ({date_label})")
    print("질문을 입력하세요. 'q' 또는 'exit'로 종료.\n")

    while True:
        try:
            question = input("💬 > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n종료합니다.")
            break

        if not question:
            continue
        if question.lower() in ("q", "exit", "quit", "종료"):
            print("종료합니다.")
            break
        if question.lower() == "clear":
            agent.clear_history()
            print("대화 이력 초기화됨.\n")
            continue

        answer = agent.ask(question, target_date=target_date)
        print(f"\n{answer}\n")


if __name__ == "__main__":
    main()
