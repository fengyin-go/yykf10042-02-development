"""信号测试领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SignalService(BaseModuleService):
    MODULE = "signal"
    ENTITY = "信号测试"
    OPERATION_TERM = "确认信号"
    ACTION_HOLD = None
    LIST_FIELDS = ["测试时间", "信号频率", "信号强度", "通信协议", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["测试时间", "信号频率", "信号强度"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认信号": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
