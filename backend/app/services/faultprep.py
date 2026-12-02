"""故障备料办理单领域服务。

围绕"同一规格的最后一件料"建立可过期的占用模型：

- 申请暂留：正式确认前先把料暂留在途，暂留同样占用可用量，到期自动释放；
- 确认预留：备件管理凭办理单做正式预留，确认合计不得超过该规格可用量；
- 正式领料：再次核验在途暂留/预留是否还占料，确认后才实际扣减备件库存；
- 取消：只退回本办理单自己占用的数量，不动其他单；
- 出工预约：维修班组按受理结果预约出工，暂留过期时预约一并取消。

所有写操作都在 store 的 IMMEDIATE 事务内完成，F12/F13 两个仓管同时提交时
SQLite 写锁会把事务串行化，先提交者占住最后一件，后提交者拿到的是已更新的
快照，校验可用量时必然失败，因此只有一单能确认成功。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 暂留默认有效期；到期后未转成正式预留即释放占用。
DEFAULT_HOLD_TTL = timedelta(hours=4)
HOLD_STATUS = "待暂留回复"
RESERVED_STATUS = "已预留"
DONE_STATUS = "已领料"
CANCEL_STATUS = "已取消"
EXPIRED_STATUS = "已过期"
DRAFT_STATUS = "草稿"


def _now() -> datetime:
    return datetime.now()


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class FaultPrepService(BaseModuleService):
    MODULE = "faultprep"
    ENTITY = "故障备料办理单"
    OPERATION_TERM = "确认预留"
    LIST_FIELDS = [
        "办理单编号", "故障编号", "备件名称", "规格型号", "需求件数",
        "申请人", "受理班组", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["故障编号", "规格型号", "需求件数"]
    STATUS_ORDER = ["草稿", "待暂留回复", "已预留", "已领料", "已取消", "已过期"]
    ACTION_RULES = {
        "申请暂留": "待暂留回复",
        "确认预留": "已预留",
        "正式领料": "已领料",
        "取消办理": "已取消",
        "预约出工": "待暂留回复",
        "登记过期": "已过期",
    }

    # ------------------------------------------------------------------ 查询

    def list_entries(self, *, filters=None, keyword=None, status=None,
                     page=1, size=20):
        with store.edit(self.MODULE):
            self._sweep_expired_locked()
            rows = [dict(row) for row in store.rows(self.MODULE)]
        for row in rows:
            self._annotate(row)
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows
                    if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int):
        with store.edit(self.MODULE):
            self._sweep_expired_locked()
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None
            entry = dict(entry)
        self._annotate(entry)
        return entry

    # ------------------------------------------------------------------ 登记

    def create_entry(self, values):
        with store.edit(["faultprep", "fault", "sparepart"]):
            self._sweep_expired_locked()
            rows = store.rows(self.MODULE)
            entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
            entry.update({field: values.get(field) for field in self.LIST_FIELDS})

            fault = self._find_fault(values.get("故障编号"))
            if fault is not None:
                entry["故障编号"] = fault.get("登记编号")
                if not entry.get("受理班组"):
                    entry["受理班组"] = fault.get("负责人", "")
                if not entry.get("申请人"):
                    entry["申请人"] = fault.get("负责人", "")
                if not entry.get("备件名称"):
                    entry["备件名称"] = fault.get("附注", "")
            if not entry.get("办理单编号"):
                entry["办理单编号"] = f"FP-{entry['id']:04d}"
            if not entry.get("登记编号"):
                entry["登记编号"] = entry["办理单编号"]

            qty = _to_int(entry.get("需求件数"))
            if qty <= 0:
                return None, ["需求件数"], "需求件数必须为正整数"
            entry["需求件数"] = qty
            # 未填写或关联故障未命中的文本字段统一为空串，避免把 None 带进视图。
            for field in ("备件名称", "申请人", "受理班组", "负责人", "附注"):
                if entry.get(field) is None:
                    entry[field] = ""
            entry["占用数量"] = 0
            entry["已领数量"] = 0
            entry["暂留到期时间"] = ""
            entry["出工预约"] = ""
            entry["出工预约状态"] = ""
            entry["status"] = DRAFT_STATUS
            entry["pending"] = True
            entry["abnormal"] = False
            rows.append(entry)

            snapshot = self._stock_snapshot_locked()
            spec = entry["规格型号"]
            stock = self._spec_map(snapshot).get(spec)
            on_hand = stock["现有数量"] if stock else 0
            available = stock["可用数量"] if stock else 0
            short = max(0, qty - available)
            if stock is None:
                message = (
                    f"办理单 {entry['办理单编号']} 已登记为草稿：备件管理中找不到"
                    f"规格 {spec} 的已确认备件，缺 {qty} 件，暂不占用库存"
                )
            elif short:
                message = (
                    f"办理单 {entry['办理单编号']} 已登记为草稿：规格 {spec} "
                    f"现有 {on_hand} 件、可用 {available} 件，需求 {qty} 件，"
                    f"尚缺 {short} 件，暂不占用库存"
                )
            else:
                message = (
                    f"办理单 {entry['办理单编号']} 已登记为草稿：规格 {spec} "
                    f"可用 {available} 件，可全额办理 {qty} 件"
                )
            created = dict(entry)
        self._annotate(created)
        return created, [], message

    def update_draft(self, entry_id: int, values):
        """草稿阶段调整需求件数等信息，不产生任何占用。"""
        with store.edit(self.MODULE):
            self._sweep_expired_locked()
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if entry["status"] != DRAFT_STATUS:
                return None, f"办理单已进入{entry['status']}，不能再改需求，请先取消后重办"
            for field in ("备件名称", "规格型号", "受理班组", "申请人", "附注"):
                if values.get(field) is not None:
                    entry[field] = values.get(field)
            if values.get("需求件数") is not None:
                qty = _to_int(values.get("需求件数"))
                if qty <= 0:
                    return None, "需求件数必须为正整数"
                entry["需求件数"] = qty
            updated = dict(entry)
        self._annotate(updated)
        return updated, "办理单草稿已更新"

    # ------------------------------------------------------------------ 动作

    def run_action(self, entry_id: int, action: str, values: dict | None = None):
        values = values or {}
        with store.edit(["faultprep", "sparepart"]):
            self._sweep_expired_locked()
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if action not in self.ACTION_RULES:
                return None, f"动作「{action}」不属于故障备料可执行范围"

            if action == "申请暂留":
                result = self._apply_hold(entry, values)
            elif action == "确认预留":
                result = self._confirm_reservation(entry)
            elif action == "正式领料":
                result = self._pickup(entry)
            elif action == "取消办理":
                result = self._cancel(entry)
            elif action == "登记过期":
                result = self._expire_one(entry)
            elif action == "预约出工":
                result = self._book_dispatch(entry, values)
            else:  # pragma: no cover - ACTION_RULES 已限定
                return None, f"动作「{action}」暂不支持"
            if result[0] is None:
                return result
            snapshot = dict(entry)
        self._annotate(snapshot)
        return snapshot, result[1]

    def _apply_hold(self, entry, values):
        if entry["status"] != DRAFT_STATUS:
            return None, f"当前状态为{entry['status']}，只有草稿办理单可以申请暂留"
        qty = _to_int(entry.get("需求件数"))
        snapshot = self._stock_snapshot_locked()
        stock = self._spec_map(snapshot).get(entry["规格型号"])
        available = stock["可用数量"] if stock else 0
        if stock is None:
            return None, (
                f"规格 {entry['规格型号']} 在备件管理中没有已确认备件，"
                f"缺 {qty} 件，无法暂留"
            )
        if available < qty:
            return None, (
                f"规格 {entry['规格型号']} 可用量不足：现有 {stock['现有数量']} 件、"
                f"已占用 {stock['占用合计']} 件、可用 {available} 件，"
                f"本次申请 {qty} 件，尚缺 {qty - available} 件"
            )
        explicit = _parse_ts(values.get("暂留到期时间"))
        expiry = explicit or (_now() + DEFAULT_HOLD_TTL)
        entry["status"] = HOLD_STATUS
        entry["占用数量"] = qty
        entry["暂留到期时间"] = expiry.isoformat(timespec="minutes")
        entry["pending"] = True
        entry["abnormal"] = False
        return entry, (
            f"已为办理单 {entry['办理单编号']} 暂留 {entry['规格型号']} {qty} 件，"
            f"到期时间 {entry['暂留到期时间']}；到期未确认预留将自动释放"
        )

    def _confirm_reservation(self, entry):
        if entry["status"] not in (DRAFT_STATUS, HOLD_STATUS):
            return None, f"当前状态为{entry['status']}，不能确认预留"
        qty = _to_int(entry.get("需求件数"))
        snapshot = self._stock_snapshot_locked()
        stock = self._spec_map(snapshot).get(entry["规格型号"])
        # 本单自己的暂留已经算在占用里，确认时要扣除，避免重复计数。
        own_hold = entry["占用数量"] if entry["status"] == HOLD_STATUS else 0
        other_occupied = (stock["占用合计"] - own_hold) if stock else 0
        available_for_confirm = (stock["现有数量"] - other_occupied) if stock else 0
        if stock is None or available_for_confirm < qty:
            on_hand = stock["现有数量"] if stock else 0
            return None, (
                f"规格 {entry['规格型号']} 可用量不足：现有 {on_hand} 件、"
                f"其他办理单已占用 {other_occupied} 件，本单确认 {qty} 件超出可用量，"
                f"尚缺 {qty - available_for_confirm} 件；该料可能已被另一单领走"
            )
        entry["status"] = RESERVED_STATUS
        entry["占用数量"] = qty
        entry["pending"] = True
        entry["abnormal"] = False
        return entry, (
            f"备件管理已凭办理单 {entry['办理单编号']} 确认预留 "
            f"{entry['规格型号']} {qty} 件，备料结果已同步到库存待办"
        )

    def _pickup(self, entry):
        if entry["status"] != RESERVED_STATUS:
            return None, (
                f"当前状态为{entry['status']}，只有已预留办理单可以正式领料；"
                f"在途暂留需先确认预留"
            )
        qty = _to_int(entry.get("占用数量"))
        snapshot = self._stock_snapshot_locked()
        stock = self._spec_map(snapshot).get(entry["规格型号"])
        # 本单预留已计入占用，判断库存能否兑现要看扣除本单后的口径。
        other_occupied = (stock["占用合计"] - qty) if stock else 0
        if stock is None or stock["现有数量"] - other_occupied < qty:
            return None, (
                f"规格 {entry['规格型号']} 库存已变动，无法领料 {qty} 件，"
                f"请重新核对暂留/预留是否仍占料"
            )
        # 实际扣减备件管理中同规格的已确认记录，按记录依次出账。
        remaining = qty
        for spare in store.rows("sparepart"):
            if remaining <= 0:
                break
            if spare.get("status") != "已确认":
                continue
            if spare.get("规格型号") != entry["规格型号"]:
                continue
            hand = _to_int(spare.get("现有数量"))
            take = min(hand, remaining)
            if take <= 0:
                continue
            spare["现有数量"] = hand - take
            remaining -= take
        if remaining > 0:
            return None, (
                f"规格 {entry['规格型号']} 实物库存不足，仍差 {remaining} 件，"
                f"预留未能兑现"
            )
        entry["status"] = DONE_STATUS
        entry["已领数量"] = qty
        entry["占用数量"] = 0
        entry["暂留到期时间"] = ""
        entry["pending"] = False
        entry["abnormal"] = False
        return entry, (
            f"办理单 {entry['办理单编号']} 已正式领料 {entry['规格型号']} {qty} 件，"
            f"备件库存已扣减并同步库存待办"
        )

    def _cancel(self, entry):
        if entry["status"] in (DONE_STATUS, CANCEL_STATUS, EXPIRED_STATUS):
            return None, f"办理单已{entry['status']}，无需取消"
        released = _to_int(entry.get("占用数量"))
        entry["status"] = CANCEL_STATUS
        # 只退回本办理单自己占用的数量：直接把本单占用清零即可，
        # 其他办理单的暂留/预留不受影响。
        entry["占用数量"] = 0
        entry["暂留到期时间"] = ""
        entry["出工预约"] = ""
        entry["出工预约状态"] = ""
        entry["pending"] = False
        entry["abnormal"] = True
        return entry, (
            f"办理单 {entry['办理单编号']} 已取消，退回本单占用的 "
            f"{entry['规格型号']} {released} 件，其他办理单占用不变"
        )

    def _expire_one(self, entry):
        if entry["status"] != HOLD_STATUS:
            return None, f"办理单状态为{entry['status']}，没有可过期的在途暂留"
        return self._expire_entry(entry)

    def _book_dispatch(self, entry, values):
        if entry["status"] not in (HOLD_STATUS, RESERVED_STATUS):
            return None, (
                f"办理单状态为{entry['status']}，需先申请暂留或确认预留，"
                f"维修班组才能预约出工"
            )
        plan_time = str(values.get("出工预约") or "").strip()
        if not plan_time:
            return None, "请填写计划出工时间后再预约出工"
        entry["出工预约"] = plan_time
        entry["出工预约状态"] = "已预约"
        return entry, (
            f"已按办理单 {entry['办理单编号']} 的受理结果为 {entry.get('受理班组', '维修班组')} "
            f"预约 {plan_time} 出工；若暂留过期，该预约同步取消"
        )

    # ------------------------------------------------------------ 过期/盘点

    def sweep_expired(self):
        """供路由调用：独立事务里清理到期未兑现的暂留。"""
        with store.edit(self.MODULE):
            expired = self._sweep_expired_locked()
        return expired

    def _sweep_expired_locked(self):
        """事务内执行：暂留到期 → 释放占用、取消尚未兑现的出工预约。"""
        now = _now()
        expired = []
        for entry in store.rows(self.MODULE):
            if entry["status"] != HOLD_STATUS:
                continue
            expiry = _parse_ts(entry.get("暂留到期时间"))
            if expiry is not None and expiry <= now:
                self._expire_entry(entry)
                expired.append(dict(entry))
        return expired

    @staticmethod
    def _expire_entry(entry):
        entry["status"] = EXPIRED_STATUS
        entry["占用数量"] = 0
        entry["暂留到期时间"] = ""
        # 申请过期会取消这份尚未兑现的安排。
        entry["出工预约状态"] = "已取消（暂留过期）" if entry.get("出工预约") else ""
        entry["pending"] = False
        entry["abnormal"] = True
        return entry

    def stock_status(self):
        """逐规格货况视图 + 库存待办，供仓管与备件管理页面使用。"""
        with store.edit(self.MODULE):
            self._sweep_expired_locked()
            snapshot = self._stock_snapshot_locked()
        return snapshot

    def _stock_snapshot_locked(self):
        prep_rows = store.rows(self.MODULE)
        spare_rows = [
            row for row in store.rows("sparepart") if row.get("status") == "已确认"
        ]
        specs: dict[str, dict[str, Any]] = {}
        for spare in spare_rows:
            spec = str(spare.get("规格型号", "")).strip()
            if not spec:
                continue
            bucket = specs.setdefault(spec, {
                "规格型号": spec,
                "备件名称": spare.get("备件名称", ""),
                "on_hand": 0,
                "hold_qty": 0,
                "reserved_qty": 0,
                "spare_ids": [],
            })
            bucket["on_hand"] += _to_int(spare.get("现有数量"))
            bucket["spare_ids"].append(spare.get("id"))

        occupations: list[dict[str, Any]] = []
        todos: list[dict[str, Any]] = []
        for order in prep_rows:
            spec = str(order.get("规格型号", "")).strip()
            bucket = specs.setdefault(spec, {
                "规格型号": spec,
                "备件名称": order.get("备件名称", ""),
                "on_hand": 0,
                "hold_qty": 0,
                "reserved_qty": 0,
                "spare_ids": [],
            })
            qty = _to_int(order.get("占用数量"))
            if order["status"] == HOLD_STATUS:
                bucket["hold_qty"] += qty
                kind = "在途暂留"
            elif order["status"] == RESERVED_STATUS:
                bucket["reserved_qty"] += qty
                kind = "确认预留"
            else:
                continue
            occupation = {
                "办理单编号": order.get("办理单编号"),
                "故障编号": order.get("故障编号"),
                "规格型号": spec,
                "占用类型": kind,
                "占用数量": qty,
                "暂留到期时间": order.get("暂留到期时间", ""),
                "出工预约状态": order.get("出工预约状态", ""),
            }
            occupations.append(occupation)
            todos.append({
                "规格型号": spec,
                "办理单编号": order.get("办理单编号"),
                "故障编号": order.get("故障编号"),
                "待办类型": "暂留待确认" if kind == "在途暂留" else "预留待领料",
                "数量": qty,
            })

        spec_rows = []
        for spec, bucket in specs.items():
            occupied = bucket["hold_qty"] + bucket["reserved_qty"]
            spec_rows.append({
                "规格型号": spec,
                "备件名称": bucket["备件名称"],
                "现有数量": bucket["on_hand"],
                "暂留占用": bucket["hold_qty"],
                "预留占用": bucket["reserved_qty"],
                "占用合计": occupied,
                "可用数量": bucket["on_hand"] - occupied,
                "关联备件记录": bucket["spare_ids"],
            })
        spec_rows.sort(key=lambda row: row["规格型号"])
        return {"specs": spec_rows, "occupations": occupations, "todos": todos}

    # ------------------------------------------------------------------ 辅助

    @staticmethod
    def _spec_map(snapshot):
        return {row["规格型号"]: row for row in snapshot["specs"]}

    def _find_fault(self, fault_code):
        if not fault_code:
            return None
        return next(
            (row for row in store.rows("fault")
             if str(row.get("登记编号", "")).casefold() == str(fault_code).casefold()),
            None,
        )

    def _annotate(self, entry):
        """给办理单补上实时差额、可用量与出工信息，列表/详情统一使用。"""
        snapshot = self._stock_snapshot_locked()
        spec = entry.get("规格型号", "")
        stock = next((row for row in snapshot["specs"] if row["规格型号"] == spec), None)
        qty = _to_int(entry.get("需求件数"))
        available = stock["可用数量"] if stock else 0
        entry["现有数量"] = stock["现有数量"] if stock else 0
        entry["可用数量"] = available
        entry["暂留占用"] = stock["暂留占用"] if stock else 0
        entry["预留占用"] = stock["预留占用"] if stock else 0
        entry["差额数量"] = max(0, qty - available) if entry["status"] == DRAFT_STATUS else 0
        entry["可全额办理"] = entry["status"] == DRAFT_STATUS and available >= qty and qty > 0
        return entry

    def domain_snapshot(self):
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": "故障备料办理单状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }
