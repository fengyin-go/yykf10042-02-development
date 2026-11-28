"""塔台巡检领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TowerService(BaseModuleService):
    MODULE = "tower"
    ENTITY = "塔台巡检"
    OPERATION_TERM = "确认塔台"
    ACTION_HOLD = None
    LIST_FIELDS = ["塔台编号", "结构评估", "防腐状态", "检测日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["塔台编号", "结构评估", "防腐状态"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认塔台": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
