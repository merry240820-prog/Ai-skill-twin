#!/usr/bin/env python3
"""AI 팀 오케스트레이터: Claude(팀장) + GPT, Antigravity(팀원).

흐름: 계획(Claude) -> 배정 -> 실행(GPT API / Antigravity 파일 핸드오프) -> 리뷰(Claude, 최대 N회 수정) -> 통합 보고(Claude)

사용법:
  pip install anthropic openai
  export ANTHROPIC_API_KEY=...  OPENAI_API_KEY=...
  python orchestrator.py "목표 설명"
  python orchestrator.py --resume runs/<run_id>   # Antigravity 결과가 들어온 뒤 이어서 진행
"""
import argparse, json, os, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROLES = ROOT / "roles"
INBOX, DONE, RUNS = ROOT / "tasks/inbox", ROOT / "tasks/done", ROOT / "runs"
LEAD_MODEL = os.getenv("LEAD_MODEL", "claude-opus-5-5")
GPT_MODEL = os.getenv("GPT_MODEL", "gpt-5")
MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "2"))


def role(name): return (ROLES / f"{name}.md").read_text(encoding="utf-8")


def ask_claude(prompt, max_tokens=4000):
    import anthropic
    r = anthropic.Anthropic().messages.create(
        model=LEAD_MODEL, max_tokens=max_tokens, system=role("lead_claude"),
        messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in r.content if b.type == "text")


def ask_gpt(prompt):
    from openai import OpenAI
    r = OpenAI().chat.completions.create(model=GPT_MODEL, messages=[
        {"role": "system", "content": role("member_gpt")},
        {"role": "user", "content": prompt}])
    return r.choices[0].message.content


def extract_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0))


def plan(goal):
    out = ask_claude(f"""목표: {goal}

하위 작업으로 쪼개 JSON 만 출력해라:
{{"tasks":[{{"id":"t1","assignee":"gpt|antigravity","title":"...","instructions":"...","acceptance":["..."],"depends_on":[]}}]}}""")
    return extract_json(out)["tasks"]


def task_brief(t, ctx):
    acc = "\n".join(f"- {a}" for a in t["acceptance"])
    return f"# {t['id']}: {t['title']}\n\n## 지시\n{t['instructions']}\n\n## 완료 기준\n{acc}\n\n## 참고(선행 작업 결과)\n{ctx or '없음'}\n"


def review(t, result):
    out = ask_claude(f"""작업 지시서:
{task_brief(t, '')}
팀원 결과:
{result}

완료 기준 기준으로 리뷰하고 JSON 만 출력:
{{"verdict":"approve|revise","feedback":"구체적 수정 사항"}}""")
    return extract_json(out)


def run_task(t, state, run_dir):
    ctx = "\n\n".join(f"[{d}]\n{state['results'][d]}" for d in t.get("depends_on", []) if d in state["results"])
    brief = task_brief(t, ctx)
    if t["assignee"] == "antigravity":
        res_file = DONE / f"{t['id']}.result.md"
        if not res_file.exists():
            (INBOX / f"{t['id']}.md").write_text(brief, encoding="utf-8")
            print(f"  -> Antigravity 대기: tasks/inbox/{t['id']}.md 처리 후 --resume {run_dir.relative_to(ROOT)}")
            return None
        result = res_file.read_text(encoding="utf-8")
        rv = review(t, result)
        if rv["verdict"] == "revise" and state["revisions"].get(t["id"], 0) < MAX_REVISIONS:
            state["revisions"][t["id"]] = state["revisions"].get(t["id"], 0) + 1
            res_file.unlink()
            (INBOX / f"{t['id']}.md").write_text(brief + f"\n## 팀장 수정 요청\n{rv['feedback']}\n", encoding="utf-8")
            print(f"  -> Antigravity 수정 요청 재발행: {t['id']}")
            return None
        return result
    # GPT: 즉시 실행 + 리뷰 루프
    result = ask_gpt(brief)
    for i in range(MAX_REVISIONS):
        rv = review(t, result)
        print(f"  리뷰 {i+1}: {rv['verdict']}")
        if rv["verdict"] == "approve":
            break
        result = ask_gpt(f"{brief}\n## 이전 결과\n{result}\n\n## 팀장 수정 요청\n{rv['feedback']}")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("goal", nargs="?")
    ap.add_argument("--resume")
    a = ap.parse_args()
    for d in (INBOX, DONE, RUNS): d.mkdir(parents=True, exist_ok=True)

    if a.resume:
        run_dir = ROOT / a.resume
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    elif a.goal:
        run_dir = RUNS / time.strftime("%Y%m%d-%H%M%S")
        run_dir.mkdir()
        print("팀장 계획 수립 중...")
        state = {"goal": a.goal, "tasks": plan(a.goal), "results": {}, "revisions": {}}
    else:
        ap.error("goal 또는 --resume 필요")

    save = lambda: (run_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    save()
    progressed = True
    while progressed:
        progressed = False
        for t in state["tasks"]:
            if t["id"] in state["results"] or not all(d in state["results"] for d in t.get("depends_on", [])):
                continue
            print(f"[{t['id']}] {t['assignee']}: {t['title']}")
            r = run_task(t, state, run_dir)
            if r is not None:
                state["results"][t["id"]] = r
                progressed = True
            save()

    pending = [t["id"] for t in state["tasks"] if t["id"] not in state["results"]]
    if pending:
        print(f"\n대기 중 작업: {pending}. Antigravity 처리 후 다시 실행하세요.")
        return
    print("팀장 최종 통합 중...")
    body = "\n\n".join(f"## {t['id']} ({t['assignee']}) {t['title']}\n{state['results'][t['id']]}" for t in state["tasks"])
    report = ask_claude(f"목표: {state['goal']}\n\n팀원 결과:\n{body}\n\n하나의 최종 보고서로 통합해라.", 8000)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    print(f"완료: {run_dir.relative_to(ROOT)}/report.md")


if __name__ == "__main__":
    sys.exit(main())
