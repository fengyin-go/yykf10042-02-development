"""通信检查领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CommcheckService(BaseModuleService):
    MODULE = "commcheck"
    ENTITY = "通信检查"
    OPERATION_TERM = "确认通信"
    ACTION_HOLD = None
    LIST_FIELDS = ["检查时间", "通信设备", "信号质量", "数据传输率", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["检查时间", "通信设备", "信号质量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认通信": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
