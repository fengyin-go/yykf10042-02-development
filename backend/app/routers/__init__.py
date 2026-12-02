"""业务路由汇总：专用领域路由优先注册，通用资源路由兜底其余模块。"""
from __future__ import annotations

from app.routers import faultprep, resource

ROUTERS = [faultprep, resource]
