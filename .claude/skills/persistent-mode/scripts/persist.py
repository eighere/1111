#!/usr/bin/env python3
"""지속모드(Persistent Mode) 엔진 for Claude Code.

OpenAI GPT-6.3 Astra 지속 모드(Codex Persistent mode / Responses API persistent reasoning)의
공개 사양을 Claude Code 훅으로 옮긴 것. 대응표와 출처는 ../references/openai-source.md.

  토글(∞ 버튼, /persistent, /goal)      -> on / off / goal
  deadline "24h"                        -> 턴마다 24시간 창
  reasoning_deadline (activated)        -> 켜질 때 마감 설정
  reasoning_deadline (turn_start)       -> 최종 답변 뒤 사용자의 새 턴에서 24시간 갱신
  mid-turn steering                     -> 작업 중 사용자 메시지는 마감 유지
  configuration_update (updated)        -> renew
  compaction 후 activated, 같은 마감    -> SessionStart(compact|resume) 재주입, 마감 유지
  hosted clock / current_time_reminder  -> clock / PostToolUse 시각 알림
  "더 오래 일함, 매 시도로 다음 개선"   -> Stop 훅이 완료 선언 전 종료를 막음
  incomplete: reasoning_deadline_exceeded -> 마감 후 종료 허용 + 상태 표시
  Resting(토큰 없이 대기 후 자동 재개)  -> rest (백그라운드 실행)

상태: $CLAUDE_PROJECT_DIR/.persistent/state.json, 로그: .persistent/run-log.md
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
DIR = os.path.join(ROOT, ".persistent")
STATE = os.path.join(DIR, "state.json")
LOG = os.path.join(DIR, "run-log.md")
SELF = "python3 .claude/skills/persistent-mode/scripts/persist.py"

WINDOW = dt.timedelta(hours=24)          # 원문: "24h", the only supported value
REMINDER_EVERY_SEC = 15 * 60              # 원문에 주기 명시 없음 (구현 선택)
IDLE_STOPS = 3                            # Claude 전용 안전장치: 도구 사용 없는 연속 종료 시도


# ---------- 시간 ----------
def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def z(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def left_str(sec):
    sec = int(sec)
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{sec // 3600}h {sec % 3600 // 60:02d}m"


def parse_window(text):
    """기본은 원문대로 24h. 더 짧은 창은 이 구현의 확장."""
    t = (text or "24h").strip().lower()
    m = re.fullmatch(r"(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?", t)
    if m and any(m.groups()):
        d, h, mi = (int(x or 0) for x in m.groups())
        return dt.timedelta(days=d, hours=h, minutes=mi)
    sys.exit(f"마감 형식을 알 수 없음: {text!r} (예: 24h, 2h30m)")


# ---------- 상태 ----------
def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save(s):
    os.makedirs(DIR, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE)


def log(text):
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"\n- [{z(now())}] {text}\n")


def fresh_state():
    return {"enabled": False, "window": "24h", "session_id": "", "turn": None, "last_reminder": z(now())}


def new_turn(s, goal, reason, verify="", max_attempts=0):
    t0 = now()
    s["turn"] = {
        "goal": goal,
        "verify": verify,
        "max_attempts": max_attempts,
        "status": "in_progress",
        "started": z(t0),
        "deadline": z(t0 + parse_window(s.get("window"))),
        "deadline_reason": reason,
        "attempts": 0,
        "fail_hashes": [],
        "tool_calls": 0,
        "idle_stops": 0,
        "final_sent": False,
        "note": "",
    }
    log(f"reasoning_deadline: {s['turn']['deadline']} (reason: {reason})\n  목표: {goal[:300]}")


def clock_line(s):
    n = now()
    t = s.get("turn")
    if not t:
        return f"current_time {z(n)} | 지속모드 {'켜짐' if s.get('enabled') else '꺼짐'} | 진행 중인 턴 없음"
    left = (parse(t["deadline"]) - n).total_seconds()
    att = f"{t['attempts']}" + (f"/{t['max_attempts']}" if t.get("max_attempts") else "")
    return (f"current_time {z(n)} | reasoning_deadline {t['deadline']} ({t['deadline_reason']}) | "
            f"남은 시간 {left_str(left)} | 종료 시도 {att} | 상태 {t['status']}")


def mine(s, hin):
    sid = hin.get("session_id")
    if not sid:
        return True
    if not s.get("session_id"):
        s["session_id"] = sid
        save(s)
        return True
    return s["session_id"] == sid


def run_verify(t):
    cmd = t.get("verify")
    if not cmd:
        return None, ""
    try:
        p = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True, timeout=900)
        return p.returncode == 0, (p.stdout + p.stderr).strip()[-2500:]
    except subprocess.TimeoutExpired:
        return False, "검증 명령이 900초 안에 끝나지 않음"


def hook_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def allow(msg=None):
    if msg:
        emit({"systemMessage": msg})
    sys.exit(0)


def block(reason):
    emit({"decision": "block", "reason": reason})


def ctx(event, text):
    emit({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


TURN_RULES = f"""[지속모드] 이 턴은 지속모드로 실행된다. 평소보다 더 오래, 마감까지 이 요청 하나에 시간을 쓸 수 있다.
- 시도할 때마다 결과를 확인하고, 거기서 배운 것으로 다음 시도를 개선하라. 가정이 증거와 어긋나면 의심하고 바꿔라.
- 시간 관리는 네가 한다: `{SELF} clock`으로 시계를 보고 마감 전에 검증까지 마치도록 계획하라.
- 처음에 계획을 짧게 밝히고, 진행 중에는 대략 60초마다 짧은 진행 업데이트를 남긴 뒤 작업을 이어가라.
- 목표를 달성하고 검증했으면 `{SELF} complete "<증거>"`를 실행한 뒤 최종 답변을 써라. 그 전에는 종료가 막힌다.
- 사람의 결정이나 범위 밖 권한이 꼭 필요하면 `{SELF} pause "<이유>"` 후 물어라."""


# ---------- 사용자 명령 ----------
def cmd_on(a):
    s = load() or fresh_state()
    s["enabled"] = True
    s["window"] = a.window
    s["session_id"] = ""
    save(s)
    log(f"지속모드 켜짐 (window {a.window})")
    print(f"지속모드 켜짐. 다음 요청부터 턴마다 {a.window} 창이 적용된다.\n{clock_line(s)}")


def cmd_goal(a):
    """/goal, /persistent <요청>: 켜고 이 요청을 현재 턴의 목표로 시작 (activated)."""
    s = load() or fresh_state()
    s["enabled"] = True
    s["window"] = a.window
    s["session_id"] = ""
    new_turn(s, a.goal, "activated", a.verify, a.max_attempts)
    save(s)
    print(f"지속모드 켜짐, 목표 시작.\n{clock_line(s)}\n완료 기준: {a.verify or '(goal 텍스트 자체. 검증 후 complete)'}")


def cmd_off(a):
    s = load()
    if s:
        s["enabled"] = False
        if s.get("turn") and s["turn"]["status"] in ("in_progress", "resting"):
            s["turn"]["status"] = "stopped"
        save(s)
        log("지속모드 꺼짐")
    print("지속모드 꺼짐.")


def cmd_clock(a):
    s = load() or fresh_state()
    print(clock_line(s))
    t = s.get("turn")
    if t:
        print(f"목표: {t['goal']}\n완료 기준: {t['verify'] or '(goal 텍스트)'}")
        if t.get("note"):
            print(f"메모: {t['note']}")


def cmd_renew(a):
    """configuration_update: 진행 중인 턴의 마감을 다시 24시간으로."""
    s = load()
    if not s or not s.get("turn"):
        sys.exit("진행 중인 턴이 없음.")
    t = s["turn"]
    t["deadline"] = z(now() + parse_window(s.get("window")))
    t["deadline_reason"] = "updated"
    if t["status"] in ("needs_user", "incomplete"):
        t["status"] = "in_progress"
        t["final_sent"] = False
    t["idle_stops"] = 0
    t["note"] = ""
    s["session_id"] = ""
    save(s)
    log(f"reasoning_deadline: {t['deadline']} (reason: updated)")
    print(clock_line(s))


def cmd_log(a):
    log(" ".join(a.text))
    print("기록함.")


def cmd_verify(a):
    s = load()
    t = s and s.get("turn")
    if not t or not t.get("verify"):
        sys.exit("검증 명령이 없음.")
    ok, out = run_verify(t)
    print(("통과" if ok else "실패") + "\n" + out)
    sys.exit(0 if ok else 1)


def cmd_complete(a):
    s = load()
    t = s and s.get("turn")
    if not t:
        sys.exit("진행 중인 턴이 없음.")
    if t.get("verify"):
        ok, out = run_verify(t)
        if not ok:
            log(f"complete 거부: 검증 실패\n```\n{out[-800:]}\n```")
            sys.exit("완료 처리 거부: 검증 명령이 아직 실패함.\n" + out)
    t["status"] = "completed"
    t["note"] = " ".join(a.evidence)
    save(s)
    log(f"완료: {t['note']}")
    print("완료로 표시함. 이제 최종 답변을 쓰고 끝내라.")


def cmd_pause(a):
    s = load()
    t = s and s.get("turn")
    if not t:
        sys.exit("진행 중인 턴이 없음.")
    t["status"] = "needs_user"
    t["note"] = " ".join(a.reason)
    save(s)
    log(f"사용자 결정 필요: {t['note']}")
    print("일시정지함. 사용자에게 선택지로 묻고 턴을 끝내라. 사용자가 답하면 새 턴(turn_start)으로 이어진다.")


def cmd_rest(a):
    """Resting: 토큰 없이 대기. 반드시 백그라운드로 실행한다.
    check 명령의 출력이 처음과 달라지거나, timeout/마감이 되면 끝나서 에이전트를 깨운다."""
    s = load()
    t = s and s.get("turn")
    if not t:
        sys.exit("진행 중인 턴이 없음.")
    t["status"] = "resting"
    save(s)
    log(f"Resting: `{a.check}` 를 {a.every}초마다 확인")

    def probe():
        p = subprocess.run(a.check, shell=True, cwd=ROOT, capture_output=True, text=True)
        return (p.stdout + p.stderr).strip()

    base = probe()
    end = min(time.time() + a.timeout, parse(t["deadline"]).timestamp())
    result, out = "timeout", base
    while time.time() < end:
        time.sleep(a.every)
        s = load()
        if not s or not s.get("turn") or s["turn"]["status"] != "resting":
            print("Resting 취소됨.")
            return
        out = probe()
        if out != base:
            result = "changed"
            break
    s = load()
    s["turn"]["status"] = "in_progress"
    s["turn"]["idle_stops"] = 0
    save(s)
    log(f"Resting 종료: {result}")
    print(f"[지속모드] Resting 종료 ({result}). {clock_line(s)}\n확인 결과:\n{out[-2000:]}\n변화에 맞춰 작업을 이어가라.")


# ---------- 훅 ----------
def hook_prompt(a):
    """UserPromptSubmit: turn_start(새 턴, 24h 갱신) 또는 steering(마감 유지)."""
    hin = hook_input()
    s = load()
    if not s or not s.get("enabled") or not mine(s, hin):
        allow()
    prompt = (hin.get("prompt") or "").strip()
    if re.match(r"^/(persistent-mode|persistent|goal)\b", prompt):
        allow()  # 스킬이 goal/off 등을 직접 처리
    t = s.get("turn")
    if t and t["status"] in ("in_progress", "resting"):
        log(f"steering (마감 유지): {prompt[:300]}")
        save(s)
        ctx("UserPromptSubmit",
            f"[지속모드] 작업 중 받은 조정 메시지다. 마감은 그대로다. {clock_line(s)}\n"
            "피드백을 반영하고, 질문이면 답한 뒤, 같은 턴 안에서 남은 작업으로 돌아가라.")
    if t and t["status"] in ("needs_user", "incomplete"):
        # 사용자의 답이나 '계속'으로 같은 목표를 새 턴에서 이어간다 (turn_start: 24h 갱신)
        goal = f"{t['goal']}\n[사용자 추가 메시지] {prompt}"
        new_turn(s, goal, "turn_start", t.get("verify", ""), t.get("max_attempts", 0))
    else:
        new_turn(s, prompt, "turn_start")
    save(s)
    ctx("UserPromptSubmit", f"{TURN_RULES}\n{clock_line(s)}")


def hook_stop(a):
    hin = hook_input()
    s = load()
    if not s or not mine(s, hin):
        allow()
    t = s.get("turn")
    if not t or t["status"] != "in_progress":
        allow()  # completed / needs_user / resting / incomplete / stopped

    n = now()
    left = (parse(t["deadline"]) - n).total_seconds()
    if left <= 0:
        t["status"] = "incomplete"
        t["note"] = "reasoning_deadline_exceeded"
        save(s)
        log("status incomplete: reasoning_deadline_exceeded")
        allow(f"지속모드: 마감({t['deadline']})이 지나 턴을 끝냄 (incomplete, reasoning_deadline_exceeded). "
              f"이어서 하려면 새 메시지를 보내거나 `renew`.")

    t["attempts"] += 1

    # Claude 전용 안전장치: 도구를 전혀 쓰지 않고 종료만 반복하면 멈춘다.
    t["idle_stops"] = t["idle_stops"] + 1 if t["tool_calls"] == 0 else 0
    t["tool_calls"] = 0
    if t["idle_stops"] >= IDLE_STOPS:
        t["status"] = "needs_user"
        t["note"] = "진척 없이 종료만 반복"
        save(s)
        log("안전장치: 도구 사용 없이 종료 시도 반복 → 사용자 확인 대기")
        allow("지속모드: 진척 없이 종료 시도가 반복되어 멈춤. 이어서 하려면 새 메시지를 보내라.")

    ok, out = run_verify(t)
    if ok:
        t["status"] = "completed"
        save(s)
        log(f"종료 시도 {t['attempts']}: 완료 기준 통과")
        block(f"[지속모드] 완료 기준 `{t['verify']}` 통과. {clock_line(s)}\n"
              "더 나아질 여지가 분명하면 이어서 개선해도 된다. 아니면 결과와 검증 근거를 담은 최종 답변을 쓰고 끝내라.")

    if t.get("max_attempts") and t["attempts"] >= t["max_attempts"]:
        t["status"] = "incomplete"
        t["note"] = "max_attempts"
        save(s)
        log("최대 종료 시도 도달")
        block(f"[지속모드] 지정한 최대 시도 {t['max_attempts']}회에 도달했다. 가장 좋은 결과와 남은 문제를 최종 답변으로 쓰고 끝내라.")

    parts = [f"[지속모드] 아직 완료가 선언되지 않았다. 마감까지 시간이 남아 있으니 계속하라. {clock_line(s)}",
             f"목표: {t['goal'][:800]}"]
    if ok is False:
        h = hashlib.sha1(re.sub(r"\d+(\.\d+)?\s*m?s\b|\d{2}:\d{2}:\d{2}", "", out).encode()).hexdigest()[:12]
        t["fail_hashes"] = (t["fail_hashes"] + [h])[-3:]
        log(f"종료 시도 {t['attempts']}: 검증 실패\n```\n{out[-600:]}\n```")
        parts.append(f"완료 기준 `{t['verify']}` 실패:\n```\n{out[-1500:]}\n```")
        if len(t["fail_hashes"]) >= 2 and len(set(t["fail_hashes"][-2:])) == 1:
            parts.append("같은 실패가 반복된다. 지금의 가정을 의심하라: 틀렸을 가능성이 큰 가정을 골라 뒤집고, "
                         "작업 범위 안에서 접근을 바꿔라. 바꾼 이유를 로그에 남겨라.")
    else:
        parts.append("스스로 평가하라: 목표와 완료 기준을 실제로 만족하는가? 확인한 증거가 있는가? 더 개선할 기회가 있는가?\n"
                     f"달성하고 검증했으면 `{SELF} complete \"<증거>\"` 후 최종 답변을 써라.")
    parts.append("이번 시도에서 배운 것을 `log`로 남기고, 그것을 반영해 다음 시도를 하라. 사용자에게 계속할지 묻지 마라.\n"
                 "지금 접근이 막혔다면 작업 범위 안에서 접근을 바꿔 계속하라. 사용자 지시, 적용되는 정책, 실제 기술적 의존성 때문에 "
                 f"멈춰야 할 때만 `{SELF} pause \"<이유>\"` 후 물어라.\n"
                 f"외부 변화를 기다려야 하면 `{SELF} rest --check '<명령>'`을 백그라운드로 실행하고 턴을 끝내라.")
    save(s)
    block("\n".join(parts))


def hook_tool(a):
    hin = hook_input()
    s = load()
    if not s or not mine(s, hin):
        allow()
    t = s.get("turn")
    if not t or t["status"] != "in_progress":
        allow()
    t["tool_calls"] += 1
    n = now()
    if (n - parse(s["last_reminder"])).total_seconds() < REMINDER_EVERY_SEC:
        save(s)
        allow()
    s["last_reminder"] = z(n)
    save(s)
    ctx("PostToolUse", f"[지속모드 current_time_reminder] {clock_line(s)}")


def hook_session(a):
    """compaction/resume 후: 원문처럼 'activated'를 다시 알리되 마감은 그대로."""
    hin = hook_input()
    s = load()
    if not s or not s.get("enabled") or not mine(s, hin):
        allow()
    t = s.get("turn")
    if not t or t["status"] not in ("in_progress", "resting"):
        allow()
    try:
        with open(LOG, encoding="utf-8") as f:
            tail = f.read()[-3000:]
    except FileNotFoundError:
        tail = ""
    ctx("SessionStart",
        f"{TURN_RULES}\n[지속모드] 컨텍스트가 요약되거나 세션이 재개됐다. 마감은 바뀌지 않았다 (새 24시간이 아님).\n"
        f"{clock_line(s)}\n목표: {t['goal'][:800]}\n완료 기준: {t['verify'] or '(goal 텍스트)'}\n--- 로그 끝부분 ---\n{tail}")


def main():
    p = argparse.ArgumentParser(description="지속모드 엔진")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("on", help="토글 켜기 (∞)")
    sp.add_argument("--window", default="24h")
    sp.set_defaults(f=cmd_on)

    sp = sub.add_parser("goal", help="/goal: 켜고 이 목표로 턴 시작")
    sp.add_argument("goal")
    sp.add_argument("--verify", default="")
    sp.add_argument("--window", default="24h")
    sp.add_argument("--max-attempts", type=int, default=0)
    sp.set_defaults(f=cmd_goal)

    sub.add_parser("off").set_defaults(f=cmd_off)
    sub.add_parser("clock").set_defaults(f=cmd_clock)
    sub.add_parser("renew").set_defaults(f=cmd_renew)
    sp = sub.add_parser("log"); sp.add_argument("text", nargs="+"); sp.set_defaults(f=cmd_log)
    sub.add_parser("verify").set_defaults(f=cmd_verify)
    sp = sub.add_parser("complete"); sp.add_argument("evidence", nargs="+"); sp.set_defaults(f=cmd_complete)
    sp = sub.add_parser("pause"); sp.add_argument("reason", nargs="+"); sp.set_defaults(f=cmd_pause)
    sp = sub.add_parser("rest")
    sp.add_argument("--check", required=True)
    sp.add_argument("--every", type=int, default=60)
    sp.add_argument("--timeout", type=int, default=6 * 3600)
    sp.set_defaults(f=cmd_rest)

    sub.add_parser("hook-prompt").set_defaults(f=hook_prompt)
    sub.add_parser("hook-stop").set_defaults(f=hook_stop)
    sub.add_parser("hook-tool").set_defaults(f=hook_tool)
    sub.add_parser("hook-session").set_defaults(f=hook_session)

    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
