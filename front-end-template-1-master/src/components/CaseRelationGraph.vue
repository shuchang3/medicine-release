<template>
  <section class="relation-workspace">
    <header class="relation-header">
      <div class="subview-heading-copy">
        <div class="kicker">CASE RELATION NETWORK / 02</div>
        <h2>疾病关联图谱</h2>
        <p>选择疾病，探索病例记录中共同出现的医院与科室。</p>
      </div>
      <div class="tools">
        <el-select v-model="disease" placeholder="选择疾病" size="small"
                   :disabled="!diseases.length" @change="loadGraph">
          <el-option v-for="item in diseases" :key="item.name"
                     :label="item.name + '（' + item.count + ' 条）'"
                     :value="item.name" />
        </el-select>
        <el-button size="small" icon="el-icon-star-off" :disabled="!graph || loading"
                   @click="saveExploration">保存图谱方案</el-button>
        <el-button size="small" type="primary" icon="el-icon-refresh"
                   :loading="loading" :disabled="!disease" @click="loadGraph">
          重新构建
        </el-button>
      </div>
    </header>

    <el-alert v-if="error" :title="error" type="error"
              :closable="false" show-icon />
    <div v-if="graph" class="graph-metrics">
      <div><span>当前疾病病例</span><strong>{{ graph.total_cases }}</strong></div>
      <div><span>展示节点</span><strong>{{ graph.nodes.length }}</strong></div>
      <div><span>展示关联边</span><strong>{{ graph.links.length }}</strong></div>
    </div>

    <div class="workspace-grid">
      <div class="network-panel" v-loading="loading">
        <div class="panel-top">
          <div class="legend">
            <span><i class="dot disease"></i>疾病</span>
            <span><i class="dot hospital"></i>医院</span>
            <span><i class="dot department"></i>科室</span>
          </div>
          <el-button size="mini" type="text" :disabled="!graph" @click="renderGraph">
            重置视图
          </el-button>
        </div>
        <div ref="chart" class="chart" aria-label="疾病、医院和科室关联图谱"></div>
        <p v-if="!graph && !loading" class="placeholder">
          {{ diseases.length ? "选择疾病后构建关联图谱" : "暂无可探索的疾病类别" }}
        </p>
        <div class="panel-note">
          滚轮缩放 · 拖动节点或画布 · 点击节点查看关联病例。
          每类最多展示 {{ graph ? graph.limit_per_dimension : 8 }} 个高频节点，
          线条粗细表示关联病例记录数量。
        </div>
      </div>

      <aside class="detail-panel">
        <div class="kicker">NODE EXPLORER</div>
        <h3>节点详情</h3>
        <template v-if="selected">
          <div class="selected-kind">{{ kindName(selected.kind) }}</div>
          <h4>{{ selected.name }}</h4>
          <strong class="node-count">{{ selected.count }}</strong>
          <p>关联病例记录</p>
          <el-button size="mini" type="primary" plain @click="openSearch">
            检索全部关联病例
          </el-button>
        </template>
        <p v-else>点击图谱或下方节点查看详情。</p>
        <div v-if="graph" class="node-list">
          <button v-for="node in graph.nodes" :key="node.id" type="button"
                  class="node-button"
                  :class="{ chosen: selected && selected.id === node.id }"
                  @click="selectNode(node)">
            <i class="dot" :class="node.kind"></i>
            <span :title="node.name">{{ node.name }}</span>
            <b>{{ node.count }}</b>
          </button>
        </div>
      </aside>
    </div>

    <div v-if="selected" class="records-panel" v-loading="casesLoading">
      <div class="records-title">
        <div><h3>关联病例列表</h3><p>{{ selected.name }}</p></div>
        <span v-if="!casesError && !casesLoading">共 {{ caseTotal }} 条记录，展示前 {{ records.length }} 条</span>
      </div>
      <el-alert v-if="casesError" :title="casesError" type="error"
                :closable="false" show-icon />
      <div class="table-scroll">
        <table class="case-table">
          <thead><tr><th>病例编号</th><th>疾病类别</th><th>关联医院</th><th>关联科室</th></tr></thead>
          <tbody>
            <tr v-for="item in records" :key="item.id">
              <td>{{ item.id }}</td><td>{{ item.disease || "—" }}</td>
              <td>{{ item.hospital || "—" }}</td><td>{{ item.department || "—" }}</td>
            </tr>
            <tr v-if="!records.length && !casesLoading && !casesError">
              <td colspan="4" class="empty">暂无匹配病例</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="panel-note">按病例 ID 倒序，最多展示 {{ caseLimit }} 条。点击节点详情中的“检索全部关联病例”可进入完整分页检索。</p>
    </div>
    <p class="footnote">关联仅代表当前病例库记录中的共现关系，不代表医学因果关系或真实发病率。统计未进行业务去重。</p>
  </section>
</template>

<script>
import * as echarts from "echarts";

