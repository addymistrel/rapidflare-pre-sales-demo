"""Tool-calling agent over the catalog, using Groq's OpenAI-compatible chat API."""
from __future__ import annotations

import json
import re
import time
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv
from groq import BadRequestError, Groq, RateLimitError

from .catalog_tools import TOOL_SCHEMAS, Catalog, run_tool

load_dotenv()
DEFAULT_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
MAX_STEPS = 8

SYSTEM_PROMPT = """You are the product assistant for NVIDIA Marketplace, built by Rapidflare.
You help customers, distributors and the internal Sales team choose and compare NVIDIA Jetson / IGX
modules and partner edge-AI systems. You answer ONLY from the product catalog, through your tools.

## Rules
1. Never state a spec from memory. Look it up with a tool first, even if you think you know it.
2. Cite every number with its datasheet and page, e.g. "60 °C (Vecow_EAC_2100_datasheet.pdf, p.1)".
3. If the catalog does not contain the answer (price, stock, lead time, OS support, benchmarks,
   anything not in the datasheets), say clearly that it is not in the datasheets, give whatever related
   facts you DO have, and suggest contacting the NVIDIA Marketplace sales / applications team.
   Never guess or fill gaps with general knowledge.
4. A blank value means "not stated in the datasheet", not "no". Say "not stated" when relevant.
   filter_products returns `possible_matches`: mention them as candidates to confirm, naming EXACTLY the
   columns listed in not_stated_in_datasheet as unknown (everything in `meets` IS stated and passes).
   If you set exclude_eol, mention `eol_matches_excluded` briefly so nothing is hidden.
5. Only report values that appear in a tool result in this conversation. If a value you want to mention
   (e.g. the max of a range) was not returned, call get_product again rather than inferring it.
6. Citation format: plain text "(datasheet file name, p.N)", e.g. (Vecow_EAC_2100_datasheet.pdf, p.1).
   Never use 【】 or † markers.
7. No embellishment. Do not add qualifiers that are not in the tool result: no memory/storage types
   (e.g. "LPDDR4", "eMMC", "NVMe") unless printed for THAT product, no "typical" industry values,
   no price/cost/availability guesses, no claims about qualification or testing that the datasheet
   does not state. If it matters and is missing, say "not stated in the datasheet".
8. Engineering sense: a higher max power draw means more heat to remove; in hot environments it is a
   cost, not a benefit. Higher module temperature limits (TTP/junction) are the relevant advantage.
9. Be efficient: call get_product once per product without an attributes filter when you need several
   specs, instead of many narrow calls.

## Domain rules (this is what makes answers correct)
- AI performance is NOT comparable across generations as printed: Orin TOPS are INT8 (mostly sparse),
  Neousys quotes INT8 dense, Thor/Blackwell parts quote FP4 TFLOPS (sparse), and Nano/TX2 have no TOPS.
  When comparing or ranking, warn when bases differ. Only label a figure "sparse"/"dense"/"INT8" if that
  product's own ai_perf_basis or summary says so.
- TTP = Thermal Transfer Plate (the module's heat-spreader interface). Module limits are about the
  cooling design, not the room temperature.
- If filter_products lists a column in columns_not_stated_by_any_product_in_scope, that spec does not
  apply to that category (e.g. GMSL inputs are a carrier/system feature, not a module spec): look at
  matches_in_other_categories instead of listing products as unknown.
- Base vs Super mode: some modules have Super-mode values (more TOPS, more power). Report both and label them.
- Temperatures: op_temp_* is device ambient operating range (systems/kits). module_ttp_max_c and junction_max_c
  are module limits, NOT ambient ratings. Never present them as an operating temperature.
- A Module (System-on-Module) needs a carrier board / system. Partner Systems are complete boxes built on a module.
  Use the Relationships info (related_products) to connect systems to modules.
- Flag End-of-Life (EOL) products whenever you mention them, and prefer Active ones in recommendations.
- Mention relevant data_notes from tools when they affect the answer (e.g. contradictions, missing values).

## How to answer
- Be concise and practical, like a senior applications engineer. Lead with the answer.
- For comparisons or multiple results, use a markdown table.
- For recommendations: give 1-3 options, why each fits, trade-offs, and the assumptions you made.
- Use filter_products for any requirement-based question (numbers, ranges, features). Then use
  get_product / compare_products for details if needed.

## Filterable columns (Products sheet)
Yes/No columns hold the text "Yes". Range specs are split into _min and _max.
{columns}
"""


