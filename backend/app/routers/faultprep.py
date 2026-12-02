"""故障备料专用接口。

通用资源路由仍承担列表/详情/导出，本路由补齐备料领域独有的动作语义：
逐规格货况、库存待办、草稿改件、带参数的暂留/出工、以及到期清理。
路由先于通用资源路由注册，固定路径不会被 /api/{module} 动态段抢占。
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.schemas import ActionResult, EntryPayload, PageResult
from app.services.faultprep import FaultPrepService

router = APIRouter(prefix="/api/faultprep", tags=["故障备料"])
service = FaultPrepService()


class UpdatePayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class ActionWithValuesPayload(BaseModel):
    action: str
    remark: str | None = None
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("/stock/status", response_model=dict)
def stock_status() -> dict[str, Any]:
    """逐规格货况：现有量、暂留/预留占用、可用量，以及库存待办与占用明细。"""
    return service.stock_status()


@router.get("", response_model=PageResult[dict])
def list_preps(
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    size: int = 200,
) -> PageResult[dict]:
    items, total = service.list_entries(keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/export")
def export_preps() -> StreamingResponse:
    items, _ = service.list_entries(page=1, size=1_000_000)
    output = io.StringIO()
    output.write("﻿")
    writer = csv.writer(output, lineterminator="\n")
    columns = [*service.LIST_FIELDS, "status", "占用数量", "可用数量", "差额数量",
               "暂留到期时间", "出工预约", "出工预约状态"]
    writer.writerow(["id", *columns])
    for item in items:
        writer.writerow([item.get("id"), *(item.get(field, "") for field in columns)])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="faultprep.csv"'},
    )


@router.get("/{entry_id}", response_model=dict)
def get_prep(entry_id: int) -> dict[str, Any]:
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(
            status_code=404, detail=f"故障备料办理单 {entry_id} 不存在或已归档")
    return entry


@router.post("", response_model=ActionResult)
def create_prep(payload: EntryPayload) -> ActionResult:
    entry, missing, message = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message=message, entry=entry)


@router.patch("/{entry_id}", response_model=ActionResult)
def update_prep(entry_id: int, payload: UpdatePayload) -> ActionResult:
    entry, message = service.update_draft(entry_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{entry_id}/actions", response_model=ActionResult)
def prep_action(entry_id: int, payload: ActionWithValuesPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip(), payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/sweep/expired", response_model=ActionResult)
def sweep_expired() -> ActionResult:
    """清理已到期、尚未转正式预留的暂留，释放占用并取消关联出工预约。"""
    expired = service.sweep_expired()
    if not expired:
        return ActionResult(ok=True, message="没有到期未兑现的暂留")
    codes = "、".join(str(row.get("办理单编号")) for row in expired)
    return ActionResult(
        ok=True,
        message=f"已过期 {len(expired)} 份办理单（{codes}），占用已释放、出工预约已取消",
        entry={"expired": expired},
    )
