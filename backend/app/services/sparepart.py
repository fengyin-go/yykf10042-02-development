"""备件管理领域服务：在通用台账之外，按规格汇总在途暂留、确认预留与可用量。

仓管确认的备料合计不得超过该规格可用量，因此备件台账需要把故障备料办理单
的实时占用一并展示，备料结果同步到库存待办。
"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.faultprep import FaultPrepService


class SparepartService(BaseModuleService):
    MODULE = "sparepart"
    ENTITY = "备件"
    OPERATION_TERM = "确认备件"
    ACTION_HOLD = None
    LIST_FIELDS = ["备件名称", "规格型号", "现有数量", "安全存量", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["备件名称", "规格型号", "现有数量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认备件": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def list_entries(self, *, filters=None, keyword=None, status=None,
                     page=1, size=20):
        items, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
        snapshot = FaultPrepService().stock_status()
        spec_rows = {row["规格型号"]: row for row in snapshot["specs"]}
        todos = snapshot["todos"]
        for item in items:
            stock = spec_rows.get(str(item.get("规格型号", "")))
            if stock is None:
                item["暂留占用"] = 0
                item["预留占用"] = 0
                item["可用数量"] = item.get("现有数量", 0) if item.get("status") == "已确认" else 0
                item["库存待办"] = ""
                continue
            item["暂留占用"] = stock["暂留占用"]
            item["预留占用"] = stock["预留占用"]
            item["可用数量"] = stock["可用数量"]
            item["库存待办"] = "；".join(
                f"{todo['待办类型']} {todo['办理单编号']}×{todo['数量']}"
                for todo in todos if todo["规格型号"] == item.get("规格型号")
            )
        total = len(items)
        start = (page - 1) * size
        return items[start:start + size], total
