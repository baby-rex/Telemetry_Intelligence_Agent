"""LLM agent with tool execution."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from openai import OpenAI

from src.agent.prompts import SYSTEM_PROMPT
from src.agent.tools_schema import TOOL_DEFINITIONS
from src.tools import queries as q

MAX_TOOL_JSON_CHARS = int(os.environ.get("MAX_TOOL_JSON_CHARS", "6000"))
MAX_HISTORY_MESSAGES = int(os.environ.get("MAX_HISTORY_MESSAGES", "10"))


def _normalize_iso(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    if "T" not in text and re.match(r"^\d{4}-\d{2}-\d{2}\s+\d", text):
        text = text.replace(" ", "T", 1)
    if not text.endswith("Z") and "+" not in text:
        if len(text) == 16:
            text += ":00"
        text += "Z"
    return text


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = _normalize_iso(value)
    text = normalized.replace("Z", "+00:00") if normalized else ""
    return datetime.fromisoformat(text)


def _window_from_args(args: dict[str, Any]) -> tuple[datetime, datetime]:
    if args.get("start_iso") and args.get("end_iso"):
        start = _parse_iso(str(args["start_iso"]))
        end = _parse_iso(str(args["end_iso"]))
        if not start or not end:
            raise ValueError("Invalid start_iso or end_iso")
        return start, end
    hours = float(args.get("hours_back", 1.0))
    return q.default_recent_window(hours)


def _safe_parse_arguments(raw: str | None) -> dict[str, Any]:
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    # Groq/Llama sometimes emits non-JSON; try to extract a JSON object
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _compact_tool_result(name: str, result: Any) -> Any:
    if name == "get_logs" and isinstance(result, dict):
        logs = result.get("logs", [])
        if len(logs) > 20:
            result = {**result, "logs": logs[:20], "truncated": len(logs) - 20}
    if name == "get_top_errors" and isinstance(result, dict):
        errors = result.get("errors", [])
        if len(errors) > 8:
            result = {**result, "errors": errors[:8], "truncated": len(errors) - 8}
    return result


def _serialize_tool_result(name: str, result: Any) -> str:
    result = _compact_tool_result(name, result)
    text = json.dumps(result, default=str)
    if len(text) <= MAX_TOOL_JSON_CHARS:
        return text
    return json.dumps(
        {
            "truncated": True,
            "preview": text[:MAX_TOOL_JSON_CHARS],
            "hint": "Result too large; ask a narrower question or use get_trace with a specific trace_id.",
        }
    )


def execute_tool(name: str, arguments: dict[str, Any]) -> Any:
    if name == "describe_data_bounds":
        return q.describe_data_bounds()
    if name == "get_services_health":
        start, end = _window_from_args(arguments)
        return q.get_services_health(start, end)
    if name == "get_service_span_health":
        start, end = _window_from_args(arguments)
        service = arguments.get("service")
        if not service:
            raise ValueError("service is required")
        return q.get_service_span_health(start, end, service)
    if name == "get_service_metrics":
        start, end = _window_from_args(arguments)
        return q.get_service_metrics(start, end, service=arguments.get("service"))
    if name == "get_flow_latency":
        start, end = _window_from_args(arguments)
        flow = arguments.get("flow")
        if not flow:
            raise ValueError("flow is required (checkout or listing)")
        result = q.get_flow_latency(flow, start, end)
        baseline_hours = arguments.get("compare_baseline_hours")
        if baseline_hours:
            duration = end - start
            baseline_end = start
            baseline_start = baseline_end - duration
            bounds = q.describe_data_bounds()
            if baseline_start < bounds["spans"]["min_time"]:
                baseline_start = bounds["spans"]["min_time"]
            result["baseline"] = q.get_flow_latency(flow, baseline_start, baseline_end)
            result["within_normal_latency"] = (
                result["latency_ms"]["p99"] is not None
                and result["baseline"]["latency_ms"]["p99"] is not None
                and result["latency_ms"]["p99"]
                <= result["baseline"]["latency_ms"]["p99"] * 2
            )
        return result
    if name == "get_top_errors":
        start, end = _window_from_args(arguments)
        return q.get_top_errors(
            start,
            end,
            service=arguments.get("service"),
            limit=min(int(arguments.get("limit", 10)), 15),
        )
    if name == "search_incidents":
        start = _parse_iso(arguments.get("start_iso")) if arguments.get("start_iso") else None
        end = _parse_iso(arguments.get("end_iso")) if arguments.get("end_iso") else None
        return q.search_incidents(start, end)
    if name == "get_trace":
        if arguments.get("compact", True):
            return q.get_trace_summary(arguments["trace_id"])
        return q.get_trace(arguments["trace_id"])
    if name == "get_logs":
        if arguments.get("trace_id") and not arguments.get("start_iso"):
            bounds = q.describe_data_bounds()
            start = bounds["spans"]["min_time"]
            end = bounds["spans"]["max_time"] + timedelta(hours=1)
        else:
            start, end = _window_from_args(arguments)
        return q.get_logs(
            start,
            end,
            trace_id=arguments.get("trace_id"),
            service=arguments.get("service"),
            severity=arguments.get("severity"),
            limit=min(int(arguments.get("limit", 30)), 30),
        )
    if name == "run_rca":
        if arguments.get("auto_latest"):
            return q.run_rca(auto_latest=True)
        start = _parse_iso(arguments.get("start_iso"))
        end = _parse_iso(arguments.get("end_iso"))
        if not start or not end:
            return q.run_rca(auto_latest=True)
        return q.run_rca(start=start, end=end)
    raise ValueError(f"Unknown tool: {name}")


class TelemetryAgent:
    def __init__(self) -> None:
        api_key = os.environ.get("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("LLM_API_KEY environment variable is required")
        base_url = os.environ.get("LLM_BASE_URL")
        self.client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def _trim_history(self) -> None:
        if len(self.messages) <= MAX_HISTORY_MESSAGES:
            return
        system = self.messages[0]
        rest = self.messages[-(MAX_HISTORY_MESSAGES - 1) :]
        self.messages = [system, *rest]

    def chat(self, user_text: str, max_tool_rounds: int = 8) -> str:
        self.messages.append({"role": "user", "content": user_text})
        self._trim_history()

        for attempt in range(max_tool_rounds):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=self.messages,
                    tools=TOOL_DEFINITIONS,
                    tool_choice="auto",
                    temperature=0.2,
                )
            except Exception as exc:
                err = str(exc)
                if "413" in err or "too large" in err.lower():
                    self.reset()
                    return (
                        "Conversation was too long for the model limit. "
                        "I reset the chat — please ask again (use /reset after long RCA sessions). "
                        "For incidents, ask: 'Run RCA on 2026-05-26 14:00 to 14:45 UTC'."
                    )
                if "tool_use_failed" in err and attempt < max_tool_rounds - 1:
                    self.messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Use exactly ONE tool call with valid JSON arguments. "
                                "Dates must be ISO8601 like 2026-05-26T14:00:00Z."
                            ),
                        }
                    )
                    continue
                raise

            msg = response.choices[0].message
            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content or "",
            }
            if msg.tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            self.messages.append(assistant_entry)

            if not msg.tool_calls:
                return msg.content or ""

            for tc in msg.tool_calls:
                fn = tc.function.name
                args = _safe_parse_arguments(tc.function.arguments)
                try:
                    result = execute_tool(fn, args)
                except Exception as exc:
                    result = {"error": str(exc)}
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": _serialize_tool_result(fn, result),
                    }
                )
            self._trim_history()

        return "I reached the maximum tool-call limit. Please ask a more specific question."

    def reset(self) -> None:
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
