#!/usr/bin/env python3
"""Tests how well the local AI turns loose sentences into the right action. Nothing is executed.

  python scripts/router_eval.py                                      the default model
  python scripts/router_eval.py --models qwen2.5:1.5b qwen2.5:3b     compare models (pull them first)
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from tirias.intent import IntentRouter
from tirias.router_eval import apply_question_filter, evaluate, summarize

LABEL = {"missed": "MISSED", "wrong": "WRONG ACTION", "false_trigger": "FALSE TRIGGER"}


def installed(model):
    try:
        import ollama
        ollama.Client().show(model)
        return True
    except Exception:
        return False


def unload(model):
    try:
        import ollama
        ollama.Client().chat(model=model, messages=[], keep_alive=0)
    except Exception:
        pass


def line(title, stats):
    return (f"  {title}: {stats['action_ok']} of {stats['actions']} actions right "
            f"({stats['missed']} missed, {stats['wrong']} wrong); "
            f"{stats['false_triggers']} false triggers out of {stats['chats']} chat sentences")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["qwen2.5:1.5b"])
    args = parser.parse_args()
    table = []
    for model in args.models:
        if not installed(model):
            print(f"\n{model} is not installed. Install it with: ollama pull {model}")
            continue
        print(f"\n=== {model} === (the first sentence includes loading time)")
        router = IntentRouter(model=model, timeout=90.0)
        raw = evaluate(router)
        final = apply_question_filter(raw)
        for outcome in final:
            if outcome.verdict != "ok":
                print(f"  {LABEL[outcome.verdict]:<14}{outcome.text!r}  expected={outcome.expected} got={outcome.got}")
        raw_stats, final_stats = summarize(raw), summarize(final)
        print(line("model alone       ", raw_stats))
        print(line("as TIRIAS uses it ", final_stats))
        print(f"  speed: typical {final_stats['median']:.1f}s, slowest tenth {final_stats['p90']:.1f}s per sentence")
        table.append((model, final_stats))
        unload(model)
    if table:
        print("\nSummary (as TIRIAS uses it):")
        print(f"  {'model':<22}{'actions right':<16}{'false triggers':<16}typical time")
        for model, s in table:
            print(f"  {model:<22}{s['action_ok']} of {s['actions']:<10}{s['false_triggers']} of {s['chats']:<10}{s['median']:.1f}s")
        print("\nRule of thumb: false triggers should be 0 or 1. If they are higher, or fewer than about 70% of")
        print("actions are right, paste the failing lines to me and I will tune the menu and examples.")


if __name__ == "__main__":
    main()
