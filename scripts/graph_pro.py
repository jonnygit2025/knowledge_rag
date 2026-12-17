"""Runs the graph extraction with your Claude plan (Sonnet), not with the API key.

Usage (on the PC, outside Docker, from the project folder):

    docker compose exec worker knowledge-rag graph pro-export --all --tipo video --limit 50
    python scripts/graph_pro.py                 # reads data/graph_pro/tasks, writes results/
    docker compose exec worker knowledge-rag graph pro-import

It calls `claude -p` once per window of text (the same prompt the API would get). Resumable:
a window with a result is skipped, so it can be stopped (or stopped by the plan's usage
limit) and started again later. Only the standard library.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LIMIT_WORDS = ("limit", "quota", "usage", "rate", "overloaded", "429")


def run_one(task_path, results, model, effort, timeout):
    task = json.loads(task_path.read_text(encoding="utf-8"))
    claude = shutil.which("claude")
    if not claude:
        return task_path.name, "errore", "comando claude non trovato"
    command = [
        claude,
        "-p",
        "--model",
        model,
        "--effort",
        effort,
        "--output-format",
        "json",
        "--tools",
        "",
        "--no-session-persistence",
        "--disable-slash-commands",
        "--system-prompt",
        "Sei un estrattore di grafi di conoscenza. Rispondi solo con JSON valido.",
    ]
    try:
        # A neutral folder: no CLAUDE.md or project settings reach the extraction.
        done = subprocess.run(
            command,
            input=task["prompt"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            cwd=tempfile.gettempdir(),
        )
    except subprocess.TimeoutExpired:
        return task_path.name, "errore", "timeout"
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        text = (done.stdout + done.stderr)[:300]
        return (
            task_path.name,
            "limite" if any(w in text.lower() for w in LIMIT_WORDS) else "errore",
            text,
        )
    if answer.get("is_error") or not answer.get("result"):
        text = str(answer.get("result") or answer.get("api_error_status") or answer)[:300]
        return (
            task_path.name,
            "limite" if any(w in text.lower() for w in LIMIT_WORDS) else "errore",
            text,
        )
    (results / task_path.name).write_text(
        json.dumps(
            {
                "text": answer["result"],
                "model": model,
                "title": task["title"],
                # What the window cost on the plan, to size the next blocks.
                "usage": answer.get("usage"),
                "cost_usd": answer.get("total_cost_usd"),
                "seconds": round(answer.get("duration_ms", 0) / 1000),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return task_path.name, "ok", ""


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--dir", default="data/graph_pro")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--effort", default="high")
    parser.add_argument("--workers", type=int, default=2, help="chiamate in parallelo")
    parser.add_argument("--max", type=int, default=0, help="al massimo N finestre (0 = tutte)")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    folder = Path(args.dir)
    results = folder / "results"
    results.mkdir(parents=True, exist_ok=True)
    todo = [p for p in sorted((folder / "tasks").glob("*.json")) if not (results / p.name).exists()]
    if args.max:
        todo = todo[: args.max]
    print(f"{len(todo)} finestre da fare ({args.model}, effort {args.effort})")
    stop = False
    counts = {"ok": 0, "errore": 0, "limite": 0}
    started = time.time()

    def job(path):
        nonlocal stop
        if stop:
            return None
        outcome = run_one(path, results, args.model, args.effort, args.timeout)
        if outcome[1] == "limite":
            stop = True
        return outcome

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for outcome in pool.map(job, todo):
            if outcome is None:
                continue
            counts[outcome[1]] += 1
            extra = f" - {outcome[2]}" if outcome[2] else ""
            print(
                f"[{counts['ok'] + counts['errore'] + counts['limite']}/{len(todo)}] {outcome[0]}: {outcome[1]}{extra}",
                flush=True,
            )
    print(f"Finito in {time.time() - started:.0f}s: {counts}")
    if counts["limite"]:
        print("Limite del piano raggiunto: rilancia più tardi, riparte da dove si era fermato.")
        sys.exit(2)


if __name__ == "__main__":
    main()
