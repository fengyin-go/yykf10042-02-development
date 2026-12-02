<template>
  <section class="page faultprep-page" data-module="faultprep">
    <header class="page-head">
      <div>
        <h2>故障备料</h2>
        <p class="page-desc">
          按规格办理故障备料：暂留与确认预留都占用可用量，同规格最后一件只能确认一单；
          取消只退回本单占用，暂留到期自动释放并取消出工预约。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" @click="sweep">清理到期暂留</button>
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记备料办理单
        </button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert">{{ errorMessage }}</p>
    <p v-if="noticeMessage" class="notice-text" role="status">{{ noticeMessage }}</p>

    <!-- 逐规格货况：仓管据此判断能否确认 -->
    <h3 class="section-title">逐规格货况（含在途暂留与确认预留）</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="stock-table">
        <thead>
          <tr>
            <th>规格型号</th><th>备件名称</th><th>现有数量</th>
            <th>暂留占用</th><th>预留占用</th><th>占用合计</th><th>可用数量</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="spec in stock.specs" :key="spec.规格型号" :data-testid="`stock-${spec.规格型号}`">
            <td>{{ spec.规格型号 }}</td>
            <td>{{ spec.备件名称 }}</td>
            <td>{{ spec.现有数量 }}</td>
            <td>{{ spec.暂留占用 }}</td>
            <td>{{ spec.预留占用 }}</td>
            <td>{{ spec.占用合计 }}</td>
            <td :class="{ 'short-cell': spec.可用数量 <= 0 }">
              <strong>{{ spec.可用数量 }}</strong>
            </td>
          </tr>
          <tr v-if="!stock.specs.length">
            <td colspan="7" class="empty-state">暂无已确认备件</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 库存待办：备料结果同步 -->
    <h3 class="section-title">库存待办</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="todo-table">
        <thead>
          <tr><th>待办类型</th><th>办理单</th><th>故障单</th><th>规格型号</th><th>数量</th></tr>
        </thead>
        <tbody>
          <tr v-for="(todo, idx) in stock.todos" :key="`${todo.办理单编号}-${idx}`">
            <td>{{ todo.待办类型 }}</td>
            <td>{{ todo.办理单编号 }}</td>
            <td>{{ todo.故障编号 }}</td>
            <td>{{ todo.规格型号 }}</td>
            <td>{{ todo.数量 }}</td>
          </tr>
          <tr v-if="!stock.todos.length">
            <td colspan="5" class="empty-state">暂无待办，暂留待确认与预留待领料会出现在这里</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 办理单列表 -->
    <h3 class="section-title">故障备料办理单</h3>
    <div class="table-scroll">
      <table class="data-table" data-testid="prep-table">
        <thead>
          <tr>
            <th>办理单</th><th>故障单</th><th>规格</th><th>需求件数</th>
            <th>差额</th><th>现有/可用</th><th>占用</th><th>状态</th>
            <th>暂留到期</th><th>出工预约</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
            <td>{{ row.办理单编号 }}</td>
            <td>{{ row.故障编号 }}</td>
            <td>{{ row.规格型号 }}</td>
            <td>{{ row.需求件数 }}</td>
            <td :class="{ 'short-cell': Number(row.差额数量) > 0 }">
              {{ row.status === '草稿' ? row.差额数量 : '—' }}
            </td>
            <td>{{ row.现有数量 }} / {{ row.可用数量 }}</td>
            <td>{{ row.占用数量 }}</td>
            <td>
              <span :class="['status-pill', `st-${row.status}`]">{{ row.status }}</span>
            </td>
            <td>{{ row.暂留到期时间 || '—' }}</td>
            <td>
              <template v-if="row.出工预约">{{ row.出工预约 }}（{{ row.出工预约状态 || '已预约' }}）</template>
              <template v-else>—</template>
            </td>
            <td class="row-actions">
              <button
                v-for="action in availableActions(row)"
                :key="action"
                class="link"
                type="button"
                :data-testid="`action-${row.id}-${action}`"
                @click="onAction(action, row)"
              >
                {{ action }}
              </button>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td colspan="11" class="empty-state">暂无办理单，可先登记一张故障备料办理单</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 登记办理单 -->
    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记故障备料办理单</h3>
        <label class="create-field">
          <span>故障编号（如 F12）</span>
          <input v-model="createValues.故障编号" data-testid="create-故障编号" required placeholder="对应故障上报的登记编号" />
        </label>
        <label class="create-field">
          <span>规格型号</span>
          <input v-model="createValues.规格型号" data-testid="create-规格型号" required placeholder="如 S04" />
        </label>
        <label class="create-field">
          <span>备件名称</span>
          <input v-model="createValues.备件名称" data-testid="create-备件名称" />
        </label>
        <label class="create-field">
          <span>需求件数</span>
          <input v-model.number="createValues.需求件数" data-testid="create-需求件数" type="number" min="1" required />
        </label>
        <label class="create-field">
          <span>受理班组</span>
          <input v-model="createValues.受理班组" data-testid="create-受理班组" placeholder="留空则取故障单负责人" />
        </label>
        <p v-if="createHint" class="error-text">{{ createHint }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 改件数（草稿） -->
    <div v-if="editing" class="modal-backdrop" data-testid="edit-modal">
      <form class="modal" @submit.prevent="submitEdit">
        <h3>调整办理单 {{ editing.办理单编号 }}（草稿不占料）</h3>
        <p class="page-desc">规格 {{ editing.规格型号 }} 现有 {{ editing.现有数量 }} 件、可用 {{ editing.可用数量 }} 件</p>
        <label class="create-field">
          <span>需求件数</span>
          <input v-model.number="editQty" data-testid="edit-需求件数" type="number" min="1" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="editing = null">取消</button>
          <button class="btn primary" data-testid="submit-edit" type="submit">保存调整</button>
        </div>
      </form>
    </div>

    <!-- 预约出工 -->
    <div v-if="booking" class="modal-backdrop" data-testid="book-modal">
      <form class="modal" @submit.prevent="submitBook">
        <h3>预约出工（{{ booking.办理单编号 }}）</h3>
        <p class="page-desc">受理班组：{{ booking.受理班组 || '—' }}；暂留过期后该预约会同步取消。</p>
        <label class="create-field">
          <span>计划出工时间</span>
          <input v-model="bookTime" data-testid="book-出工时间" required placeholder="如 2026-12-03 09:00" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="booking = null">取消</button>
          <button class="btn primary" data-testid="submit-book" type="submit">确认预约</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ rows.length }} 张办理单</span>
      <span v-if="noticeMessage" class="notice-text">{{ noticeMessage }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import {
  createEntry,
  listEntries,
  loadStockStatus,
  runPrepAction,
  sweepExpiredPreps,
  updatePrepDraft,
} from '@/api/backend-service'
import type { ActionResult, FaultPrepRow, StockStatus } from '@/data/types'

const route = useRoute()
const emptyStock = (): StockStatus => ({ specs: [], occupations: [], todos: [] })

const rows = ref<FaultPrepRow[]>([])
const stock = ref<StockStatus>(emptyStock())
const errorMessage = ref('')
const noticeMessage = ref('')
const showCreate = ref(false)
const creating = ref(false)
const createHint = ref('')
const createValues = ref<Record<string, string | number>>({
  故障编号: '', 规格型号: '', 备件名称: '', 需求件数: 1, 受理班组: '',
})
const editing = ref<FaultPrepRow | null>(null)
const editQty = ref<number>(1)
const booking = ref<FaultPrepRow | null>(null)
const bookTime = ref('')

/** 只暴露当前状态下合法的动作，避免仓管对已领料单再操作。 */
function availableActions(row: FaultPrepRow): string[] {
  switch (row.status) {
    case '草稿':
      return ['调整件数', '申请暂留', '确认预留', '取消办理']
    case '待暂留回复':
      return ['预约出工', '确认预留', '取消办理']
    case '已预留':
      return ['预约出工', '正式领料', '取消办理']
    default:
      return []
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const [page, stockResult] = await Promise.all([
      listEntries('faultprep'),
      loadStockStatus(),
    ])
    rows.value = page.items as FaultPrepRow[]
    stock.value = stockResult
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '故障备料数据读取失败'
  }
}

function openCreate() {
  createValues.value = { 故障编号: '', 规格型号: '', 备件名称: '', 需求件数: 1, 受理班组: '' }
  createHint.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  createHint.value = ''
  try {
    const result = await createEntry('faultprep', createValues.value as Record<string, string>)
    if (!result.ok) {
      createHint.value = result.message
      return
    }
    showCreate.value = false
    // 登记成功也要把缺件/可办理提示展示给仓管。
    noticeMessage.value = result.message
    await reload()
  } catch (error) {
    createHint.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

function onAction(action: string, row: FaultPrepRow) {
  if (action === '调整件数') {
    editing.value = row
    editQty.value = Number(row.需求件数)
    return
  }
  if (action === '预约出工') {
    booking.value = row
    bookTime.value = ''
    return
  }
  void invokeAction(action, row.id)
}

async function invokeAction(action: string, id: number, values: Record<string, string> = {}) {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const result: ActionResult = await runPrepAction(id, action, values)
    // 失败（如可用量不足）用红色错误条展示后端给出的规格与缺口；成功用普通提示。
    if (result.ok) {
      noticeMessage.value = result.message
    } else {
      errorMessage.value = result.message
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function submitEdit() {
  if (!editing.value) return
  const result = await updatePrepDraft(editing.value.id, { 需求件数: editQty.value })
  noticeMessage.value = result.message
  editing.value = null
  if (result.ok) await reload()
}

async function submitBook() {
  if (!booking.value) return
  await invokeAction('预约出工', booking.value.id, { 出工预约: bookTime.value })
  booking.value = null
}

async function sweep() {
  const result = await sweepExpiredPreps()
  noticeMessage.value = result.message
  await reload()
}

onMounted(() => {
  // 从故障上报「办理备料」跳转过来时，自动带上故障编号并打开登记表单。
  const faultCode = route.query['故障编号']
  if (typeof faultCode === 'string' && faultCode) {
    createValues.value.故障编号 = faultCode
    showCreate.value = true
  }
  void reload()
})
</script>

<style scoped>
.section-title {
  margin: 22px 0 10px;
  font-size: 16px;
}
.notice-text {
  color: #166534;
  font-size: 12px;
}
.short-cell {
  color: #b42318;
}
.status-pill {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  background: #e6ede7;
  color: #344e40;
  white-space: nowrap;
}
.st-待暂留回复 { background: #fef3c7; color: #92400e; }
.st-已预留 { background: #dbeafe; color: #1e40af; }
.st-已领料 { background: #dcfce7; color: #166534; }
.st-已取消,
.st-已过期 { background: #fee2e2; color: #991b1b; }
</style>
