<template>
  <section class="case-explore">
    <div class="page-heading">
      <div class="page-heading-copy">
        <div class="eyebrow">MEDICAL CASE EXPLORATION / 01</div>
        <div class="page-title-row">
          <i class="el-icon-data-analysis page-title-icon" aria-hidden="true"></i>
          <h1>医疗病例智能探索与分析中心</h1>
        </div>
        <p>基于现有病例库，探索疾病与医疗资源的分布特征</p>
      </div>
      <el-button type="primary" size="small" icon="el-icon-refresh"
                 :loading="loading" @click="loadOverview">刷新数据</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error"
              :closable="false" show-icon />

    <el-tabs v-model="activeTab" class="explore-tabs">
      <el-tab-pane label="数据总览" name="overview">
    <div v-loading="loading" class="overview-body">
      <div class="summary-grid">
        <div v-for="item in cards" :key="item.key" class="summary-card">
          <div class="card-label"><i :class="item.icon"></i> {{ item.label }}</div>
          <div class="summary-value">{{ displayValue(item.key) }}</div>
          <div class="card-note">{{ item.note }}</div>
        </div>
      </div>

      <div class="analysis-panel">
        <div class="panel-heading">
          <div>
            <h2>疾病病例分布</h2>
            <p>按病例类别汇总 · 非空类别 · 病例数降序</p>
          </div>
          <span v-if="loaded" class="panel-count">{{ diseases.length }} 类</span>
        </div>

        <div v-for="item in diseases" :key="item.name" class="disease-row">
          <span class="disease-name" :title="item.name">{{ item.name }}</span>
          <div class="bar-track" role="img"
               :aria-label="item.name + '：' + item.count + ' 条病例'">
            <div class="bar-value" :style="{ width: barWidth(item.count) + '%' }"></div>
          </div>
          <span class="disease-count">{{ item.count }} 条</span>
        </div>

        <div v-if="loaded && !diseases.length" class="empty">暂无有效疾病类别</div>
        <div v-else-if="!loaded && !loading && !error" class="empty">尚未加载数据</div>
      </div>
      <p class="footnote">数据来源：当前 MySQL 病例库。统计对象为病例记录，未进行业务去重，不代表疾病发病率或独立患者人数。</p>
    </div>
      </el-tab-pane>
      <el-tab-pane label="关联图谱" name="graph">
        <case-relation-graph v-if="activeTab === 'graph'" :diseases="diseases"
                             :initial-disease="graphDisease"
                             @open-search="openSearch" @save-exploration="openSaveDialog" />
      </el-tab-pane>
      <el-tab-pane label="病例高级检索" name="search">
        <case-search v-if="activeTab === 'search'" :diseases="diseases"
                     :initial-filters="searchFilters" @filters-applied="rememberSearch"
                     @save-exploration="openSaveDialog" />
      </el-tab-pane>
      <el-tab-pane label="多维对比分析" name="compare">
        <case-comparison v-if="activeTab === 'compare'" :diseases="diseases"
                         :initial-options="compareOptions"
                         @open-search="openSearch" @save-exploration="openSaveDialog" />
      </el-tab-pane>
      <el-tab-pane label="探索历史" name="history">
        <case-exploration-history v-if="activeTab === 'history'" @restore="restoreExploration" />
      </el-tab-pane>
    </el-tabs>
    <el-dialog title="保存探索方案" :visible.sync="saveVisible" width="min(520px, 92vw)"
               append-to-body :close-on-click-modal="!saving" :close-on-press-escape="!saving"
               :show-close="!saving">
      <p>保存当前已执行的查询条件，不保存病例正文。恢复时将重新读取最新病例库。</p>
      <el-input v-model="saveTitle" maxlength="120" show-word-limit
                placeholder="输入方案名称" :disabled="saving" @keyup.enter.native="savePlan" />
      <el-alert v-if="saveError" :title="saveError" type="error" :closable="false" show-icon
                style="margin-top:12px" />
      <span slot="footer">
        <el-button size="small" :disabled="saving" @click="saveVisible = false">取消</el-button>
        <el-button size="small" type="primary" :loading="saving"
                   :disabled="!saveTitle.trim()" @click="savePlan">保存</el-button>
      </span>
    </el-dialog>
  </section>
