"""기존 마크다운 digest 파일을 JSON 정본으로 변환하는 마이그레이션 스크립트.

Usage:
    python scripts/migrate_md_to_json.py
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

DIGEST_DIR = Path(__file__).resolve().parent.parent / "digests"


def parse_article(block: str, index: int) -> dict:
    """마크다운 기사 블록 하나를 dict로 파싱한다."""
    lines = block.strip().split("\n")
    article = {
        "title": "",
        "source": "",
        "link": "",
        "published": "",
        "summary": "",
        "relevance": 0.0,
        "priority": "medium",
        "impact_level": "",
        "impact_class": "green",
        "action": "",
        "significance": "",
        "key_points": [],
        "relevance_reason": "",
        "score": 0,
    }

    # 제목: ### 1. Title 또는 ## 1. Title
    for line in lines:
        m = re.match(r"^#{2,3}\s+\d+\.\s+(.+)", line)
        if m:
            article["title"] = m.group(1).strip()
            break

    # 메타: **출처**: X | **관련도**: Y | **우선순위**: Z | **발행**: W
    for line in lines:
        m = re.search(
            r"\*\*출처\*\*:\s*(.+?)\s*\|\s*\*\*관련도\*\*:\s*(.+?)\s*\|\s*\*\*우선순위\*\*:\s*(.+?)\s*\|\s*\*\*발행\*\*:\s*(.+)",
            line,
        )
        if m:
            article["source"] = m.group(1).strip()
            try:
                article["relevance"] = float(m.group(2).strip())
            except ValueError:
                pass
            article["priority"] = m.group(3).strip()
            # 발행일: MM/DD HH:MM → 올해 기준 ISO
            pub_str = m.group(4).strip()
            try:
                pub_dt = datetime.strptime(pub_str, "%m/%d %H:%M")
                # 날짜에 연도 정보 없음 — 파일명에서 유추
                article["published"] = pub_str
            except ValueError:
                article["published"] = pub_str
            break

    # 원문 링크
    for line in lines:
        m = re.search(r"\[원문 링크\]\((.+?)\)", line)
        if m:
            article["link"] = m.group(1)
            break

    # 시사점
    for line in lines:
        if line.startswith("> 💡 **시사점**:"):
            article["significance"] = line.replace("> 💡 **시사점**:", "").strip()
            break

    # 핵심 포인트
    in_key_points = False
    for line in lines:
        if line.strip() == "**핵심 포인트:**":
            in_key_points = True
            continue
        if in_key_points:
            if line.startswith("- "):
                article["key_points"].append(line[2:].strip())
            elif line.strip() == "" and article["key_points"]:
                break

    # 요약: 메타 라인 다음 빈 줄 다음의 텍스트
    meta_idx = None
    for i, line in enumerate(lines):
        if "**출처**:" in line:
            meta_idx = i
            break
    if meta_idx is not None:
        summary_lines = []
        for line in lines[meta_idx + 1 :]:
            line = line.strip()
            if not line:
                if summary_lines:
                    break
                continue
            if line.startswith(">") or line.startswith("**핵심") or line.startswith("[원문"):
                break
            summary_lines.append(line)
        article["summary"] = " ".join(summary_lines)

    # impact_class
    il = article["impact_level"]
    if "🔴" in il:
        article["impact_class"] = "red"
    elif "🟡" in il:
        article["impact_class"] = "yellow"
    else:
        article["impact_class"] = "green"

    return article


def parse_meta(text: str) -> dict:
    """수집 메타데이터 테이블을 dict로 파싱한다."""
    meta = {}
    # | 항목 | 값 | 형식의 테이블
    for line in text.split("\n"):
        m = re.match(r"\|\s*(.+?)\s*\|\s*(.+?)\s*\|", line)
        if not m:
            continue
        key, val = m.group(1).strip(), m.group(2).strip()
        if key in ("항목", "---"):
            continue

        if "RSS 수집" in key:
            rm = re.search(r"(\d+)개\s*\((\d+)개 소스\)", val)
            if rm:
                meta["rss_count"] = int(rm.group(1))
                meta["rss_sources"] = int(rm.group(2))
        elif "HN 수집" in key:
            rm = re.search(r"(\d+)", val)
            if rm:
                meta["hn_count"] = int(rm.group(1))
        elif "arXiv 수집" in key:
            rm = re.search(r"(\d+)", val)
            if rm:
                meta["arxiv_count"] = int(rm.group(1))
        elif "중복 제거" in key:
            rm = re.search(r"(\d+)", val)
            if rm:
                meta["seen_removed"] = int(rm.group(1))
        elif "관련성 필터" in key:
            rm = re.search(r"(\d+)개\s*/\s*(\d+)", val)
            if rm:
                meta["total_collected"] = int(rm.group(2))

    return meta


def migrate_file(md_path: Path) -> None:
    """단일 .md 파일을 .json으로 변환한다."""
    json_path = md_path.with_suffix(".json")
    if json_path.exists():
        print(f"  스킵 (이미 존재): {json_path.name}")
        return

    text = md_path.read_text(encoding="utf-8")
    date_str = md_path.stem  # e.g. "2026-03-08"

    # 기사 블록 분리: ### N. 또는 ## N. 패턴으로 split
    article_blocks = re.split(r"(?=^#{2,3}\s+\d+\.)", text, flags=re.MULTILINE)
    articles = []
    for i, block in enumerate(article_blocks):
        if re.match(r"^#{2,3}\s+\d+\.", block.strip()):
            articles.append(parse_article(block, i))

    # 발행일에 연도 정보 보강
    year = date_str[:4]
    for a in articles:
        pub = a.get("published", "")
        if re.match(r"\d{2}/\d{2} \d{2}:\d{2}", pub):
            try:
                dt = datetime.strptime(f"{year}/{pub}", "%Y/%m/%d %H:%M")
                a["published"] = dt.isoformat()
            except ValueError:
                pass

    meta = parse_meta(text)

    record = {
        "schema_version": 1,
        "date": date_str,
        "articles": articles,
        "meta": meta,
        "big_picture": None,
        "trend": None,
    }

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    print(f"  변환 완료: {md_path.name} → {json_path.name} ({len(articles)}개 기사)")


def main() -> None:
    md_files = sorted(DIGEST_DIR.glob("*.md"))
    if not md_files:
        print("변환할 .md 파일이 없습니다.")
        return

    print(f"마이그레이션 시작: {len(md_files)}개 파일")
    for md_path in md_files:
        migrate_file(md_path)
    print("마이그레이션 완료.")


if __name__ == "__main__":
    main()
