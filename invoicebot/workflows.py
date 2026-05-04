from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from .config import Settings
from .store import AttemptRecord, Ledger
from .tb_client import (
    TaobaoError,
    TaobaoNativeClient,
    extract_invoice_candidate_indexes,
    extract_order_ids,
)


@dataclass
class RunSummary:
    run_id: str
    scanned_count: int
    click_success_count: int
    errors_count: int


def run_once(settings: Settings, explicit_order_ids: List[str] | None = None) -> RunSummary:
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    run_dir = settings.runtime_dir / "evidence" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    ledger = Ledger(settings.runtime_dir / "ledger.db")
    ledger.create_run(run_id)

    client = TaobaoNativeClient(
        runner=settings.taobao_runner,
        source_app=settings.source_app,
        evidence_dir=run_dir,
    )

    scanned_count = 0
    click_success_count = 0
    errors_count = 0

    try:
        _ = client.invoke("launch", {})
        _ = client.invoke("navigate", {"page": "order"})

        order_ids = explicit_order_ids or _discover_orders(client)
        scanned_count = len(order_ids)

        for oid in order_ids:
            try:
                status, detail, evidence_file = _attempt_invoice_click(client, oid, settings.dry_run)
                if status == "success":
                    click_success_count += 1
                if status == "error":
                    errors_count += 1
                ledger.add_attempt(
                    AttemptRecord(
                        run_id=run_id,
                        order_id=oid,
                        action="attempt_click_invoice",
                        status=status,
                        detail=detail,
                        evidence_file=evidence_file,
                    )
                )
            except Exception as e:  # noqa: BLE001
                errors_count += 1
                ledger.add_attempt(
                    AttemptRecord(
                        run_id=run_id,
                        order_id=oid,
                        action="attempt_click_invoice",
                        status="error",
                        detail=str(e),
                        evidence_file="",
                    )
                )

        ledger.finish_run(
            run_id=run_id,
            status="ok" if errors_count == 0 else "partial_error",
            scanned_count=scanned_count,
            click_success_count=click_success_count,
            errors_count=errors_count,
        )
    except Exception as e:  # noqa: BLE001
        ledger.finish_run(
            run_id=run_id,
            status="failed",
            scanned_count=scanned_count,
            click_success_count=click_success_count,
            errors_count=errors_count + 1,
            note=str(e),
        )
        raise

    return RunSummary(
        run_id=run_id,
        scanned_count=scanned_count,
        click_success_count=click_success_count,
        errors_count=errors_count,
    )


def list_recent_orders(settings: Settings, limit: int = 10) -> tuple[List[str], str]:
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    run_dir = settings.runtime_dir / "evidence" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    client = TaobaoNativeClient(
        runner=settings.taobao_runner,
        source_app=settings.source_app,
        evidence_dir=run_dir,
    )

    _ = client.invoke("launch", {})
    nav_res = client.invoke("navigate", {"page": "order"})
    if not nav_res.ok:
        raise TaobaoError(f"navigate(order) failed: {nav_res.payload}")

    read_res = client.invoke("read_page_content", {"maxLength": 20000})
    if not read_res.ok:
        raise TaobaoError(f"read_page_content failed: {read_res.payload}")

    order_ids = extract_order_ids(read_res.payload, limit=max(1, min(limit, 100)))
    return order_ids, str(read_res.raw_file)


def _discover_orders(client: TaobaoNativeClient) -> List[str]:
    read_res = client.invoke("read_page_content", {"maxLength": 20000})
    if not read_res.ok:
        raise TaobaoError(f"read_page_content failed: {read_res.payload}")
    order_ids = extract_order_ids(read_res.payload, limit=30)
    return order_ids


def _attempt_invoice_click(client: TaobaoNativeClient, order_id: str, dry_run: bool) -> tuple[str, str, str]:
    nav_res = client.invoke("navigate", {"page": "order", "searchKey": order_id})
    if not nav_res.ok:
        return "error", f"navigate/order search failed: {nav_res.payload}", str(nav_res.raw_file)

    scan_res = client.invoke("scan_page_elements", {"filter": "开票"})
    if not scan_res.ok:
        scan_res = client.invoke("scan_page_elements", {"filter": "发票"})

    if not scan_res.ok:
        return "error", f"scan failed: {scan_res.payload}", str(scan_res.raw_file)

    indexes = extract_invoice_candidate_indexes(scan_res.payload)
    if not indexes:
        return "no_entry", "no invoice entry found", str(scan_res.raw_file)

    idx = indexes[0]
    if dry_run:
        return "success", f"dry-run matched invoice element index={idx}", str(scan_res.raw_file)

    click_res = client.invoke("click_element", {"index": idx})
    if not click_res.ok:
        return "error", f"click failed index={idx}: {click_res.payload}", str(click_res.raw_file)
    return "success", f"clicked invoice element index={idx}", str(click_res.raw_file)


def default_from_date(scan_days: int) -> str:
    return (datetime.now() - timedelta(days=scan_days)).date().isoformat()
