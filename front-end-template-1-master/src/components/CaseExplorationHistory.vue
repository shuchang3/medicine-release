<template>
  <section class="history-workspace">
    <header class="history-heading">
      <div class="subview-heading-copy">
        <div class="kicker">EXPLORATION HISTORY / 05</div>
        <h2>探索历史与方案管理</h2>
        <p>保存的是探索条件，而不是病例快照。恢复方案时重新查询当前数据库。</p>
      </div>
      <el-button type="primary" size="small" icon="el-icon-refresh"
                 :loading="loading" @click="loadHistory">刷新历史</el-button>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />
    <div class="history-panel" v-loading="loading">
      <div class="history-summary">
        <div>
          <span>已保存探索方案</span>
          <strong>{{ loaded ? total : "—" }}</strong>
        </div>
        <p>图谱、病例检索和多维对比页面均提供保存入口。</p>
      </div>
      <div v-if="loaded && !records.length" class="empty-state">
        <i class="el-icon-folder-opened"></i>
        <h3>暂无探索记录</h3>
        <p>完成一次病例检索、图谱查询或疾病对比后，点击保存方案。</p>
      </div>
      <div v-else-if="records.length" class="table-scroll">
        <table class="history-table">
          <thead><tr><th>方案名称</th><th>探索类型</th><th>已保存条件</th><th>保存时间</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in records" :key="item.id">
              <td class="title-cell">{{ item.title }}</td>
              <td><span class="kind-tag" :class="'kind-' + item.kind">{{ kindLabel(item.kind) }}</span></td>
              <td class="condition-cell">{{ describe(item) }}</td>
              <td class="date-cell">{{ item.created_at }}</td>
              <td class="action-cell">
                <el-button size="mini" type="primary" plain @click="$emit('restore', item)">恢复方案</el-button>
                <el-button size="mini" type="text" class="delete-button" :disabled="deleting !== null"
                           :loading="deleting === item.id" @click="remove(item)">删除</el-button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="loaded && total" class="pagination">
        <el-pagination :current-page="page" :page-size="pageSize" :total="total"
                       layout="total, prev, pager, next" @current-change="changePage" />
      </div>
      <p class="footnote">历史记录保存在本地开发数据库的独立表中。删除方案仅影响该历史记录，不会删除任何原始病例。当前版本为共享开发历史，不提供用户隔离。</p>
    </div>
  </section>
</template>

<script>
const labels = { search: "病例检索", graph: "关联图谱", compare: "多维对比" };
export default {
  name: "CaseExplorationHistory",
  data() {
    return {
      records: [], total: 0, page: 1, pageSize: 15,
      loading: false, loaded: false, error: "", deleting: null, requestId: 0, alive: true
    };
  },
  mounted() { this.loadHistory(); },
  beforeDestroy() { this.alive = false; this.requestId++; },
  methods: {
    kindLabel(kind) { return labels[kind] || kind; },
    describe(item) {
      const p = item.params;
      if (item.kind === "graph") return "疾病：" + p.disease;
      if (item.kind === "compare") {
        return p.a + " vs " + p.b + " · " + (p.dimension === "hospital" ? "医院" : "科室") +
          " · " + (p.measure === "percent" ? "占比" : "病例数") + " · Top " + p.top;
      }
      const names = { keyword: "关键词", disease: "疾病", hospital: "医院", department: "科室" };
      const text = Object.keys(names).filter(key => p[key])
        .map(key => names[key] + "：" + p[key]).join(" · ");
      return (text || "全部病例") + " · 编号" + (p.order === "oldest" ? "升序" : "降序");
    },
    async loadHistory() {
      const id = ++this.requestId;
      this.loading = true;
      this.loaded = false;
      this.error = "";
      this.records = [];
      try {
        const response = await this.$http.get("/case-explore/history", { params: { page: this.page } });
        if (id !== this.requestId) return;
        if (response.code !== 200 || !response.data) throw new Error("Invalid history response");
        this.records = response.data.records;
        this.total = response.data.total;
        this.page = response.data.page;
        this.pageSize = response.data.page_size;
        this.loaded = true;
      } catch (error) {
        if (id === this.requestId) this.error = "历史记录加载失败，请确认已初始化探索历史表。";
      } finally {
        if (id === this.requestId) this.loading = false;
      }
    },
    changePage(page) {
      if (this.page === page) return;
      this.page = page;
      this.loadHistory();
    },
    async remove(item) {
      if (this.deleting !== null) return;
      try {
        await this.$confirm("确定删除该探索方案？不会影响原始病例。", "删除确认", {
          confirmButtonText: "删除", cancelButtonText: "取消", type: "warning"
        });
      } catch (_) { return; }
      if (!this.alive || this.deleting !== null) return;
      this.deleting = item.id;
      try {
        const response = await this.$http.delete("/case-explore/history/" + item.id);
        if (response.code !== 200) throw new Error("Delete failed");
        if (this.alive) {
          this.$message.success("探索方案已删除");
          await this.loadHistory();
        }
      } catch (error) {
        if (this.alive) this.$message.error("删除失败，请刷新历史后重试");
      } finally {
        this.deleting = null;
      }
    }
  }
};
</script>

