<template>
  <section class="search-workspace">
    <div class="search-heading">
      <div class="subview-heading-copy">
        <div class="kicker">CASE SEARCH / 03</div>
        <h2>病例高级检索</h2>
        <p>在当前病例库中组合检索疾病、医院与科室，查看匹配记录。</p>
      </div>
      <div class="search-tools">
        <el-button size="small" icon="el-icon-star-off" :disabled="!loaded || loading"
                   @click="saveExploration">保存方案</el-button>
        <el-button size="small" icon="el-icon-download" :disabled="!loaded || loading"
                   :loading="exporting" @click="exportCases">导出 CSV</el-button>
        <el-button type="primary" size="small" icon="el-icon-refresh"
                   :loading="loading" @click="loadCases">刷新结果</el-button>
      </div>
    </div>

    <div class="search-panel">
      <div class="filter-grid">
        <label class="filter-field">
          <span>关键词</span>
          <el-input v-model="draft.keyword" size="small" clearable maxlength="100"
                    placeholder="编号、疾病、医院或科室"
                    @keyup.enter.native="applyFilters" />
        </label>
        <label class="filter-field">
          <span>疾病类别</span>
          <el-select v-model="draft.disease" filterable clearable size="small"
                     placeholder="全部疾病">
            <el-option v-for="item in diseases" :key="item.name"
                       :label="item.name" :value="item.name" />
          </el-select>
        </label>
        <label class="filter-field">
          <span>关联医院</span>
          <el-select v-model="draft.hospital" filterable clearable allow-create
                     default-first-option size="small" placeholder="选择或输入医院全称">
            <el-option v-for="name in options.hospital" :key="name" :label="name" :value="name" />
          </el-select>
        </label>
        <label class="filter-field">
          <span>关联科室</span>
          <el-select v-model="draft.department" filterable clearable allow-create
                     default-first-option size="small" placeholder="选择或输入科室全称">
            <el-option v-for="name in options.department" :key="name" :label="name" :value="name" />
          </el-select>
        </label>
      </div>
      <div class="filter-actions">
        <span class="muted">分类条件精确匹配；关键词支持部分匹配。多个条件同时生效。</span>
        <el-button size="small" @click="resetFilters">重置条件</el-button>
        <el-button size="small" type="primary" icon="el-icon-search"
                   :loading="loading" @click="applyFilters">查询病例</el-button>
      </div>
      <p v-if="optionsError" class="notice">{{ optionsError }}</p>
    </div>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <div class="search-panel results-panel" v-loading="loading">
      <div class="results-heading">
        <div>
          <h3>检索结果 <strong>{{ loaded ? total : "—" }}</strong> 条</h3>
          <p v-if="activeSummary">{{ activeSummary }}</p>
          <p v-else>当前范围：全部病例记录</p>
        </div>
        <el-select v-model="order" size="small" @change="changeOrder" aria-label="结果排序">
          <el-option label="病例编号降序" value="newest" />
          <el-option label="病例编号升序" value="oldest" />
        </el-select>
      </div>
      <div class="table-scroll">
        <table class="search-table">
          <thead>
            <tr><th>病例编号</th><th>疾病类别</th><th>关联医院</th><th>关联科室</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in records" :key="item.id">
              <td>{{ item.id }}</td>
              <td><span class="disease-tag">{{ item.disease || "—" }}</span></td>
              <td>{{ item.hospital || "—" }}</td>
              <td>{{ item.department || "—" }}</td>
              <td><el-button size="mini" type="text" @click="showDetail(item)">查看信息</el-button></td>
            </tr>
            <tr v-if="!records.length && !loading && loaded">
              <td colspan="5" class="empty">没有匹配的病例，请调整筛选条件。</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="loaded" class="pagination">
        <el-pagination :current-page="page" :page-size="pageSize" :page-sizes="[10,20,50]"
                       :total="total" layout="total, sizes, prev, pager, next"
                       @current-change="changePage" @size-change="changeSize" />
      </div>
      <p class="muted">检索对象为病例记录，编号排序不代表就诊时间；不展示病例正文及患者个人信息。</p>
    </div>

    <el-dialog title="病例基本信息" :visible.sync="detailVisible" width="min(520px, 92vw)"
               append-to-body>
      <div v-if="detail" class="detail-list">
        <div><span>病例编号</span><b>{{ detail.id }}</b></div>
        <div><span>疾病类别</span><b>{{ detail.disease || "未填写" }}</b></div>
        <div><span>关联医院</span><b>{{ detail.hospital || "未填写" }}</b></div>
        <div><span>关联科室</span><b>{{ detail.department || "未填写" }}</b></div>
      </div>
      <span slot="footer"><el-button size="small" @click="detailVisible = false">关闭</el-button></span>
    </el-dialog>
  </section>
</template>

<script>
import { downloadSearch } from "./caseExploreCsv";

const emptyFilters = () => ({ keyword: "", disease: "", hospital: "", department: "" });

