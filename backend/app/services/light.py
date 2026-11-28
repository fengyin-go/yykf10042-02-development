"""灯光检测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LightService(BaseModuleService):
    MODULE = "light"
    ENTITY = "灯光检测"
    OPERATION_TERM = "确认检测"
    ACTION_HOLD = None
    LIST_FIELDS = ["检测日期", "光强读数", "闪烁频率", "灯器型号", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["检测日期", "光强读数", "闪烁频率"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认检测": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
