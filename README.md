# 航标巡检调度中心

接收巡检任务请求，分配可过期的航道巡检租约并核对完成回执与设备状态上报。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 航标登记 | `beacon` | 航标 | 航标编号、航标类型、安装位置 |
| 航段划分 | `waterway` | 航段 | 航段名称、起点坐标、终点坐标 |
| 巡检路线 | `route` | 巡检路线 | 路线名称、包含航段、巡检周期 |
| 巡检排期 | `schedule` | 巡检排期 | 计划日期、巡检路线、船员班组 |
| 船员档案 | `crew` | 船员 | 船员姓名、技术等级、证书编号 |
| 巡检报告 | `inspection` | 巡检报告 | 报告日期、巡检路线、巡检结果 |
| 维修记录 | `maintenance` | 维修记录 | 维修日期、维修内容、更换部件 |
| 故障上报 | `fault` | 故障上报 | 故障时间、故障现象、影响范围 |
| 故障备料 | `faultprep` | 故障备料办理单 | 故障编号、规格型号、需求件数、占用数量、暂留到期时间 |
| 备件管理 | `sparepart` | 备件 | 备件名称、规格型号、现有数量 |
| 气象记录 | `weather` | 气象记录 | 记录日期、风速风向、浪高等级 |
| 船舶轨迹 | `vessel` | 船舶轨迹 | 船舶名称、轨迹时间、途经航段 |
| 航行通告 | `notice` | 航行通告 | 通告编号、发布单位、发布时间 |
| 灯光检测 | `light` | 灯光检测 | 检测日期、光强读数、闪烁频率 |
| 电源状态 | `power` | 电源状态 | 航标编号、电池电压、太阳能板功率 |
| 信号测试 | `signal` | 信号测试 | 测试时间、信号频率、信号强度 |
| 浮标定位 | `position` | 浮标定位 | 浮标编号、当前经度、当前纬度 |
| 塔台巡检 | `tower` | 塔台巡检 | 塔台编号、结构评估、防腐状态 |
| 电池日志 | `battery` | 电池日志 | 电池编号、安装日期、预期寿命 |
| 太阳能板 | `panel` | 太阳能板 | 板体编号、额定功率、清洁日期 |
| 通信检查 | `commcheck` | 通信检查 | 检查时间、通信设备、信号质量 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 故障备料（`faultprep`）占用模型

故障上报的缺件附注只给名称，仓管需要按规格看货况，因此单独建了故障备料办理单：

- 状态机：`草稿 → 待暂留回复（申请暂留）→ 已预留（确认预留）→ 已领料（正式领料）`，
  旁路 `已取消 / 已过期`。
- 占用口径：在途暂留与确认预留都占可用量，
  `可用量 = 同规格已确认备件现有量 − 暂留占用 − 预留占用`。
- 同一规格最后一件只能确认一单：所有写操作走 SQLite `BEGIN IMMEDIATE` 事务，
  并发提交被串行化，后提交者按最新快照校验可用量必然失败。
- 取消只退回本办理单自己占用的数量；暂留到期由 `sweep` 自动释放，并取消尚未兑现的出工预约。
- 正式领料才实际扣减备件库存；备料结果经 `GET /api/faultprep/stock/status`
  同步到备件管理的库存待办。
- 该模块由 `app/routers/faultprep.py` 专用路由承接（通用资源路由跳过它），
  前端对应 `frontend/src/views/FaultPrepView.vue`。