<style scoped>
.history-workspace { padding-top: 20px; color: #dceaff; }
.history-heading, .history-summary { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }
.kicker { color: #64cce8; font-size: 11px; letter-spacing: 1.6px; }
h2 { margin: 8px 0; color: #edf7ff; font-size: 24px; }
h3 { color: #dceaff; }
p { font-size: 13px; color: #97b3d4; line-height: 1.7; margin: 6px 0; }
.history-panel { padding: 20px; margin: 18px 0; background: rgba(14,33,63,.94); border: 1px solid #294e79; border-radius: 9px; }
.history-summary span { display: block; color: #bfd3eb; font-size: 13px; }
.history-summary strong { display: block; font-size: 32px; color: #72def5; margin: 6px 0; }
.empty-state { text-align: center; padding: 44px 12px; border-top: 1px solid #29445f; margin-top: 20px; }
.empty-state i { font-size: 44px; color: #64cce8; }
.table-scroll { overflow-x: auto; margin-top: 20px; }
.history-table { width: 100%; border-collapse: collapse; min-width: 760px; font-size: 13px; }
.history-table th, .history-table td { padding: 13px 10px; text-align: left; border-bottom: 1px solid #29445f; }
.history-table th { background: #142e4b; color: #89dcec; }
.history-table td { color: #bfd3eb; }
.history-table tbody tr:hover { background: #17324f; }
.history-table .title-cell { max-width: 220px; overflow-wrap: anywhere; color: #edf7ff; }
.condition-cell { max-width: 340px; overflow-wrap: anywhere; }
.date-cell, .action-cell { white-space: nowrap; }
.kind-tag { display: inline-block; border-radius: 4px; padding: 4px 7px; white-space: nowrap; background: #163653; color: #82def5; }
.kind-graph { background: #322f56; color: #c2b5fa; }
.kind-compare { background: #16433f; color: #80e3c3; }
.delete-button { color: #f5a0a0; }
.pagination { overflow-x: auto; padding: 16px 0; }
.pagination /deep/ .el-pagination__total { color: #abc5e4; }
.footnote { font-size: 12px; color: #8da9c9; margin-top: 14px; }
@media(max-width:700px) { .history-panel { padding: 14px; } }

/* Shared visual hierarchy: module title, secondary feature title, content headings. */
.history-heading { margin-bottom: 20px; }
.subview-heading-copy {
  position: relative;
  box-sizing: border-box;
  flex: 1 1 320px;
  min-width: 0;
  padding-left: 16px;
}
.subview-heading-copy::before {
  content: "";
  position: absolute;
  left: 0;
  top: 2px;
  bottom: 2px;
  width: 3px;
  border-radius: 2px;
  background: linear-gradient(180deg, #2de6ef, rgba(45, 230, 239, .12));
}
.subview-heading-copy .kicker {
  color: #79b7cf;
  font-size: 11px;
  letter-spacing: 1.8px;
}
.subview-heading-copy h2 {
  margin: 8px 0 6px;
  color: #67ddeb;
  font-size: 27px;
  font-weight: 700;
  line-height: 1.35;
}
.subview-heading-copy p {
  margin: 0;
  color: #97b3d4;
  line-height: 1.75;
}
@media (max-width: 700px) {
  .subview-heading-copy { flex-basis: 100%; }
  .subview-heading-copy h2 { font-size: 23px; }
}
</style>