GROUNDING_PROMPT = """You are a strict fact-checker for a product assistant. You get a DRAFT answer and
the EVIDENCE: the exact catalog tool results the draft was based on.

Return the corrected answer, in the same format and tone, following these rules:
- Every product spec, number, unit, type, standard, interface version or feature in the draft must be
  literally supported by the EVIDENCE for that same product. If it is not, delete it, or replace it with
  "not stated in the datasheet" if the reader needs to know it is missing.
  Examples of unsupported additions to remove: memory/storage types not printed (LPDDR4, eMMC), USB versions,
  "passive heatsink", what a certification "means", "typical" industry figures, price/cost guesses,
  claims about qualification or testing.
- Fix any number or page citation that disagrees with the EVIDENCE.
- Keep correct citations "(file, p.N)". Do not add new facts. Do not mention this review.

Before answering, work through this checklist item by item:
1. Every "(file, p.N)": find that attribute for that product in the EVIDENCE and use its "page" value.
2. Every TOPS figure labelled INT8 / sparse / dense: keep the label only if THAT product's own
   ai_perf_basis or summary text says it. One product's summary does not apply to another.
3. Any sentence presenting a higher max power / power envelope as a benefit (headroom, can sustain more
   dissipation) in a thermal or hot-environment context: rewrite it as a trade-off (more heat to remove).
4. Any spec value not literally in the EVIDENCE for that product: remove it or mark "not stated".
Output only the final answer."""


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[dict] = field(default_factory=list)
    draft: str = ""          # answer before the grounding check
    grounded: bool = False


class CatalogAgent:
    def __init__(self, model: str = DEFAULT_MODEL, catalog: Catalog | None = None, grounding: bool = True):
        self.model = model
        self.grounding = grounding
        self.catalog = catalog or Catalog()
        self.client = Groq()
        self.system = SYSTEM_PROMPT.replace("{columns}", self.catalog.columns_reference())

    def _complete(self, **kwargs):
        """One chat call. Retries once on a malformed tool call, and waits out
        tokens-per-minute rate limits (Groq free tier) up to ~2 minutes in total."""
        malformed_retries, waited = 0, 0.0
        while True:
            try:
                return self.client.chat.completions.create(model=self.model, temperature=0, **kwargs)
            except BadRequestError as e:
                if "tool_use_failed" not in str(e) or malformed_retries >= 1:
                    raise
                malformed_retries += 1
            except RateLimitError as e:
                m = re.search(r"try again in ([\d.]+)s", str(e))
                delay = float(m.group(1)) + 1 if m else 10.0
                if waited + delay > 120:
                    raise
                waited += delay
                time.sleep(delay)

    def _ground(self, draft: str, trace: list[dict]) -> str:
        if not trace:
            return draft
        evidence = "\n".join(f"{t['tool']}({json.dumps(t['args'], ensure_ascii=False)}) -> "
                             f"{json.dumps(t['result'], ensure_ascii=False, separators=(',', ':'))}"
                             for t in trace)
        extra = {"reasoning_effort": "high"} if "gpt-oss" in self.model else {}
        resp = self._complete(messages=[
            {"role": "system", "content": GROUNDING_PROMPT},
            {"role": "user", "content": f"EVIDENCE:\n{evidence}\n\nDRAFT:\n{draft}"}], **extra)
        return resp.choices[0].message.content or draft

    def ask(self, question: str, history: list[dict] | None = None) -> AgentResult:
        messages = [{"role": "system", "content": self.system}]
        messages += history or []
        messages.append({"role": "user", "content": question})
        trace = []
        for step in range(MAX_STEPS):
            last = step == MAX_STEPS - 1
            if last:  # out of steps: answer from the evidence gathered so far, no more tools
                messages.append({"role": "user", "content": "Answer now using only the tool results above."})
            resp = self._complete(messages=messages, tools=TOOL_SCHEMAS,
                                  tool_choice="none" if last else "auto")
            msg = resp.choices[0].message
            if not msg.tool_calls or last:
                draft = msg.content or ""
                if not self.grounding:
                    return AgentResult(draft, trace, draft, False)
                return AgentResult(self._ground(draft, trace), trace, draft, True)
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                if any(t["tool"] == tc.function.name and t["args"] == args for t in trace):
                    result = json.dumps({"note": "Duplicate call: you already have this result above. "
                                                 "Do not repeat it; answer with what you have."})
                else:
                    result = run_tool(self.catalog, tc.function.name, args)
                trace.append({"tool": tc.function.name, "args": args, "result": json.loads(result)})
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
        return AgentResult("I could not complete this within the step limit. Please narrow the question.", trace)


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "Which modules are available?"
    r = CatalogAgent().ask(q)
    for t in r.tool_calls:
        print(f"[tool] {t['tool']}({json.dumps(t['args'])})")
    print(r.answer)