export default {
  name: "CaseSearch",
  props: {
    diseases: { type: Array, default: () => [] },
    initialFilters: { type: Object, default: () => ({}) }
  },
  data() {
    const filters = emptyFilters();
    Object.keys(filters).forEach(key => { filters[key] = this.initialFilters[key] || ""; });
    return {
      draft: Object.assign({}, filters), applied: Object.assign({}, filters),
      options: { hospital: [], department: [] }, optionsError: "",
      page: 1, pageSize: 10, order: this.initialFilters.order === "oldest" ? "oldest" : "newest",
      exporting: false,
      records: [], total: 0, loaded: false, loading: false, error: "",
      requestId: 0, alive: true, detail: null, detailVisible: false
    };
  },
  computed: {
    activeSummary() {
      const labels = { keyword: "关键词", disease: "疾病", hospital: "医院", department: "科室" };
      return Object.keys(labels).filter(key => this.applied[key])
        .map(key => labels[key] + "：" + this.applied[key]).join(" · ");
    }
  },
  mounted() {
    this.loadOptions();
    this.loadCases();
  },
  beforeDestroy() {
    this.alive = false;
    this.requestId++;
  },
  methods: {
    currentParams() {
      return Object.assign({}, this.applied, { order: this.order });
    },
    saveExploration() {
      if (!this.loaded || this.loading) return;
      this.$emit("save-exploration", {
        kind: "search", title: this.applied.disease ? this.applied.disease + "病例检索" : "病例检索方案",
        params: this.currentParams()
      });
    },
    async exportCases() {
      if (!this.loaded || this.loading || this.exporting) return;
      this.exporting = true;
      try {
        await downloadSearch(this.currentParams());
      } catch (error) {
        if (this.alive) this.$message.error(error.message || "导出失败");
      } finally {
        this.exporting = false;
      }
    },
    async loadOptions() {
      try {
        const result = await this.$http.get("/case-explore/search/options");
        if (!this.alive) return;
        if (result.code !== 200 || !result.data) throw new Error("Invalid options");
        this.options = result.data;
      } catch (error) {
        if (this.alive) this.optionsError = "医院和科室选项加载失败，仍可手动输入全称查询。";
      }
    },
    async loadCases() {
      const id = ++this.requestId;
      this.loading = true;
      this.loaded = false;
      this.error = "";
      this.records = [];
      this.total = 0;
      try {
        const params = Object.assign({}, this.applied, {
          page: this.page, page_size: this.pageSize, order: this.order
        });
        const result = await this.$http.get("/case-explore/search", { params });
        if (id !== this.requestId) return;
        if (result.code !== 200 || !result.data) throw new Error("Invalid response");
        this.records = result.data.records;
        this.total = result.data.total;
        this.page = result.data.page;
        this.loaded = true;
      } catch (error) {
        if (id === this.requestId) this.error = "病例检索失败，请检查 Flask 后端并重试。";
      } finally {
        if (id === this.requestId) this.loading = false;
      }
    },
    applyFilters() {
      const filters = emptyFilters();
      Object.keys(filters).forEach(key => { filters[key] = String(this.draft[key] || "").trim(); });
      this.applied = filters;
      this.$emit("filters-applied", this.currentParams());
      this.page = 1;
      this.loadCases();
    },
    resetFilters() {
      this.draft = emptyFilters();
      this.applyFilters();
    },
    changePage(page) {
      if (this.page === page) return;
      this.page = page;
      this.loadCases();
    },
    changeSize(size) {
      if (this.pageSize === size) return;
      this.pageSize = size;
      this.page = 1;
      this.loadCases();
    },
    changeOrder() {
      this.$emit("filters-applied", this.currentParams());
      this.page = 1;
      this.loadCases();
    },
    showDetail(item) {
      this.detail = Object.assign({}, item);
      this.detailVisible = true;
    }
  }
};
</script>

<style scoped>
.search-workspace { padding-top: 20px; color: #dceaff; }
.search-heading, .results-heading, .filter-actions {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
}
.search-tools { display: flex; flex-wrap: wrap; gap: 8px; }
.search-tools /deep/ .el-button + .el-button { margin-left: 0; }
.kicker { color: #64cce8; font-size: 11px; letter-spacing: 1.6px; }
h2, h3 { margin: 8px 0; color: #edf7ff; }
h2 { font-size: 24px; }
h3 { font-size: 19px; }
p, .muted { color: #97b3d4; font-size: 12px; line-height: 1.7; margin: 6px 0; }
.search-panel { padding: 20px; margin: 18px 0; background: rgba(14,33,63,.94);
  border: 1px solid #294e79; border-radius: 9px; }
.filter-grid { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 16px; }
.filter-field { min-width: 0; display: flex; flex-direction: column; gap: 8px; font-size: 13px; color: #bfd3eb; }
.filter-field .el-select { width: 100%; }
.filter-actions { margin-top: 20px; justify-content: flex-end; }
.filter-actions .muted { margin-right: auto; }
.notice { color: #f4cd8c; }
.results-heading strong { color: #72def5; font-size: 26px; }
.table-scroll { margin-top: 15px; overflow-x: auto; }
.search-table { border-collapse: collapse; width: 100%; min-width: 600px; font-size: 13px; }
.search-table th, .search-table td { text-align: left; padding: 12px 10px; border-bottom: 1px solid #29445f; }
.search-table th { background: #142e4b; color: #89dcec; white-space: nowrap; }
.search-table td { color: #bfd3eb; }
.search-table tbody tr:hover { background: #17324f; }
.disease-tag { display: inline-block; color: #82def5; background: #163653; padding: 4px 8px; border-radius: 4px; }
.search-table .empty { text-align: center; padding: 32px; }
.pagination { overflow-x: auto; padding: 16px 0; }
.pagination /deep/ .el-pagination__total { color: #abc5e4; }
.detail-list > div { display: flex; align-items: baseline; gap: 12px; padding: 14px 0; border-bottom: 1px solid #e4e7ed; }
.detail-list span { color: #69768a; flex: 0 0 78px; }
.detail-list b { color: #243850; overflow-wrap: anywhere; }
@media(max-width: 1000px) { .filter-grid { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media(max-width: 520px) { .filter-grid { grid-template-columns: 1fr; } .search-panel { padding: 14px; } }

/* Shared visual hierarchy: module title, secondary feature title, content headings. */
.search-heading { margin-bottom: 20px; }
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
