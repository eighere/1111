#!/usr/bin/env python3
"""지속모드(Persistent Mode) 엔진 for Claude Code.

GPT-6.3 Astra 지속 모드의 장치를 Claude Code 훅으로 옮긴 것:
  ∞ 버튼(켜기)              -> persist.py start
  deadline ("24h")           -> --deadline
  hosted clock 도구          -> persist.py clock
  current_time_reminder      -> PostToolUse 훅 (hook-tool)
  검증 오라클/완료 판단      -> --verify 명령을 Stop 훅이 직접 실행
  "멈추지 않고 계속"         -> Stop 훅이 decision=block 으로 종료를 막음
  reasoning_deadline_exceeded-> 마감 시 최종 보고 1회 후 종료 허용
  실행 로그/요약 후 재개     -> run log + SessionStart(compact|resume) 훅

상태 파일: $CLAUDE_PROJECT_DIR/.persistent/state.json
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
DIR = os.path.join(ROOT, ".persistent")
STATE = os.path.join(DIR, "state.json")
LOG = os.path.join(DIR, "run-log.md")

RUNNING = "running"
REMINDER_EVERY_SEC = 15 * 60


# ---------- 유틸 ----------
def now():
    return dt.datetime.now().astimezone()


def iso(t):
    return t.isoformat(timespec="seconds")


def parse_iso(s):
    return dt.datetime.fromisoformat(s)


def fmt_left(sec):
    sec = int(sec)
    sign = "-" if sec < 0 else ""
    sec = abs(sec)
    return f"{sign}{sec // 3600}시간 {sec % 3600 // 60}분"


def parse_deadline(text, start):
    t = text.strip().lower()
    m = re.fullmatch(r"(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?", t)
    if m and any(m.groups()):
        d, h, mi = (int(x or 0) for x in m.groups())
        return start + dt.timedelta(days=d, hours=h, minutes=mi)
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        cand = start.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
        return cand if cand > start else cand + dt.timedelta(days=1)
    try:
        d = dt.datetime.fromisoformat(text.strip())
        return d if d.tzinfo else d.astimezone()
    except ValueError:
        sys.exit(f"마감 형식을 알 수 없음: {text!r} (예: 24h, 2h30m, 18:00, 2026-12-16T09:00)")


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
        f.write(f"\n- [{now().strftime('%m-%d %H:%M')}] {text}\n")


def clock_line(s):
    n = now()
    dl = parse_iso(s["deadline"])
    left = (dl - n).total_seconds()
    return (f"현재 {n.strftime('%Y-%m-%d %H:%M:%S %Z')} | 마감 {dl.strftime('%m-%d %H:%M')} | "
            f"남은 시간 {fmt_left(left)} | 시도 {s['attempts']}/{s['max_attempts']} | 상태 {s['status']}")


def run_verify(s):
    cmd = s.get("verify")
    if not cmd:
        return None, ""
    try:
        p = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True,
                           timeout=s.get("verify_timeout", 900))
        out = (p.stdout + p.stderr).strip()
        return p.returncode == 0, out[-2500:]
    except subprocess.TimeoutExpired:
        return False, f"검증 명령이 {s.get('verify_timeout', 900)}초 안에 끝나지 않음"


def block(reason):
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    sys.exit(0)


def allow():
    sys.exit(0)


def read_hook_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def mine(s, hin):
    """다른 세션의 상태에는 반응하지 않는다. 처음 본 세션에 묶는다."""
    sid = hin.get("session_id")
    if not sid:
        return True
    if not s.get("session_id"):
        s["session_id"] = sid
        save(s)
        return True
    return s["session_id"] == sid


FINAL_REPORT = """지금 할 일: 새 시도는 하지 말고 최종 보고만 작성한 뒤 끝내라.
형식:
## 지속모드 결과: <완료 / 부분 완료 / 미완료>
- 소요: 시작 → 종료 (시도 n회)
- 완료 기준: <명령> → <결과와 핵심 출력>
- 한 일: 핵심 변경 3~5줄과 커밋 해시
- 뒤집은 가정: 무엇을 왜 바꿨는지
- 남은 일과 막힌 것: 사람이 정할 것은 선택지로
- 로그: .persistent/run-log.md
결과는 있는 그대로 쓴다. 실패한 검증이 있으면 실패라고 쓴다."""


# ---------- 명령 ----------
def cmd_start(a):
    st = now()
    old = load()
    if old and old.get("status") == RUNNING and not a.force:
        sys.exit("이미 실행 중인 지속모드가 있음. 이어서 하려면 그대로 진행하고, 새로 시작하려면 --force.")
    s = {
        "status": RUNNING,
        "goal": a.goal,
        "verify": a.verify or "",
        "verify_timeout": a.verify_timeout,
        "scope": a.scope or "",
        "started": iso(st),
        "deadline": iso(parse_deadline(a.deadline, st)),
        "max_attempts": a.max_attempts,
        "wrapup_min": a.wrapup_min,
        "attempts": 0,
        "fail_hashes": [],
        "wrapup_sent": False,
        "final_sent": False,
        "last_reminder": iso(st),
        "session_id": "",
        "note": "",
    }
    save(s)
    os.makedirs(DIR, exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as f:
        f.write(f"# 지속모드 실행 로그\n\n- 목표: {s['goal']}\n- 완료 기준: {s['verify'] or '(명령 없음: complete로 증거 제출)'}\n"
                f"- 범위: {s['scope'] or '(지정 없음)'}\n- 시작: {s['started']}\n- 마감: {s['deadline']}\n"
                f"- 최대 시도: {s['max_attempts']}\n\n## 현재 가정\n\n## 기록\n")
    print("지속모드 켜짐.\n" + clock_line(s))


def cmd_clock(a):
    s = load()
    if not s:
        print(f"지속모드 꺼짐. 현재 {now().strftime('%Y-%m-%d %H:%M:%S %Z')}")
        return
    print(clock_line(s))
    print(f"목표: {s['goal']}\n완료 기준: {s['verify'] or '(없음)'}\n범위: {s['scope'] or '(없음)'}")
    if s.get("note"):
        print(f"메모: {s['note']}")


def cmd_log(a):
    log(" ".join(a.text))
    print("기록함.")


def cmd_verify(a):
    s = load() or sys.exit("지속모드가 꺼져 있음.")
    ok, out = run_verify(s)
    if ok is None:
        sys.exit("검증 명령이 없음.")
    print(("통과" if ok else "실패") + "\n" + out)
    sys.exit(0 if ok else 1)


def cmd_complete(a):
    s = load() or sys.exit("지속모드가 꺼져 있음.")
    if s.get("verify"):
        ok, out = run_verify(s)
        if not ok:
            log(f"complete 거부: 검증 실패\n```\n{out[-800:]}\n```")
            sys.exit("완료 처리 거부: 검증 명령이 아직 실패함.\n" + out)
    s["status"] = "completed"
    s["note"] = " ".join(a.evidence)
    save(s)
    log(f"완료 선언: {s['note']}")
    print("완료로 표시함. 이제 최종 보고를 쓰고 끝내라.")


def cmd_pause(a):
    s = load() or sys.exit("지속모드가 꺼져 있음.")
    s["status"] = "needs_user"
    s["note"] = " ".join(a.reason)
    save(s)
    log(f"사용자 결정 필요로 일시정지: {s['note']}")
    print("일시정지함. 사용자에게 선택지로 묻고 턴을 끝내라. 답을 받으면 `persist.py resume`.")


def cmd_resume(a):
    s = load() or sys.exit("지속모드가 꺼져 있음.")
    s["status"] = RUNNING
    s["note"] = ""
    s["final_sent"] = False
    s["session_id"] = ""  # 새 세션에서 이어갈 수 있게 다시 묶는다
    if a.deadline:
        s["deadline"] = iso(parse_deadline(a.deadline, now()))
        s["wrapup_sent"] = False
    save(s)
    log("재개" + (f" (마감 변경 → {s['deadline']})" if a.deadline else ""))
    print("재개함.\n" + clock_line(s))


def cmd_off(a):
    s = load()
    if s:
        s["status"] = "stopped"
        save(s)
        log("사용자가 지속모드를 끔")
    print("지속모드 꺼짐.")


# ---------- 훅 ----------
def hook_stop(a):
    hin = read_hook_input()
    s = load()
    if not s or not mine(s, hin):
        allow()

    if s["status"] != RUNNING:
        # completed / needs_user / stopped / 마감 처리 후: 종료 허용
        allow()

    n = now()
    dl = parse_iso(s["deadline"])
    left = (dl - n).total_seconds()

    # 마감 초과 (reasoning_deadline_exceeded)
    if left <= 0:
        s["status"] = "deadline_exceeded"
        save(s)
        log("마감 도달: 최종 보고 단계")
        block(f"[지속모드] 마감 시각이 지났다. {clock_line(s)}\n{FINAL_REPORT}")

    s["attempts"] += 1
    ok, out = run_verify(s)

    if ok:
        s["status"] = "completed"
        save(s)
        log(f"시도 {s['attempts']}: 완료 기준 통과")
        block(f"[지속모드] 완료 기준 `{s['verify']}` 통과. {clock_line(s)}\n{FINAL_REPORT}")

    if ok is False:
        h = hashlib.sha1(re.sub(r"\d+(\.\d+)?s\b|\d{2}:\d{2}:\d{2}", "", out).encode()).hexdigest()[:12]
        s["fail_hashes"] = (s["fail_hashes"] + [h])[-3:]
        log(f"시도 {s['attempts']}: 검증 실패\n```\n{out[-600:]}\n```")

    if s["attempts"] >= s["max_attempts"]:
        s["status"] = "max_attempts"
        save(s)
        log("최대 시도 횟수 도달: 최종 보고 단계")
        block(f"[지속모드] 최대 시도 {s['max_attempts']}회에 도달했다. 가장 좋은 결과를 기준으로 보고한다.\n{FINAL_REPORT}")

    if left <= s["wrapup_min"] * 60 and not s["wrapup_sent"]:
        s["wrapup_sent"] = True
        save(s)
        block(f"[지속모드] 마감 정리 구간. {clock_line(s)}\n새 실험을 시작하지 말고: 지금까지 결과를 검증, 동작하는 상태로 커밋, "
              f"로그 정리를 하라. 마감 전에 끝나면 `persist.py complete \"<증거>\"`, 아니면 그대로 계속해 마감에 최종 보고한다.")

    save(s)

    parts = [f"[지속모드] 아직 끝나지 않았다. 멈추지 말고 계속 진행하라. {clock_line(s)}",
             f"목표: {s['goal']}"]
    if s["scope"]:
        parts.append(f"범위: {s['scope']}")
    if ok is False:
        parts.append(f"완료 기준 `{s['verify']}` 실패. 출력 끝부분:\n```\n{out[-1500:]}\n```")
    else:
        parts.append("완료 기준 명령이 없다. 목표를 실제로 확인한 증거가 있으면 "
                     "`python3 .claude/skills/persistent-mode/scripts/persist.py complete \"<증거>\"` 후 최종 보고하라.")
    hs = s["fail_hashes"]
    if len(hs) >= 2 and len(set(hs[-2:])) == 1:
        parts.append("같은 실패가 반복되고 있다. 같은 방향을 더 밀지 말고, 로그의 '현재 가정' 중 틀렸을 가능성이 가장 큰 것을 "
                     "하나 골라 뒤집고, 문제를 최소 재현으로 줄이거나 다른 접근으로 바꿔라. 바꾼 가정을 로그에 남겨라.")
    parts.append("다음: 로그(.persistent/run-log.md)에 이번 시도에서 배운 점을 남기고, 그것을 반영한 다음 시도를 하라. "
                 "검증을 통과한 진전은 커밋하라. 사용자에게 계속할지 묻지 마라.\n"
                 "범위 밖 행동이나 사람만 정할 결정이 꼭 필요하면 `persist.py pause \"<이유>\"` 후 선택지로 물어라.")
    block("\n".join(parts))


def hook_tool(a):
    """current_time_reminder: 15분마다 한 번 시계와 목표를 컨텍스트에 넣는다."""
    hin = read_hook_input()
    s = load()
    if not s or s["status"] != RUNNING or not mine(s, hin):
        allow()
    n = now()
    if (n - parse_iso(s["last_reminder"])).total_seconds() < REMINDER_EVERY_SEC:
        allow()
    s["last_reminder"] = iso(n)
    save(s)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                             "additionalContext": f"[지속모드 시계] {clock_line(s)}"}},
                     ensure_ascii=False))


def hook_session(a):
    """요약(compact)·재개(resume) 뒤 상태와 로그를 다시 주입한다."""
    hin = read_hook_input()
    s = load()
    if not s or s["status"] != RUNNING or not mine(s, hin):
        allow()
    try:
        with open(LOG, encoding="utf-8") as f:
            tail = f.read()[-3000:]
    except FileNotFoundError:
        tail = ""
    ctx = (f"[지속모드 진행 중] 대화가 요약되거나 재개됐다. 아래 상태와 로그로 이어서 진행하라.\n{clock_line(s)}\n"
           f"목표: {s['goal']}\n완료 기준: {s['verify'] or '(없음)'}\n범위: {s['scope'] or '(없음)'}\n"
           f"--- 실행 로그(끝부분) ---\n{tail}")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}},
                     ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description="지속모드 엔진")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("start", help="지속모드 켜기")
    sp.add_argument("--goal", required=True)
    sp.add_argument("--verify", default="", help="완료 기준 명령 (종료코드 0 = 완료)")
    sp.add_argument("--deadline", default="24h", help="24h, 2h30m, 18:00, ISO 시각")
    sp.add_argument("--scope", default="")
    sp.add_argument("--max-attempts", type=int, default=200)
    sp.add_argument("--wrapup-min", type=int, default=15)
    sp.add_argument("--verify-timeout", type=int, default=900)
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(f=cmd_start)

    sub.add_parser("clock", help="시계: 현재 시각, 마감, 남은 시간").set_defaults(f=cmd_clock)
    sp = sub.add_parser("log"); sp.add_argument("text", nargs="+"); sp.set_defaults(f=cmd_log)
    sub.add_parser("verify").set_defaults(f=cmd_verify)
    sp = sub.add_parser("complete"); sp.add_argument("evidence", nargs="+"); sp.set_defaults(f=cmd_complete)
    sp = sub.add_parser("pause"); sp.add_argument("reason", nargs="+"); sp.set_defaults(f=cmd_pause)
    sp = sub.add_parser("resume"); sp.add_argument("--deadline"); sp.set_defaults(f=cmd_resume)
    sub.add_parser("off").set_defaults(f=cmd_off)
    sub.add_parser("hook-stop").set_defaults(f=hook_stop)
    sub.add_parser("hook-tool").set_defaults(f=hook_tool)
    sub.add_parser("hook-session").set_defaults(f=hook_session)

    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
