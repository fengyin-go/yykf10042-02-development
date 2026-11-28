"""气象记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WeatherService(BaseModuleService):
    MODULE = "weather"
    ENTITY = "气象记录"
    OPERATION_TERM = "确认气象"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录日期", "风速风向", "浪高等级", "能见度", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["记录日期", "风速风向", "浪高等级"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认气象": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
