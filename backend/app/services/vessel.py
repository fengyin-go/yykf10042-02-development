"""船舶轨迹领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VesselService(BaseModuleService):
    MODULE = "vessel"
    ENTITY = "船舶轨迹"
    OPERATION_TERM = "确认轨迹"
    ACTION_HOLD = None
    LIST_FIELDS = ["船舶名称", "轨迹时间", "途经航段", "航速节数", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["船舶名称", "轨迹时间", "途经航段"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认轨迹": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
