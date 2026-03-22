# AI Daily Digest

AI/LLM 기술 동향을 매일 자동 수집·요약하는 Python 파이프라인.
RSS, Hacker News, arXiv, Reddit에서 기사를 수집하고 Gemini API로 필터링·한국어 요약 후 마크다운 파일로 출력한다.

## 주요 기능

- **멀티소스 수집** — RSS 피드 30+개, Hacker News, arXiv (cs.AI/CL/LG/CV/IR/SE), Reddit
- **Gemini 기반 필터링** — 관련성 점수(0~1) 평가, 임계값 미만 기사 제거, 제목 유사도 기반 중복 제거
- **분석 Agent 파이프라인** — Big Picture 합성, 트렌드 감지, 딥다이브, 검증, 다관점 분석팀
- **한국어 요약** — 기사별 요약 + 핵심 포인트 + 임팩트 등급(🔴🟡🟢) + 액션 아이템
- **자동 실행** — macOS `pmset` 예약 기상 + cron으로 매일 오전 8시(KST) 무인 실행
- **로컬 뷰어** — 생성된 다이제스트를 브라우저에서 렌더링하는 `viewer.py` 포함

## 파이프라인 구조

```
수집 (RSS + HN + arXiv + Reddit)
    │
    ├─ SeenTracker          # cross-day 중복 URL 제거
    │
    ├─ FilterAgent          # Gemini 관련성 평가 → threshold 미만 제거 → 정렬
    │
    ├─ [병렬]
    │   ├─ SynthesisAgent   # 오늘 기사 전체 → Big Picture (1회 호출)
    │   └─ TrendAgent       # 최근 7일 digest → 트렌드 키워드 (1회 호출)
    │
    ├─ SummarizerAgent      # 기사별 한국어 요약 + 임팩트 평가
    │
    ├─ QualityGate          # 요약 일관성 검증, 실패 기사 재시도
    │
    ├─ [순차]
    │   ├─ DeepDiveAgent    # 🔴 기사 심층 분석 (최대 3건)
    │   ├─ VerificationAgent# 동일 사건 그룹 사실 대조
    │   └─ AnalystTeam      # tech / business / research 다관점 분석
    │
    └─ MarkdownPublisher    # digests/YYYY-MM-DD.md + .json 출력
```

**LangGraph StateGraph** 기반으로 오케스트레이션되며, 각 노드는 `src/graph/` 에 정의되어 있다.

## 디렉토리 구조

```
ai-daily-digest/
├── src/
│   ├── main.py                 # 진입점 (레거시 직접 실행 방식)
│   ├── config.py               # config.yaml + .env 로드
│   ├── graph/
│   │   ├── pipeline.py         # LangGraph StateGraph 정의
│   │   ├── nodes.py            # 각 파이프라인 노드 구현
│   │   └── state.py            # 파이프라인 상태 스키마
│   ├── collectors/
│   │   ├── rss_collector.py    # RSS/Atom 피드 수집
│   │   ├── hn_collector.py     # Hacker News Algolia API
│   │   ├── arxiv_collector.py  # arXiv API
│   │   ├── reddit_collector.py # Reddit JSON API
│   │   └── content_fetcher.py  # 기사 원문 fetch (요약 보완)
│   ├── agents/
│   │   ├── gemini_utils.py     # GeminiClient — API 호출, retry, JSON 파싱
│   │   ├── filter_agent.py     # 관련성 필터링 + 중복 제거
│   │   ├── summarizer_agent.py # 한국어 요약 + 임팩트 평가
│   │   ├── synthesis_agent.py  # Big Picture 합성
│   │   ├── trend_agent.py      # 트렌드 감지
│   │   ├── quality_gate.py     # 요약 품질 검증
│   │   ├── deep_dive_agent.py  # 심층 분석
│   │   ├── verification_agent.py # 사실 대조
│   │   ├── analyst_team.py     # 다관점 분석
│   │   ├── trend_memory.py     # 장기 트렌드 EMA 추적
│   │   ├── personalization.py  # 사용자 관심사 기반 재정렬
│   │   └── qa_agent.py         # 다이제스트 Q&A
│   ├── models/
│   │   ├── article.py          # Article 데이터 모델
│   │   ├── digest_record.py    # DigestRecord (JSON 저장용)
│   │   └── reports.py          # SynthesisReport, TrendReport 등
│   └── publishers/
│       ├── markdown_publisher.py # 마크다운 + JSON 렌더링
│       ├── seen_tracker.py       # 발행 URL 영속 추적
│       └── notifier.py           # Slack/Discord 웹훅 알림
├── digests/                    # 자동 생성 다이제스트 (수동 편집 금지)
├── config.yaml                 # 전체 설정 (피드 목록, 임계값, 모델 등)
├── viewer.py                   # 로컬 브라우저 뷰어
├── qa_cli.py                   # 대화형 Q&A CLI
└── .env.example                # 환경변수 템플릿
```

## 빠른 시작

```bash
# 1. 환경변수 설정
cp .env.example .env
# .env 에 GEMINI_API_KEY 값 입력

# 2. 패키지 설치
pip install -r requirements.txt

# 3. 실행
python -m src.main

# 4. 결과 확인 (브라우저)
python viewer.py
```

> **Python 3.11+** 필요. Gemini API 키는 [Google AI Studio](https://aistudio.google.com/app/apikey)에서 무료 발급 가능.

## 설정

모든 파라미터는 `config.yaml` 에서 관리한다. 주요 항목:

| 섹션 | 주요 설정 |
|------|-----------|
| `rss_feeds` | RSS 피드 목록 및 우선순위 (high/medium/low) |
| `hacker_news` | 키워드 필터, 최소 점수(`min_score`) |
| `arxiv` | 수집 카테고리 (cs.AI, cs.CL, cs.LG 등) |
| `filtering` | `relevance_threshold` (기본 0.6), `max_articles` (기본 25) |
| `gemini` | 모델명, Agent별 모델 오버라이드, `max_retries` |
| `phase1` | 합성·트렌드·딥다이브·검증·분석팀 활성화 여부 |
| `notifier` | Slack/Discord 웹훅 URL |

## 자동 실행 설정 (macOS)

```bash
# 매일 오전 7시 55분 자동 기상 (pmset)
sudo pmset repeat wakeorpoweron MTWRFSU 07:55:00

# cron 등록 (오전 8시 실행)
crontab -e
# 0 8 * * * cd /path/to/ai-daily-digest && python -m src.main >> logs/cron.log 2>&1
```

## 설계 결정

**왜 Gemini flash 모델인가**
기사당 반복 호출이 많아 비용 효율이 중요하다. 필터링은 `gemini-2.5-flash-lite`, 요약·합성은 `gemini-2.5-pro`로 역할별로 분리해 품질과 비용을 균형 조정한다. 모델은 `config.yaml`의 `gemini.models`에서 변경 가능.

**왜 relevance_threshold=0.6인가**
0.6 미만은 AI/LLM과 간접 관련 이하로, 노이즈를 효과적으로 제거한다. 0.8 이상으로 올리면 HN의 비학술적 AI 콘텐츠가 과도하게 제거된다.

**왜 LangGraph인가**
QualityGate 실패 시 재요약 루프, 조건부 노드 실행 등 복잡한 파이프라인 흐름을 선언적으로 표현하기 위해 도입했다. `src/graph/pipeline.py` 참고.

**에러 처리 전략**
모든 외부 의존성(RSS, HN, arXiv, Gemini)은 실패 시 해당 항목만 스킵하고 파이프라인을 계속한다. 수집·필터링 후 기사가 0건이면 빈 파일 생성 없이 종료.