</template>

<script>
import CaseRelationGraph from "../components/CaseRelationGraph.vue";
import CaseSearch from "../components/CaseSearch.vue";
import CaseComparison from "../components/CaseComparison.vue";
import CaseExplorationHistory from "../components/CaseExplorationHistory.vue";

export default {
  name: "CaseExplore",
  components: { CaseRelationGraph, CaseSearch, CaseComparison, CaseExplorationHistory },
  data() {
    return {
      activeTab: "overview",
      searchFilters: {},
      graphDisease: "",
      compareOptions: {},
      saveVisible: false, saveTitle: "", saveError: "", saveTarget: null, saving: false,
      loading: false,
      loaded: false,
      error: "",
      summary: {},
      diseases: [],
      cards: [
        { key: "total_cases", label: "病例总数", icon: "el-icon-document", note: "数据库病例记录" },
        { key: "disease_count", label: "疾病类型", icon: "el-icon-data-analysis", note: "非空类别去重" },
        { key: "hospital_count", label: "关联医院", icon: "el-icon-office-building", note: "非空医院名称去重" },
        { key: "department_count", label: "关联科室", icon: "el-icon-collection", note: "非空科室名称去重" }
      ]
    };
  },
  computed: {
    maxCount() {
      return this.diseases.reduce((max, item) => Math.max(max, Number(item.count)), 1);
    }
  },
  mounted() {
    this.loadOverview();
  },
  methods: {
    openSaveDialog(plan) {
      if (this.saving) return;
      this.saveTarget = { kind: plan.kind, params: Object.assign({}, plan.params) };
      this.saveTitle = plan.title.slice(0, 120);
      this.saveError = "";
      this.saveVisible = true;
    },
    async savePlan() {
      if (!this.saveTarget || !this.saveTitle.trim() || this.saving) return;
      this.saving = true;
      this.saveError = "";
      try {
        const response = await this.$http.post("/case-explore/history", {
          title: this.saveTitle.trim(), kind: this.saveTarget.kind, params: this.saveTarget.params
        });
        if (response.code !== 200) throw new Error(response.msg || "保存失败");
        this.saveVisible = false;
        this.$message.success("方案已保存，可在探索历史中恢复");
      } catch (error) {
        const body = error.response && error.response.data;
        this.saveError = body && body.msg ? body.msg : "保存失败，请确认已初始化探索历史表。";
      } finally {
        this.saving = false;
      }
    },
    restoreExploration(item) {
      const params = item.params;
      const names = this.diseases.map(d => d.name);
      if (item.kind === "search") {
        this.openSearch(params);
      } else if (item.kind === "graph") {
        if (!names.includes(params.disease)) {
          this.$message.warning("已保存的疾病不在当前疾病列表中，请刷新数据后重试。");
          return;
        }
        this.graphDisease = params.disease;
        this.activeTab = "graph";
      } else if (item.kind === "compare") {
        if (!names.includes(params.a) || !names.includes(params.b)) {
          this.$message.warning("对比组不在当前疾病列表中，请刷新数据后重试。");
          return;
        }
        this.compareOptions = Object.assign({}, params);
        this.activeTab = "compare";
      }
    },
    openSearch(filters) {
      this.searchFilters = Object.assign({}, filters);
      this.activeTab = "search";
    },
    rememberSearch(filters) {
      this.searchFilters = Object.assign({}, filters);
    },
    async loadOverview() {
      if (this.loading) return;
      this.loading = true;
      this.loaded = false;
      this.error = "";
      this.summary = {};
      this.diseases = [];
      try {
        // Axios uses /api; the existing dev proxy strips that prefix.
        const result = await this.$http.get("/case-explore/overview");
        if (result.code !== 200 || !result.data) {
          throw new Error(result.msg || "Invalid response");
        }
        this.summary = result.data.summary;
        this.diseases = result.data.diseases;
        this.loaded = true;
      } catch (error) {
        this.error = "病例数据加载失败，请检查 Flask 后端与 MySQL 连接，然后刷新重试。";
      } finally {
        this.loading = false;
      }
    },
    displayValue(key) {
      return this.loaded && this.summary[key] != null ? this.summary[key] : "—";
    },
    barWidth(count) {
      return Math.max(0, Math.min(100, Number(count) / this.maxCount * 100));
    }
  }
};
</script>

<style scoped>
.case-explore {
  box-sizing: border-box;
  max-width: 1440px;
  margin: 0 auto;
  padding: 24px 30px 30px;
  color: #dceaff;
  font-family: "Microsoft YaHei", sans-serif;
}
.page-heading, .panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px;
}
.page-heading { margin-bottom: 28px; }
.page-heading-copy { flex: 1 1 420px; min-width: 0; }
.eyebrow { color: #64cce8; font-size: 11px; letter-spacing: 2px; }
.page-title-row { display: flex; align-items: center; gap: 14px; margin: 12px 0; }
.page-title-icon {
  flex: 0 0 auto;
  color: #25d5e6;
  font-size: 40px;
  line-height: 1;
  text-shadow: 0 0 14px rgba(37, 213, 230, .16);
}
.page-heading h1 {
  margin: 0;
  min-width: 0;
  font-size: 34px;
  line-height: 1.3;
  font-weight: 700;
  color: #24e5ef;
  text-shadow: 0 0 16px rgba(36, 229, 239, .14);
}
.page-heading p, .panel-heading p { margin: 0; color: #97b3d4; font-size: 13px; }
.page-heading p { line-height: 1.8; }
.explore-tabs { margin-top: 4px; }
.explore-tabs /deep/ .el-tabs__header { margin-bottom: 18px; }
.overview-body { min-height: 160px; }
.explore-tabs /deep/ .el-tabs__item { color: #abc5e4; font-size: 15px; }
.explore-tabs /deep/ .el-tabs__item.is-active,
.explore-tabs /deep/ .el-tabs__item:hover { color: #69def5; }
.explore-tabs /deep/ .el-tabs__active-bar { background: #39d3e8; }
.explore-tabs /deep/ .el-tabs__nav-wrap::after { background: #294e79; }
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin: 16px 0 24px;
}
.summary-card, .analysis-panel {
  background: rgba(14, 33, 63, 0.94);
  border: 1px solid #294e79;
  border-radius: 9px;
}
.summary-card { padding: 20px; border-top: 2px solid #2abedb; }
.card-label { font-size: 14px; color: #bed4ef; }
.card-label i { color: #55d1f3; margin-right: 4px; }
.summary-value { margin: 12px 0 6px; font-size: 36px; font-weight: 600; color: #72def5; }
.card-note { color: #8da9c9; font-size: 12px; }
.analysis-panel { padding: 24px; }
.panel-heading { margin-bottom: 23px; }
.panel-heading h2 { margin: 0 0 7px; font-size: 20px; color: #a0dfed; }
.panel-count { color: #83d9ef; font-size: 13px; }
.disease-row { display: flex; align-items: center; gap: 16px; margin: 18px 0; }
.disease-name { width: 125px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.bar-track { flex: 1; min-width: 20px; height: 13px; border-radius: 4px; overflow: hidden; background: #203c5e; }
.bar-value { height: 100%; background: linear-gradient(90deg, #3774dc, #39d3e8); border-radius: 4px; transition: width 0.35s ease; }
.disease-count { width: 70px; flex-shrink: 0; text-align: right; font-size: 13px; color: #b5cde8; }
.empty { padding: 30px 0; text-align: center; color: #8da9c9; }
.footnote { margin: 18px 0; color: #8da9c9; font-size: 12px; line-height: 1.8; }
@media (max-width: 900px) {
  .case-explore { padding: 18px 12px 24px; }
  .page-heading h1 { font-size: 28px; }
  .page-title-icon { font-size: 32px; }
  .page-title-row { gap: 10px; }
  .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 480px) {
  .page-heading h1 { font-size: 23px; }
  .page-title-icon { font-size: 27px; }
  .page-heading-copy { flex-basis: 100%; }
  .summary-grid { grid-template-columns: 1fr; }
  .analysis-panel { padding: 14px; }
  .disease-name { width: 90px; }
  .disease-row { gap: 8px; }
}
</style>
