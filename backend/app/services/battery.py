"""电池日志领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BatteryService(BaseModuleService):
    MODULE = "battery"
    ENTITY = "电池日志"
    OPERATION_TERM = "确认电池"
    ACTION_HOLD = None
    LIST_FIELDS = ["电池编号", "安装日期", "预期寿命", "更换时间", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["电池编号", "安装日期", "预期寿命"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认电池": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
