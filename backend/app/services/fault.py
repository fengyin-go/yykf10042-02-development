"""故障上报领域服务：确认故障后检查关联巡检报告，触发部件消耗警告。

故障缺件附注原本只写名称，这里补上按规格的备料办理情况，让维修班组和仓管
都能看到每张故障单是否已有暂留/预留、还缺多少件。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.faultprep import FaultPrepService
from app.store import store


class FaultService(BaseModuleService):
    MODULE = "fault"
    ENTITY = "故障上报"
    OPERATION_TERM = "确认故障"
    LIST_FIELDS = ["故障时间", "故障现象", "影响范围", "紧急程度", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["故障时间", "故障现象", "影响范围"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认故障": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def list_entries(self, *, filters=None, keyword=None, status=None,
                     page=1, size=20):
        items, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
        prep_service = FaultPrepService()
        preps, _ = prep_service.list_entries(page=1, size=1_000_000)
        for item in items:
            code = str(item.get("登记编号", ""))
            linked = [row for row in preps if row.get("故障编号") == code]
            item["备料办理单数"] = len(linked)
            item["备料状态"] = "；".join(
                f"{row.get('办理单编号')} {row.get('规格型号')}"
                f"×{row.get('需求件数')}（{row.get('status')}）"
                for row in linked
            )
        total = len(items)
        start = (page - 1) * size
        return items[start:start + size], total

    def related_inspections(self) -> list[dict[str, Any]]:
        """查找有异常的已确认巡检报告。"""
        return [r for r in store.rows("inspection")
                if int(r.get("异常项数", 0)) > 0 and r.get("status") == "已确认"]

    def low_spare_warning(self) -> list[str]:
        """查找部件现有量低于安全储备量的项。"""
        spare_rows = store.rows("sparepart")
        warnings = []
        for s in spare_rows:
            if s.get("status") == "已确认":
                qty = int(s.get("现有数量", 0))
                safety = int(s.get("安全存量", 0))
                if qty < safety:
                    warnings.append(s.get("备件名称", "未知"))
        return warnings

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if target == "已确认":
            low = self.low_spare_warning()
            if low:
                entry["附注"] = f"{entry.get('附注','')} [部件不足: {','.join(low)}]"
            entry["abnormal"] = True
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        return entry, f"{self.ENTITY}已{action}"
