"""
Script: scripts/test_groq_compat.py

Purpose:
- Sanity check Groq models against your pipeline needs:
  1) Basic chat reachability
  2) Tool-calling (function calling)
  3) Structured JSON fidelity (validator-like)
  4) Latency smoke tests for planner/synthesizer-like prompts

Usage:
  export GROQ_API_KEY=your_key
  python scripts/test_groq_compat.py --model openai/gpt-oss-120b --temperature 0
"""

import os
import time
import json
import argparse
from typing import Any, Dict, List
from groq import Groq
from dotenv import load_dotenv

# -------- Utilities --------
def banner(title: str):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

def time_call(fn, *args, **kwargs):
    start = time.time()
    out = fn(*args, **kwargs)
    return out, time.time() - start

def pretty(obj):
    try:
        return json.dumps(obj, indent=2, ensure_ascii=False)
    except Exception:
        return str(obj)

def strip_fences(text: str) -> str:
    """Remove markdown code fences and optional language tags."""
    t = text.strip()
    if t.startswith("```"):
        parts = t.split("```", 2)
        if len(parts) >= 2:
            t = parts[1]
            if t.startswith("json"):
                t = t[len("json"):].lstrip()
        if t.endswith("```"):
            t = t[:-3].rstrip()
    return t

# -------- Tests --------
def test_reachability(client, model: str):
    banner("1) Reachability")
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[{"role": "user", "content": "Say 'ok' only."}],
        temperature=0,
    )
    content = resp.choices[0].message.content
    print(f"Latency: {dt:.2f}s | Reply: {content}")
    assert content, "No content returned"

def test_tool_calling(client, model: str):
    banner("2) Tool Calling")
    tool_spec = [{
        "type": "function",
        "function": {
            "name": "echo",
            "description": "Echo text",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    }]
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[{"role": "user", "content": "Call echo with text='hello'"}],
        tools=tool_spec,
        tool_choice="auto",
        temperature=0,
    )
    calls = resp.choices[0].message.tool_calls
    print(f"Latency: {dt:.2f}s")
    print("Tool calls:", pretty(calls))
    assert calls, "No tool_calls returned"
    assert calls[0].function.name == "echo", "Wrong tool selected"

def test_structured_json(client, model: str):
    banner("3) Structured JSON (validator-like)")
    schema_prompt = (
        "Return JSON ONLY with keys: is_sufficient ('yes'|'no'), feedback (string). "
        "No prose. Question: foo? Answer: bar."
    )
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[{"role": "user", "content": schema_prompt}],
        temperature=0,
    )
    content = resp.choices[0].message.content or ""
    print(f"Latency: {dt:.2f}s | Raw: {content}")
    try:
        parsed = json.loads(content)
        assert "is_sufficient" in parsed and "feedback" in parsed, "Missing keys"
    except Exception as e:
        raise AssertionError(f"JSON parse failed: {e}")

def test_planner_like(client, model: str):
    banner("4) Planner-like JSON plan")
    prompt = (
        "Create a JSON plan with fields id, description, depends_on (list) for: "
        "Plan a 2-day Da Nang trip from Hanoi, budget 10M VND."
    )
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    content = resp.choices[0].message.content or ""
    print(f"Latency: {dt:.2f}s | Raw: {content}")
    try:
        cleaned = strip_fences(content)
        plan = json.loads(cleaned)
        assert isinstance(plan, list), "Plan should be a list of tasks"
        assert all("id" in t and "description" in t and "depends_on" in t for t in plan), "Missing fields"
    except Exception as e:
        raise AssertionError(f"Plan JSON parse failed: {e}")

def test_synthesizer_like(client, model: str):
    banner("5) Synthesizer-like merge")
    tasks_str = """
--- START TASK ---
ID Task: task_1
Mô tả Task: Find top 2 Da Nang attractions
Kết quả Task: ["Ba Na Hills", "My Khe Beach"]
--- END TASK ---

--- START TASK ---
ID Task: task_2
Mô tả Task: Find best local food
Kết quả Task: ["Mi Quang", "Bun Cha Ca"]
--- END TASK ---
"""
    prompt = (
        "Combine the task results into a concise travel suggestion. "
        "No extra apologizing; be direct."
    )
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[
            {"role": "system", "content": "You merge task results for travel answers."},
            {"role": "user", "content": prompt},
            {"role": "user", "content": tasks_str},
        ],
        temperature=0.2,
    )
    content = resp.choices[0].message.content or ""
    print(f"Latency: {dt:.2f}s | Synthesized: {content}")
    assert content, "Empty synthesis"

def test_responder_tool_fidelity(client, model: str):
    banner("6) Responder-like tool fidelity")
    tool_spec = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get current weather for a city",
                "parameters": {
                    "type": "object",
                    "properties": {"city": {"type": "string"}},
                    "required": ["city"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Generic web search",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        },
    ]
    # Prompt should clearly demand weather to test correct tool selection
    msg = "What's the weather in Da Nang right now? Choose the most relevant tool."
    resp, dt = time_call(
        client.chat.completions.create,
        model=model,
        messages=[{"role": "user", "content": msg}],
        tools=tool_spec,
        tool_choice="auto",
        temperature=0,
    )
    calls = resp.choices[0].message.tool_calls
    print(f"Latency: {dt:.2f}s")
    print("Tool calls:", pretty(calls))
    assert calls, "No tool_calls returned"
    primary = calls[0].function
    assert primary.name == "get_weather", f"Expected get_weather, got {primary.name}"
    # Validate args shape
    args = json.loads(primary.arguments)
    assert "city" in args and args["city"], f"Missing/empty city in args: {args}"

def run_all(model: str, temperature: float):
    load_dotenv(override=True)
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise SystemExit("GROQ_API_KEY not set")

    client = Groq(api_key=api_key)

    tests = [
        test_reachability,
        test_tool_calling,
        test_structured_json,
        test_planner_like,
        test_synthesizer_like,
        test_responder_tool_fidelity,
    ]

    for t in tests:
        try:
            t(client, model)
            print("=> PASS")
        except AssertionError as e:
            print(f"=> FAIL: {e}")
        except Exception as e:
            print(f"=> ERROR: {type(e).__name__}: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="Groq model name, e.g., openai/gpt-oss-120b")
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()
    run_all(args.model, args.temperature)