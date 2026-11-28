"""备件管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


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
