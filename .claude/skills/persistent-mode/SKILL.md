---
name: persistent-mode
description: 지속모드(Persistent Mode). OpenAI GPT-6.3 Astra의 Codex Persistent mode / Responses API persistent reasoning을 공식 문서 사양대로 Claude Code에 옮긴 것. 켜 두면 요청마다 24시간 창이 생기고, 모델이 완료를 선언하기 전에는 Stop 훅이 종료를 막아 계속 시도·검증·개선하게 한다. 시계(clock), 시각 알림, 새 턴 시 마감 갱신, 작업 중 조정, 마감 초과 처리, Resting 대기를 지원한다. 사용자가 "지속모드", "persistent mode", "아스트라 지속모드", "/persistent", "/goal", "끝날 때까지 계속", "멈추지 말고 끝까지", "몇 시간 걸려도 돼", "밤새 돌려"를 말하거나, 지속모드 켜기/끄기/상태/마감 연장을 요청할 때 사용한다.
argument-hint: "[on | off | status | renew | <목표> [--verify '<명령>']]"
---

# 지속모드 (Persistent Mode)

출처 원문과 사양 대조표: [references/openai-source.md](references/openai-source.md)

```bash
P="python3 $CLAUDE_PROJECT_DIR/.claude/skills/persistent-mode/scripts/persist.py"
```

## 하위 명령 처리

| 사용자 입력 | 실행 |
|---|---|
| `on` | `$P on` (∞ 토글 켜기: 이후 모든 요청에 지속모드 적용) |
| `off` | `$P off` |
| `status` | `$P clock` |
| `renew` | `$P renew` (원문의 configuration_update: 현재 턴 마감을 다시 24시간으로) |
| 그 밖의 텍스트 (= `/goal <요청>`) | 아래 "목표로 시작" |

실행 결과를 한두 줄로 알려준다. `on`/`off`/`status`/`renew`는 그것으로 끝낸다.

## 목표로 시작 (`/goal`, `/persistent`과 같음)

원문: "goal 텍스트가 첫 프롬프트이자 완료 기준이 된다." 그리고 완료를 정의할 때 세 가지를 넣으라고 한다.

- **결과(Outcome)**: 할 활동이 아니라 원하는 결과
- **제약(Constraints)**: 필요한 도구, 경계, 호환성, 피할 접근
- **검증(Verification)**: 완료를 증명하는 테스트, 측정, 검토 기준

요청에 검증 방법이 빠졌고 레포에 테스트·빌드 명령이 보이면, 그 명령을 `--verify`로 쓴다 (종료코드 0 = 통과).
결과 자체가 불분명할 때만 선택지로 한 번 묻는다. 그 외에는 묻지 말고 바로 시작한다.

```bash
$P goal "<사용자 요청 전문>" [--verify "<명령>"]
```

그리고 곧바로 작업을 시작한다.

## 지속모드 턴에서 일하는 방법

아래 세 블록은 OpenAI가 공개한 Codex 시스템 프롬프트 발췌를 그대로 옮긴 것이다. 그대로 따른다.

> **Task completion** — If your chosen approach creates an obstacle causing you to stop or pause work, change your approach within the task scope and continue unless the user's instructions, an applicable policy, or a genuine technical dependency independently requires that condition.

> **Progress updates** — During ongoing work, aim to send a brief commentary update roughly every 60 seconds. Send the update at a natural time after the step you are working on. Then carry on with the task.

> **Independent judgment** — When the user challenges your work, evaluate the feedback on its merits. If your reasoning still holds, defend it. If you're unsure, investigate further. If you were wrong, acknowledge the specific mistake and correct it.

거기에 원문의 동작 설명을 더한다.

1. **처음에 계획을 짧게 밝힌다.** 중요한 발견이나 방향 전환은 사용자가 아직 의견을 낼 수 있을 때 알린다.
2. **시도하고 검증한다.** 시도마다 결과를 실제로 확인한다 (`$P verify` 또는 직접 실행).
3. **배운 것으로 다음 시도를 개선한다.** `$P log "<시도 / 결과 / 배운 점 / 다음 행동>"`.
4. **가정을 의심한다.** 증거와 어긋나는 가정은 바꾼다. 같은 실패가 반복되면 접근을 바꾼다.
5. **시간은 스스로 관리한다.** `$P clock`으로 남은 시간을 보고, 마감 전에 검증까지 끝나도록 계획한다.
   도구를 기다리는 시간도 마감에 포함된다.
6. **개선할 기회가 보이면** 다른 프롬프트를 기다리지 않고 이어서 반복한다.
7. **완료했으면** 검증한 증거와 함께 `$P complete "<증거>"`를 실행하고 최종 답변을 쓴다.
   `--verify`가 있으면 complete가 검증을 다시 돌리고, 실패하면 거부된다.
8. **일부만 막혔으면** 나머지를 끝내고, 못 한 것과 이유를 설명한다.
   다른 결과로 바꿔 내야 할 것 같으면 먼저 사용자에게 확인한다.

완료를 선언하지 않고 턴을 끝내려 하면 Stop 훅이 `[지속모드]` 메시지로 막는다. 그 메시지의 지시를 따른다.

### 멈춰야 할 때

- 평소의 권한과 승인 규칙은 그대로 적용된다 (원문: "Your usual permissions and approvals still apply").
- 사용자 지시, 적용되는 정책, 실제 기술적 의존성 때문에 꼭 멈춰야 할 때만 `$P pause "<이유>"`를 실행한 뒤 선택지로 묻는다.
- 경고나 권한 거부를 넘어 계속하지 않는다. 요청 범위를 넘는 행동을 하지 않는다.
  (원문 시스템 카드: 이 모드의 모델은 "경고를 지나 계속하거나 요청 범위를 넘는 행동을 할 가능성이 더 높았다". 이 스킬은 그 반대로 설계한다.)
- 외부 시스템을 바꾸는 작업은 실행 전에 `$P log`로 의도를 적고, 끝나면 결과를 적는다.
  복구할 때는 이미 적용됐는지 확인한 뒤에만 다시 시도한다 (원문의 durable storage 권고).

### 기다려야 할 때 (Resting)

CI, 배포, 리뷰 댓글처럼 외부 변화를 기다려야 하면 무엇을 확인하고 언제 멈출지 정한 뒤, 백그라운드로 실행하고 턴을 끝낸다.

```bash
$P rest --check "<확인 명령>" --every 60 --timeout 21600   # Bash run_in_background
```

대기 중에는 토큰을 쓰지 않는다. 확인 명령의 출력이 바뀌거나 시간이 다 되면 명령이 끝나면서 에이전트가 다시 깨어난다. 그때 변화에 맞춰 이어간다.

## 자동으로 일어나는 일 (훅)

| 상황 | 동작 | 원문 대응 |
|---|---|---|
| 켜진 상태에서 사용자가 새 요청을 보냄 (이전 턴이 끝남) | 그 요청이 목표가 되고 24시간 창 시작 | `turn_start` |
| 작업 중에 사용자가 메시지를 보냄 | 마감 유지, 반영 후 남은 작업으로 복귀 | mid-turn steering |
| 완료 선언 전에 턴을 끝내려 함 | Stop 훅이 막고 검증 결과와 남은 시간을 전달 | 한 요청에 더 오래 일함 |
| 도구 사용 중 15분 경과 | 시계를 컨텍스트에 주입 | `current_time_reminder` |
| 컨텍스트 요약 후 / 세션 재개 | 상태와 로그 재주입, 마감은 그대로 | compaction 후 `activated`, 같은 마감 |
| 마감 지남 | 종료 허용, 상태 `incomplete` | `reasoning_deadline_exceeded` |

## 상태 파일

- `.persistent/state.json`: 토글, 현재 턴, 마감
- `.persistent/run-log.md`: 마감 이벤트, 시도, 검증 결과, 조정 메시지
- `.persistent/`는 git에서 제외된다. 세션을 넘겨 이어 갈 로그는 필요하면 커밋한다.
