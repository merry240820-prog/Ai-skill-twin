# AI 팀: Claude 팀장 + GPT · Antigravity 팀원

```
            사용자 목표
                 │
         ┌───────▼────────┐
         │ Claude (팀장)  │  계획 · 배정 · 리뷰 · 최종 통합
         └──┬──────────┬──┘
   API 호출 │          │ 작업 지시서 파일 (tasks/inbox)
     ┌──────▼───┐  ┌───▼────────────┐
     │   GPT    │  │  Antigravity   │
     │ 초안·문서 │  │ 코드 구현·실행  │
     │ 리서치    │  │ 브라우저 검증    │
     └──────────┘  └────────────────┘
        결과 → Claude 리뷰 (approve / revise, 최대 2회 수정)
```

## 역할 분담 원칙
| 팀원 | 맡기는 일 | 연결 방식 |
|---|---|---|
| Claude | 문제 분해, 완료 기준 정의, 품질 리뷰, 통합 | Anthropic API |
| GPT | 아이디어·카피·문서 초안, 요약, 대안 비교 | OpenAI API (자동) |
| Antigravity | 실제 코드 작성/실행/테스트, UI 확인 | 파일 핸드오프 (공개 API가 없어 IDE 에이전트가 inbox를 처리) |

## 시작하기
```bash
cd team
pip install anthropic openai
export ANTHROPIC_API_KEY=...   # 팀장
export OPENAI_API_KEY=...      # GPT 팀원
python orchestrator.py "토익스피킹 앱에 Q11 의견 문항 연습 모드 추가"
```
1. Claude가 작업을 쪼개 `runs/<시각>/state.json`에 저장합니다.
2. GPT 작업은 바로 실행되고 Claude가 리뷰합니다.
3. Antigravity 작업은 `tasks/inbox/t*.md`로 발행됩니다. Antigravity에서 이 저장소를 열고
   “`AGENTS.md` 지침대로 team/tasks/inbox 작업을 처리해줘”라고 지시하세요.
4. 결과(`tasks/done/*.result.md`)가 생기면 `python orchestrator.py --resume runs/<시각>` 실행.
   Claude가 리뷰 후 필요하면 수정 지시서를 다시 발행합니다.
5. 모두 통과하면 `runs/<시각>/report.md`에 최종 보고서가 생성됩니다.

## 설정 (환경변수)
- `LEAD_MODEL` (기본 `claude-opus-5-5`), `GPT_MODEL` (기본 `gpt-5`), `MAX_REVISIONS` (기본 2)
- 역할 프롬프트는 `roles/*.md`를 수정해 팀 성격을 바꿀 수 있습니다.

## 효과를 높이는 팁
- 목표에 “완료 기준”을 직접 적어주면 계획 품질이 올라갑니다.
- 코드는 Antigravity, 글은 GPT에게 — 팀장 프롬프트에 이미 반영되어 있습니다.
- Claude Code를 팀장으로 직접 쓰고 싶다면 이 README와 `roles/lead_claude.md`를 컨텍스트로 주면 같은 방식으로 지휘합니다.