const COLORS = { disease: "#4da5ff", hospital: "#a58bfa", department: "#39d3ba" };
const KINDS = { disease: "疾病", hospital: "医院", department: "科室" };
const CATEGORIES = ["disease", "hospital", "department"];

export default {
  name: "CaseRelationGraph",
  props: {
    diseases: { type: Array, default: () => [] },
    initialDisease: { type: String, default: "" }
  },
  data() {
    return {
      disease: this.initialDisease, graph: null, selected: null,
      loading: false, error: "", casesLoading: false, casesError: "",
      records: [], caseTotal: 0, caseLimit: 20,
      graphRequest: 0, caseRequest: 0
    };
  },
  watch: {
    diseases(items) {
      if (!items.length) {
        this.disease = "";
        this.clearGraph();
        return;
      }
      if (!items.some(item => item.name === this.disease)) {
        this.disease = items[0].name;
      }
      this.loadGraph();
    }
  },
  mounted() {
    this.chartInstance = echarts.init(this.$refs.chart);
    this.chartInstance.on("click", params => {
      if (params.dataType !== "node" || !this.graph) return;
      const node = this.graph.nodes.find(item => item.id === params.data.id);
      if (node) this.selectNode(node);
    });
    window.addEventListener("resize", this.resizeChart);
    if (this.diseases.length) {
      if (!this.diseases.some(item => item.name === this.disease)) {
        this.disease = this.diseases[0].name;
      }
      this.loadGraph();
    }
  },
  beforeDestroy() {
    this.graphRequest++;
    this.caseRequest++;
    window.removeEventListener("resize", this.resizeChart);
    if (this.chartInstance) {
      this.chartInstance.dispose();
      this.chartInstance = null;
    }
  },
  methods: {
    saveExploration() {
      if (!this.graph || this.loading) return;
      this.$emit("save-exploration", {
        kind: "graph", title: this.graph.disease + "关联图谱",
        params: { disease: this.graph.disease }
      });
    },
    openSearch() {
      if (!this.graph || !this.selected) return;
      const filters = { disease: this.graph.disease };
      if (this.selected.kind === "hospital") filters.hospital = this.selected.name;
      if (this.selected.kind === "department") filters.department = this.selected.name;
      this.$emit("open-search", filters);
    },
    kindName(kind) { return KINDS[kind] || kind; },
    resizeChart() {
      if (this.chartInstance) this.chartInstance.resize();
    },
    clearGraph() {
      this.graphRequest++;
      this.caseRequest++;
      this.loading = false;
      this.casesLoading = false;
      this.error = "";
      this.casesError = "";
      this.graph = null;
      this.selected = null;
      this.records = [];
      this.caseTotal = 0;
      if (this.chartInstance) this.chartInstance.clear();
    },
    async loadGraph() {
      this.clearGraph();
      if (!this.disease) return;
      const requestId = this.graphRequest;
      const disease = this.disease;
      this.loading = true;
      try {
        const result = await this.$http.get("/case-explore/graph", {
          params: { disease }
        });
        if (requestId !== this.graphRequest) return;
        if (result.code !== 200 || !result.data) throw new Error("Invalid graph");
        this.graph = result.data;
        await this.$nextTick();
        if (requestId !== this.graphRequest) return;
        this.renderGraph();
        const center = this.graph.nodes.find(node => node.kind === "disease");
        if (center) this.selectNode(center);
      } catch (error) {
        if (requestId === this.graphRequest) {
          this.error = "图谱加载失败，请检查后端接口后重试。";
        }
      } finally {
        if (requestId === this.graphRequest) this.loading = false;
      }
    },
    renderGraph() {
      if (!this.chartInstance || !this.graph) return;
      this.resizeChart();
      const graph = this.graph;
      const max = Math.max(1, ...graph.nodes.map(n => n.count));
      const nodes = graph.nodes.map(n => ({
        id: n.id,
        name: n.name,
        value: n.count,
        category: CATEGORIES.indexOf(n.kind),
        symbolSize: n.kind === "disease" ? 72 : 24 + 30 * Math.sqrt(n.count / max),
        itemStyle: { color: COLORS[n.kind], borderColor: "#d1edff", borderWidth: 1 },
        label: {
          show: true,
          position: n.kind === "disease" ? "inside" : "right",
          color: n.kind === "disease" ? "#08172c" : "#dceaff",
          fontSize: n.kind === "disease" ? 12 : 11,
          formatter: () => n.name.length > 10 ? n.name.slice(0, 10) + "…" : n.name
        }
      }));
      const links = graph.links.map(link => ({
        source: link.source, target: link.target, value: link.count,
        lineStyle: { width: 1 + 5 * Math.sqrt(link.count / max), opacity: 0.7 }
      }));
      this.chartInstance.setOption({
        backgroundColor: "transparent",
        tooltip: {
          trigger: "item",
          renderMode: "richText",
          formatter: params => params.dataType === "edge"
            ? "关联病例：" + params.value + " 条"
            : params.name + "\n病例记录：" + params.value + " 条"
        },
        series: [{
          type: "graph", layout: "force", roam: true, draggable: true,
          categories: CATEGORIES.map(kind => ({ name: KINDS[kind] })),
          data: nodes, links,
          force: { repulsion: 240, gravity: 0.12, edgeLength: [90, 180] },
          lineStyle: { color: "source" },
          emphasis: { lineStyle: { opacity: 1 } }
        }]
      }, true);
    },
    async selectNode(node) {
      if (!this.graph) return;
      this.selected = node;
      this.records = [];
      this.caseTotal = 0;
      this.casesError = "";
      this.casesLoading = true;
      const requestId = ++this.caseRequest;
      const disease = this.graph.disease;
      try {
        const result = await this.$http.get("/case-explore/graph/cases", {
          params: { disease, kind: node.kind, name: node.name }
        });
        if (requestId !== this.caseRequest) return;
        if (result.code !== 200 || !result.data) throw new Error("Invalid records");
        this.records = result.data.records;
        this.caseTotal = result.data.total;
        this.caseLimit = result.data.limit;
      } catch (error) {
        if (requestId === this.caseRequest) {
          this.casesError = "关联病例加载失败，请重新点击节点。";
        }
      } finally {
        if (requestId === this.caseRequest) this.casesLoading = false;
      }
    }
  }
};
</script>

