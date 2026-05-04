from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

DEFAULT_RUNNER = "~/Library/Application Support/taobao/cli/taobao-runner"


@dataclass
class Settings:
    source_app: str
    taobao_runner: str
    runtime_dir: Path
    interval_minutes: int
    scan_days: int
    dry_run: bool


DEFAULT_CONFIG: Dict[str, Any] = {
    "source_app": "invoicebot",
    "taobao_runner": DEFAULT_RUNNER,
    "runtime_dir": "./runtime",
    "interval_minutes": 30,
    "scan_days": 30,
    "dry_run": True,
}


def load_settings(config_path: str | None) -> Settings:
    cfg = dict(DEFAULT_CONFIG)
    if config_path:
        file_cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
        cfg.update(file_cfg)

    runtime_dir = Path(cfg["runtime_dir"]).expanduser().resolve()
    runtime_dir.mkdir(parents=True, exist_ok=True)

    runner = os.path.expanduser(str(cfg["taobao_runner"]))

    return Settings(
        source_app=str(cfg["source_app"]),
        taobao_runner=runner,
        runtime_dir=runtime_dir,
        interval_minutes=int(cfg["interval_minutes"]),
        scan_days=int(cfg["scan_days"]),
        dry_run=bool(cfg["dry_run"]),
    )


def write_example_config(path: str = "config.example.json") -> Path:
    p = Path(path).resolve()
    if p.exists():
        return p
    p.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
    return p
