from __future__ import annotations

import json
import re
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ALLOWED_TOOLS = {
    "launch",
    "list_available_pages",
    "navigate",
    "get_current_tab",
    "read_page_content",
    "scan_page_elements",
    "click_element",
    "input_text",
    "scroll_page",
    "open_chat",
    "send_chat_message",
}


class TaobaoError(RuntimeError):
    pass


@dataclass
class ToolResult:
    ok: bool
    payload: Dict[str, Any]
    raw_file: Path


class TaobaoNativeClient:
    def __init__(self, runner: str, source_app: str, evidence_dir: Path) -> None:
        self.runner = runner
        self.source_app = source_app
        self.evidence_dir = evidence_dir
        self.requests_dir = evidence_dir / "requests"
        self.results_dir = evidence_dir / "results"
        self.requests_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)

    def invoke(self, tool: str, arguments: Optional[Dict[str, Any]] = None) -> ToolResult:
        if tool not in ALLOWED_TOOLS:
            raise TaobaoError(f"tool '{tool}' is not in allowlist")

        args = dict(arguments or {})
        args["sourceApp"] = self.source_app

        nonce = uuid.uuid4().hex
        req_file = self.requests_dir / f"{tool}_{nonce}.json"
        out_file = self.results_dir / f"{tool}_{nonce}.json"
        req_payload = {"tool": tool, "arguments": args}
        req_file.write_text(json.dumps(req_payload, ensure_ascii=False), encoding="utf-8")

        cmd = [self.runner, "--request", str(req_file), "-o", str(out_file)]
        proc = subprocess.run(cmd, capture_output=True, text=True)

        if out_file.exists():
            payload = _read_json(out_file)
        else:
            payload = _try_parse_stdout(proc.stdout) or {
                "error": "missing result file",
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "returncode": proc.returncode,
            }

        ok = proc.returncode == 0 and "error" not in payload
        return ToolResult(ok=ok, payload=payload, raw_file=out_file)


def extract_order_ids(payload: Dict[str, Any], limit: int = 20) -> List[str]:
    txt = json.dumps(payload, ensure_ascii=False)
    candidates = []
    cur = []
    for ch in txt:
        if ch.isdigit():
            cur.append(ch)
        else:
            if 10 <= len(cur) <= 20:
                candidates.append("".join(cur))
            cur = []
    if 10 <= len(cur) <= 20:
        candidates.append("".join(cur))

    seen = set()
    uniq: List[str] = []
    for c in candidates:
        if c not in seen:
            uniq.append(c)
            seen.add(c)
        if len(uniq) >= limit:
            break
    return uniq


def extract_invoice_candidate_indexes(payload: Dict[str, Any]) -> List[int]:
    hits: List[int] = []
    keywords = ("申请开票", "开发票", "开票", "发票")
    blacklist = ("已开票", "开票成功", "不可开票")

    for obj in _walk(payload):
        if not isinstance(obj, dict):
            continue
        idx = obj.get("index")
        if not isinstance(idx, int):
            continue

        text = _concat_text_fields(obj)
        if not text:
            continue
        if any(b in text for b in blacklist):
            continue
        if any(k in text for k in keywords):
            hits.append(idx)

    # Fallback: some scan results only return a `dom` plain text block like:
    # [117] <div>申请开票</div>
    dom_text = _extract_dom_text(payload)
    if dom_text:
        for line in dom_text.splitlines():
            line = line.strip()
            if not line:
                continue
            if any(b in line for b in blacklist):
                continue
            if not any(k in line for k in keywords):
                continue
            m = re.search(r"\[(\d+)\]", line)
            if m:
                hits.append(int(m.group(1)))

    return sorted(set(hits))


def _walk(obj: Any) -> Iterable[Any]:
    stack = [obj]
    while stack:
        cur = stack.pop()
        yield cur
        if isinstance(cur, dict):
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)


def _concat_text_fields(d: Dict[str, Any]) -> str:
    buf = []
    for k, v in d.items():
        kl = str(k).lower()
        if isinstance(v, str) and any(t in kl for t in ("text", "label", "name", "title", "value", "content")):
            buf.append(v)
    return " ".join(buf)


def _extract_dom_text(payload: Dict[str, Any]) -> str:
    for obj in _walk(payload):
        if isinstance(obj, dict):
            dom = obj.get("dom")
            if isinstance(dom, str):
                return dom
    return ""


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _try_parse_stdout(stdout: str) -> Optional[Dict[str, Any]]:
    s = (stdout or "").strip()
    if not s:
        return None
    for line in reversed(s.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None
