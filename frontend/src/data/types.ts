/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  /** 服务端在标准字段之外补充的实时领域字段（如备件可用量、故障备料状态）。 */
  extraFields?: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

/** 故障备料办理单：需求、占用、暂留与出工预约的完整状态。 */
export type FaultPrepRow = EntryRow & {
  办理单编号: string
  故障编号: string
  备件名称: string
  规格型号: string
  需求件数: number
  占用数量: number
  已领数量: number
  现有数量: number
  可用数量: number
  暂留占用: number
  预留占用: number
  差额数量: number
  可全额办理: boolean
  暂留到期时间: string
  出工预约: string
  出工预约状态: string
  受理班组: string
  申请人: string
}

/** 逐规格货况：仓管确认备料时据此判断可用量。 */
export type StockSpec = {
  规格型号: string
  备件名称: string
  现有数量: number
  暂留占用: number
  预留占用: number
  占用合计: number
  可用数量: number
  关联备件记录: number[]
}

export type StockOccupation = {
  办理单编号: string
  故障编号: string
  规格型号: string
  占用类型: string
  占用数量: number
  暂留到期时间: string
  出工预约状态: string
}

export type StockTodo = {
  规格型号: string
  办理单编号: string
  故障编号: string
  待办类型: string
  数量: number
}

export type StockStatus = {
  specs: StockSpec[]
  occupations: StockOccupation[]
  todos: StockTodo[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