<style scoped>
.relation-workspace { color: #dceaff; padding: 20px 0 0; }
.relation-header, .panel-top, .records-title {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; flex-wrap: wrap;
}
.kicker { color: #64cce8; font-size: 11px; letter-spacing: 1.6px; }
h2, h3, h4 { color: #edf7ff; margin: 8px 0; }
h2 { font-size: 24px; }
p { margin: 6px 0; color: #97b3d4; font-size: 13px; line-height: 1.7; }
.tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.graph-metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 18px 0; }
.graph-metrics > div, .network-panel, .detail-panel, .records-panel {
  background: rgba(14, 33, 63, .94); border: 1px solid #294e79; border-radius: 9px;
}
.graph-metrics > div { padding: 16px 20px; }
.graph-metrics span { display: block; color: #abc5e4; font-size: 13px; }
.graph-metrics strong { display: block; margin-top: 8px; color: #72def5; font-size: 28px; }
.workspace-grid { display: grid; grid-template-columns: minmax(0, 2.5fr) minmax(240px, 1fr); gap: 16px; margin-top: 18px; }
.network-panel, .detail-panel, .records-panel { padding: 18px; min-width: 0; }
.network-panel { position: relative; }
.legend { display: flex; flex-wrap: wrap; gap: 15px; color: #b5cde8; font-size: 12px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.dot { display: inline-block; height: 9px; width: 9px; border-radius: 50%; flex: 0 0 9px; }
.dot.disease { background: #4da5ff; }
.dot.hospital { background: #a58bfa; }
.dot.department { background: #39d3ba; }
.chart { width: 100%; height: 480px; }
.placeholder { position: absolute; top: 45%; width: calc(100% - 36px); text-align: center; pointer-events: none; }
.panel-note, .footnote { font-size: 12px; color: #8da9c9; line-height: 1.8; }
.selected-kind { font-size: 12px; color: #64cce8; margin-top: 18px; }
.detail-panel h4 { overflow-wrap: anywhere; font-size: 17px; }
.node-count { color: #72def5; font-size: 34px; }
.node-list { margin-top: 16px; max-height: 365px; overflow: auto; }
.node-button {
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 10px 8px;
  color: #bcd3ee; background: transparent; border: 1px solid transparent;
  border-radius: 5px; text-align: left; cursor: pointer; font-size: 12px;
}
.node-button:hover, .node-button.chosen { background: #183654; border-color: #397293; }
.node-button:focus-visible { outline: 2px solid #72def5; }
.node-button span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.node-button b { color: #72def5; }
.records-panel { margin-top: 16px; }
.records-title span { color: #9ebbd7; font-size: 13px; }
.table-scroll { overflow-x: auto; }
.case-table { width: 100%; min-width: 460px; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
.case-table th, .case-table td { text-align: left; padding: 11px 12px; border-bottom: 1px solid #29445f; }
.case-table th { color: #89dcec; background: #142e4b; }
.case-table td { color: #bfd3eb; }
.case-table .empty { text-align: center; color: #97b3d4; }
.footnote { margin: 16px 0; }
@media (max-width: 900px) {
  .workspace-grid { grid-template-columns: 1fr; }
  .chart { height: 420px; }
  .node-list { max-height: 220px; }
}
@media (max-width: 480px) {
  .graph-metrics { grid-template-columns: 1fr; }
  .chart { height: 350px; }
}

/* Shared visual hierarchy: module title, secondary feature title, content headings. */
.relation-header { margin-bottom: 20px; }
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
