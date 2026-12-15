# 원문 사양과 이 구현의 대조표

원문 (2026-12-15 직접 확인):

- [A] OpenAI API 문서, Persistent reasoning: https://developers.openai.com/api/docs/guides/persistent-reasoning
- [B] OpenAI API 문서, Using GPT-6.3 (Prompting best practices): https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra
- [C] ChatGPT/Codex 문서, Long-running work: https://learn.chatgpt.com/docs/long-running-work
- [D] OpenAI 발표, Introducing GPT-6.3 Astra: https://openai.com/index/introducing-gpt-6-3-astra/

표기: ✅ 원문대로 구현 · 🔁 Claude Code에 맞게 바꾼 대응 · ➕ 원문에 없는 이 구현의 추가 · ❌ 재현 불가

## 1. 동작

| 원문 | 구현 | |
|---|---|---|
| "more time to work on a single task than it would typically spend, even at max" [A][D] | 완료 선언 전 종료를 Stop 훅이 막음 | 🔁 |
| "question its assumptions and use what it learns from each attempt to improve the next" [A][D] | 턴 규칙, 시도 로그, 같은 실패 반복 시 가정 재검토 지시 | 🔁 |
| "When Codex sees an opportunity to improve its work, it can continue iterating without waiting for another prompt" [C] | 검증 통과 후에도 개선 여지가 있으면 계속 허용 | ✅ |
| "lets the model manage its time across repeated attempts ... and verify the fix before the deadline" [A] | 모델이 `clock`으로 스스로 시간 관리 (외부 정리 신호 없음) | ✅ |
| "especially useful for tasks where the model can evaluate its own progress" [A] | `--verify` 선택, 없으면 모델 자체 평가 후 `complete` | ✅ |
| 반복 실패 판정: 같은 검증 출력 2회 | 원문에 기준 없음 | ➕ |

## 2. 켜기와 명령

| 원문 | 구현 | |
|---|---|---|
| 기본 꺼짐, 설정에서 켜면 ∞ 버튼 생김 [C] | `on` / `off` 토글 | 🔁 |
| "/persistent and /goal both turn on Persistent mode" [C] | 트리거 `/persistent`, `/goal`, `goal` 명령 | ✅ |
| "The goal text becomes both the first prompt and the completion criteria" [C] | `goal "<요청>"` = 목표이자 완료 기준 | ✅ |
| Outcome / Constraints / Verification [C] | SKILL.md의 목표 작성 지침 | ✅ |
| "Reasoning effort is fixed while Persistent mode is active" [C], effort와 동시 사용 불가 [A] | 해당 없음 (Claude Code에 추론 강도 설정이 별도로 있음) | ❌ |

## 3. 마감과 시계

| 원문 [A] | 구현 | |
|---|---|---|
| `deadline: "24h"`, 유일한 값 | 기본 24h (`--window`로 더 짧게도 가능) | ✅ / ➕ |
| `reasoning_deadline` 항목에 UTC 마감 | 로그와 `clock`에 UTC 마감과 이유 표시 | ✅ |
| hosted `clock` 도구 | `persist.py clock` | 🔁 |
| `current_time_reminder` 항목 | PostToolUse 훅으로 15분마다 시각 주입 (주기는 원문에 없음) | 🔁 / ➕ |
| 켜면 `activated`로 24h 시작 | `goal` 실행 시 `activated` | ✅ |
| 최종 답변 뒤 사용자의 새 턴 → `turn_start`로 24h 갱신 | UserPromptSubmit 훅 | ✅ |
| `configuration_update` → `updated`로 24h 갱신 | `renew` | ✅ |
| 작업 중 도구 결과나 지시 추가 → 마감 유지 | 작업 중 사용자 메시지는 steering으로 처리, 마감 유지 | ✅ |
| compaction 후 `activated`, 같은 마감, 새 24h 아님 | SessionStart(compact/resume) 훅이 같은 마감으로 재주입 | ✅ |
| 큐 대기와 도구 대기 시간도 마감에 포함 | 벽시계 기준이라 자동으로 포함 | ✅ |
| 시간이 다 되면 `incomplete`, `reasoning_deadline_exceeded`. 진행 중인 단계는 마감 후 끝낼 수 있음 | 마감 후 다음 종료 시점에 허용, 상태 `incomplete` | ✅ |

## 4. 대기와 조정

| 원문 [C] | 구현 | |
|---|---|---|
| 새 입력을 기다리는 동안 작업을 열어 둠. "what to check, what to do when something changes, and when to stop" | `rest --check --every --timeout` | 🔁 |
| Resting: 검사 사이에 토큰을 쓰지 않고 스스로 재개 | 백그라운드 명령이 끝나면 Claude Code가 에이전트를 다시 깨움 | 🔁 |
| 작업 중 조정을 반영하고 같은 턴에서 남은 작업으로 복귀 | steering 컨텍스트 주입 | ✅ |

## 5. 프롬프트 [B]

Task completion, Progress updates(약 60초), Independent judgment 발췌를 SKILL.md에 원문 그대로 넣음. ✅
"blocker가 일부에만 영향을 주면 나머지를 끝내고 설명", "다른 결과로 바꾸기 전 사용자 확인". ✅

## 6. 안전 [C][D][A]

| 원문 | 구현 | |
|---|---|---|
| "Your usual permissions and approvals still apply" [C] | Claude Code 권한 체계 그대로 | ✅ |
| 시스템 카드: 경고를 지나 계속하거나 요청 범위를 넘는 경향 증가 [D] | 그러지 말라고 명시, `pause`로 멈춤 | ➕ (원본보다 보수적) |
| 외부 변경 작업은 실행 전에 durable storage에 기록, 복구 시 결과 확인 [A] | `log`로 기록하는 지침 | 🔁 |
| 도구를 쓰지 않고 종료만 3번 반복하면 멈춤 | 원문에 없음. 비용 폭주 방지용 | ➕ |
| `--max-attempts` (기본 꺼짐) | 원문에 없음 | ➕ |

## 7. 재현할 수 없는 것

- **모델 내부 추론 시간 확장.** Astra는 한 요청 안에서 추론 자체를 더 오래 한다. Claude Code 스킬은 모델의 추론 예산을 바꿀 수 없다.
  그래서 이 구현은 "종료를 막고 다시 시도"하는 바깥 반복으로 같은 행동을 만든다. [D]의 성능 향상 수치(78.5% 대 67.3% 등)가 그대로 재현된다는 보장은 없다.
- **Responses API 전용 기능.** background 모드, WebSocket `response.steer`, 암호화된 reasoning 재생, Conversations API 미지원 같은 제약은 API 계층 이야기라 해당 없음.
- **Codex UI.** ∞ 버튼, Resting 표시, 진행 행(progress row).
