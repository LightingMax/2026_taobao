from __future__ import annotations

import argparse
import json
import os
import signal
import time
from pathlib import Path
from typing import List

from .config import load_settings, write_example_config
from .workflows import list_recent_orders, run_once

_STOP = False


def _handle_stop(_sig, _frame) -> None:
    global _STOP
    _STOP = True


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="invoicebot", description="Taobao invoice automation bootstrap")
    sub = p.add_subparsers(dest="cmd", required=True)

    init_p = sub.add_parser("init", help="write example config")
    init_p.add_argument("--path", default="config.example.json")

    run_p = sub.add_parser("run-once", help="scan orders and attempt invoice click")
    run_p.add_argument("--config", default=None)
    run_p.add_argument("--order-id", action="append", default=[])
    run_p.add_argument("--dry-run", action="store_true")
    run_p.add_argument("--live-click", action="store_true")

    watch_p = sub.add_parser("watch", help="run periodically")
    watch_p.add_argument("--config", default=None)
    watch_p.add_argument("--minutes", type=int, default=None)
    watch_p.add_argument("--order-id", action="append", default=[])
    watch_p.add_argument("--dry-run", action="store_true")
    watch_p.add_argument("--live-click", action="store_true")

    doctor_p = sub.add_parser("doctor", help="check local environment")
    doctor_p.add_argument("--config", default=None)

    list_p = sub.add_parser("list-orders", help="list recent order ids from order page")
    list_p.add_argument("--config", default=None)
    list_p.add_argument("--limit", type=int, default=10)

    return p


def cmd_init(path: str) -> int:
    p = write_example_config(path)
    print(f"wrote example config: {p}")
    return 0


def _resolve_dry_run(args_dry_run: bool, args_live_click: bool, cfg_dry: bool) -> bool:
    if args_live_click:
        return False
    if args_dry_run:
        return True
    return cfg_dry


def cmd_run_once(config: str | None, order_ids: List[str], arg_dry_run: bool, arg_live_click: bool) -> int:
    settings = load_settings(config)
    settings.dry_run = _resolve_dry_run(arg_dry_run, arg_live_click, settings.dry_run)

    try:
        summary = run_once(settings, explicit_order_ids=order_ids or None)
        print(
            json.dumps(
                {
                    "run_id": summary.run_id,
                    "scanned_count": summary.scanned_count,
                    "click_success_count": summary.click_success_count,
                    "errors_count": summary.errors_count,
                    "dry_run": settings.dry_run,
                    "runtime_dir": str(settings.runtime_dir),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except Exception as e:  # noqa: BLE001
        print(
            json.dumps(
                {
                    "error": str(e),
                    "hint": "请先确认淘宝桌面版已启动且已登录，并可连接 cli-rpc.sock",
                    "runner": settings.taobao_runner,
                    "runtime_dir": str(settings.runtime_dir),
                },
                ensure_ascii=False,
            )
        )
        return 1


def cmd_watch(config: str | None, minutes: int | None, order_ids: List[str], arg_dry_run: bool, arg_live_click: bool) -> int:
    settings = load_settings(config)
    settings.dry_run = _resolve_dry_run(arg_dry_run, arg_live_click, settings.dry_run)
    if minutes:
        settings.interval_minutes = minutes

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    print(
        f"watching: interval={settings.interval_minutes}m dry_run={settings.dry_run} runtime={settings.runtime_dir}"
    )

    while not _STOP:
        try:
            summary = run_once(settings, explicit_order_ids=order_ids or None)
            print(
                json.dumps(
                    {
                        "run_id": summary.run_id,
                        "scanned_count": summary.scanned_count,
                        "click_success_count": summary.click_success_count,
                        "errors_count": summary.errors_count,
                        "dry_run": settings.dry_run,
                    },
                    ensure_ascii=False,
                )
            )
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"error": str(e)}, ensure_ascii=False))

        for _ in range(settings.interval_minutes * 60):
            if _STOP:
                break
            time.sleep(1)

    print("stopped")
    return 0


def cmd_doctor(config: str | None) -> int:
    settings = load_settings(config)
    runner = Path(os.path.expanduser(settings.taobao_runner))
    ok = runner.exists()
    payload = {
        "runner": str(runner),
        "runner_exists": ok,
        "runtime_dir": str(settings.runtime_dir),
        "runtime_dir_exists": settings.runtime_dir.exists(),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if ok else 2


def cmd_list_orders(config: str | None, limit: int) -> int:
    settings = load_settings(config)
    try:
        order_ids, evidence_file = list_recent_orders(settings, limit=limit)
        print(
            json.dumps(
                {
                    "count": len(order_ids),
                    "order_ids": order_ids,
                    "limit": limit,
                    "evidence_file": evidence_file,
                    "runtime_dir": str(settings.runtime_dir),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except Exception as e:  # noqa: BLE001
        print(
            json.dumps(
                {
                    "error": str(e),
                    "hint": "请先确认淘宝桌面版已启动且已登录，并可连接 cli-rpc.sock",
                    "runner": settings.taobao_runner,
                },
                ensure_ascii=False,
            )
        )
        return 1


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.cmd == "init":
        return cmd_init(args.path)
    if args.cmd == "run-once":
        return cmd_run_once(args.config, args.order_id, args.dry_run, args.live_click)
    if args.cmd == "watch":
        return cmd_watch(args.config, args.minutes, args.order_id, args.dry_run, args.live_click)
    if args.cmd == "doctor":
        return cmd_doctor(args.config)
    if args.cmd == "list-orders":
        return cmd_list_orders(args.config, args.limit)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
