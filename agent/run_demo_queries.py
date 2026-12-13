"""Run the 5 demo queries through the agent and record the answers in demo/demo_queries.md.

Usage:  python -m agent.run_demo_queries [--model MODEL] [--out PATH] [--only 2,4]
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .agent import CatalogAgent

DEMO_QUERIES = [
    ("Spec lookup",
     "Who asks: distributor emailing an applications engineer",
     "What is the power envelope of the Jetson Orin NX 16GB, including Super mode, and where is that in the datasheet?"),
    ("Compare products",
     "Who asks: customer choosing between two modules",
     "Compare the Jetson AGX Orin 64GB and the Jetson AGX Orin Industrial. My customer runs in a hot factory "
     "floor environment. Which should they pick and why?"),
    ("Filter by requirements",
     "Who asks: system integrator on the website",
     "I need a fanless box with at least 2 PoE ports for IP cameras, that works down to -20 °C and runs from a 24 V supply. "
     "What are my options?"),
    ("Recommend for a use case",
     "Who asks: customer with a project, not a spec",
     "We're building an onboard vision system for railway rolling stock with 4 automotive GMSL cameras. "
     "Which product do you recommend?"),
    ("Outside the catalog",
     "Who asks: procurement / sales",
     "What's the price and lead time for 500 units of the Jetson AGX Orin 64GB, and is it certified to run Ubuntu 24.04?"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="Groq model (default: GROQ_MODEL or openai/gpt-oss-120b)")
    ap.add_argument("--out", default="demo/demo_queries.md", help="markdown file to write")
    ap.add_argument("--only", default="", help="comma-separated query numbers, e.g. 2,4")
    ap.add_argument("--force", action="store_true", help="re-run queries that are already recorded")
    args = ap.parse_args()
    only = {int(x) for x in args.only.split(",") if x.strip()}
    agent = CatalogAgent(model=args.model) if args.model else CatalogAgent()
    root = Path(__file__).resolve().parent.parent
    # Each answer is saved on its own as soon as it is done, so a rate limit midway loses nothing.
    parts = root / "demo" / "runs" / agent.model.replace("/", "_")
    parts.mkdir(parents=True, exist_ok=True)
    for i, (qtype, who, q) in enumerate(DEMO_QUERIES, 1):
        part = parts / f"q{i}.md"
        if (only and i not in only) or (part.exists() and not args.force):
            continue
        print(f"[{i}/5] {qtype} ...", flush=True)
        r = agent.ask(q)
        lines = [f"\n---\n\n## {i}. {qtype}\n\n*{who}*\n\n> **Q:** {q}\n\n**Tool calls:**\n"]
        lines += [f"- `{t['tool']}({json.dumps(t['args'], ensure_ascii=False)})`" for t in r.tool_calls]
        lines.append(f"\n**Answer:**\n\n{r.answer}\n")
        part.write_text("\n".join(lines), encoding="utf-8")

    out = [f"# Demo queries: NVIDIA Marketplace product assistant\n",
           f"Recorded {date.today().isoformat()} with model `{agent.model}` on Groq, answering only from "
           f"`output/catalog.xlsx` through tool calls. Every answer passes the grounding check "
           f"(the draft is re-checked against the tool results).\n"]
    done = []
    for i in range(1, len(DEMO_QUERIES) + 1):
        part = parts / f"q{i}.md"
        if part.exists():
            out.append(part.read_text(encoding="utf-8"))
            review = parts / f"q{i}.review.md"   # human verification note, written by the FDE
            if review.exists():
                out.append(f"\n> **FDE review:** {review.read_text(encoding='utf-8').strip()}\n")
            done.append(i)
    path = root / args.out
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {path} (queries recorded: {done})")


if __name__ == "__main__":
    main()
