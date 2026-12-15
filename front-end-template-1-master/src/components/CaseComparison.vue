<template>
  <section class="comparison-workspace">
    <header class="comparison-heading">
      <div class="subview-heading-copy">
        <div class="kicker">DISEASE COMPARISON / 04</div>
        <h2>多维疾病对比分析</h2>
        <p>选择两种疾病，探索病例记录规模与关联医疗资源的分布差异。</p>
      </div>
      <div class="comparison-tools">
        <el-button size="small" icon="el-icon-star-off" :disabled="!result || loading"
                   @click="saveExploration">保存对比方案</el-button>
        <el-button size="small" icon="el-icon-download" :disabled="!result || loading"
                   @click="exportComparison">导出 CSV</el-button>
      </div>
    </header>

    <div class="comparison-panel">
      <div class="selector-grid">
        <label class="selector">
          <span><i class="dot group-a"></i> 对比组 A</span>
          <el-select v-model="choiceA" filterable size="small" placeholder="选择疾病 A">
            <el-option v-for="item in diseases" :key="item.name"
                       :label="item.name + '（' + item.count + ' 条）'"
                       :value="item.name" :disabled="item.name === choiceB" />
          </el-select>
        </label>
        <el-button class="swap-button" size="small" icon="el-icon-sort"
                   :disabled="!canCompare" @click="swapGroups">交换</el-button>
        <label class="selector">
          <span><i class="dot group-b"></i> 对比组 B</span>
          <el-select v-model="choiceB" filterable size="small" placeholder="选择疾病 B">
            <el-option v-for="item in diseases" :key="item.name"
                       :label="item.name + '（' + item.count + ' 条）'"
                       :value="item.name" :disabled="item.name === choiceA" />
          </el-select>
        </label>
        <el-button class="compare-button" type="primary" size="small" icon="el-icon-data-analysis"
                   :disabled="!canCompare" :loading="loading" @click="loadComparison">
          开始对比
        </el-button>
      </div>
      <p v-if="diseases.length < 2" class="muted">至少需要两种有效的疾病类别才能进行对比。</p>
      <p v-else-if="result && (choiceA !== result.a.name || choiceB !== result.b.name)" class="notice">
        对比条件已改变，点击“开始对比”更新分析结果。
      </p>
    </div>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <div v-loading="loading" class="comparison-body">
      <template v-if="result">
        <div class="metric-grid">
          <div v-for="metric in metrics" :key="metric.label" class="metric-card">
            <div class="metric-label">{{ metric.label }}</div>
            <div class="metric-values">
              <div><small>{{ result.a.name }}</small><strong class="a-text">{{ metric.a }}</strong></div>
              <span class="versus">VS</span>
              <div><small>{{ result.b.name }}</small><strong class="b-text">{{ metric.b }}</strong></div>
            </div>
            <div class="metric-foot">{{ metric.note }}</div>
          </div>
          <div class="metric-card overlap-card">
            <div class="metric-label">共同关联资源</div>
            <div class="metric-values">
              <div><small>共同医院</small><strong>{{ result.dimensions.hospital.shared_count }}</strong></div>
              <div><small>共同科室</small><strong>{{ result.dimensions.department.shared_count }}</strong></div>
            </div>
            <div class="metric-foot">两组均出现的非空名称</div>
          </div>
        </div>

        <div class="comparison-panel">
          <div class="chart-heading">
            <div>
              <h3>医疗资源分布对比</h3>
              <p>按两组病例数之和降序排列，点击色条查看对应病例。</p>
            </div>
            <div class="chart-controls">
              <el-radio-group v-model="dimension" size="small">
                <el-radio-button label="hospital">医院分布</el-radio-button>
                <el-radio-button label="department">科室分布</el-radio-button>
              </el-radio-group>
              <el-radio-group v-model="measure" size="small">
                <el-radio-button label="count">病例数</el-radio-button>
                <el-radio-button label="percent">组内占比</el-radio-button>
              </el-radio-group>
              <el-select v-model="top" size="small" class="top-select" aria-label="展示数量">
                <el-option v-for="n in [5,10,20]" :key="n" :label="'Top ' + n" :value="n" />
              </el-select>
            </div>
          </div>
          <div class="chart-legend">
            <span><i class="dot group-a"></i>{{ result.a.name }}（{{ result.a.total }} 条）</span>
            <span><i class="dot group-b"></i>{{ result.b.name }}（{{ result.b.total }} 条）</span>
          </div>

          <div v-if="visibleRows.length" class="chart-scroll">
            <div class="paired-chart">
              <div class="axis-row">
                <span>{{ dimensionLabel }}</span>
                <div class="axis-ticks">
                  <span v-for="n in ticks" :key="n">{{ n }}{{ measure === "percent" ? "%" : "" }}</span>
                </div>
                <span class="difference-title">占比差 A−B</span>
              </div>
              <div v-for="row in visibleRows" :key="row.name" class="paired-row">
                <div class="category-name" :title="row.name">{{ row.name }}</div>
                <div class="bar-pair">
                  <button v-for="side in ['a','b']" :key="side" type="button" class="bar-line"
                          :class="'bar-' + side" :disabled="!row['count_' + side]"
                          :title="barTitle(row, side)" :aria-label="barTitle(row, side)"
                          @click="openCases(side, row.name)">
                    <span class="bar-track">
                      <span class="bar-fill" :style="{width: barWidth(row, side) + '%'}"></span>
                    </span>
                    <span class="bar-number">{{ formatValue(row, side) }}</span>
                  </button>
                </div>
                <div class="difference" :class="difference(row) > 0 ? 'a-text' : difference(row) < 0 ? 'b-text' : ''">
                  {{ difference(row) > 0 ? "+" : "" }}{{ difference(row).toFixed(1) }} pp
                </div>
              </div>
            </div>
          </div>
          <p v-else class="empty">两组均暂无有效的{{ dimensionLabel }}名称。</p>
          <p class="muted">
            当前展示 {{ visibleRows.length }} / {{ group.category_count }} 个不同{{ dimensionLabel }}名称；
            占比以各疾病组全部病例记录数为分母（包含该字段缺失的记录）。
            pp 表示百分点。
          </p>
        </div>

        <div class="comparison-panel">
          <div class="chart-heading">
            <div>
              <h3>数据覆盖与检索联动</h3>
              <p>统计结果包含全部类别；图表仅展示高频类别。</p>
            </div>
          </div>
          <div class="table-scroll">
            <table class="coverage-table">
              <thead><tr><th>统计指标</th><th>{{ result.a.name }}</th><th>{{ result.b.name }}</th></tr></thead>
              <tbody>
                <tr><td>病例记录数</td><td>{{ result.a.total }}</td><td>{{ result.b.total }}</td></tr>
                <tr v-for="row in coverageRows" :key="row.label">
                  <td>{{ row.label }}</td><td>{{ row.a }}</td><td>{{ row.b }}</td>
                </tr>
                <tr>
                  <td>查看全部病例</td>
                  <td><el-button size="small" type="text" @click="openCases('a')">检索 A 组病例</el-button></td>
                  <td><el-button size="small" type="text" @click="openCases('b')">检索 B 组病例</el-button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="muted">医院、科室共同关联仅表示名称在两组病例中均出现，并不代表疾病间的医学关联。</p>
        </div>
        <p class="muted">数据来源：当前 MySQL 病例库。统计单位为病例记录，未进行业务去重；不代表发病率、患者人数或医院诊疗能力。</p>
      </template>
      <p v-else-if="!loading && !error && diseases.length >= 2" class="empty">请选择两种不同疾病开始分析。</p>
    </div>
  </section>
</template>

<script>
import { downloadRows, comparisonRows } from "./caseExploreCsv";

export default {
  name: "CaseComparison",
  props: {
    diseases: { type: Array, default: () => [] },
    initialOptions: { type: Object, default: () => ({}) }
  },
  data() {
    return {
      choiceA: this.initialOptions.a || "", choiceB: this.initialOptions.b || "", result: null,
      dimension: this.initialOptions.dimension === "department" ? "department" : "hospital",
      measure: this.initialOptions.measure === "percent" ? "percent" : "count",
      top: [5, 10, 20].includes(this.initialOptions.top) ? this.initialOptions.top : 10,
      loading: false, error: "", requestId: 0
    };
  },
  computed: {
    canCompare() {
      const names = this.diseases.map(item => item.name);
      return !!this.choiceA && !!this.choiceB && this.choiceA !== this.choiceB &&
        names.includes(this.choiceA) && names.includes(this.choiceB);
    },
    metrics() {
      if (!this.result) return [];
      const r = this.result;
      return [
        { label: "病例记录数", a: r.a.total, b: r.b.total, note: "各疾病组全部病例记录" },
        { label: "关联医院", a: r.dimensions.hospital.distinct_a, b: r.dimensions.hospital.distinct_b, note: "非空医院名称去重" },
        { label: "关联科室", a: r.dimensions.department.distinct_a, b: r.dimensions.department.distinct_b, note: "非空科室名称去重" }
      ];
    },
    dimensionLabel() { return this.dimension === "hospital" ? "医院" : "科室"; },
    group() { return this.result ? this.result.dimensions[this.dimension] : { rows: [], category_count: 0 }; },
    visibleRows() { return this.group.rows.slice(0, this.top); },
    scaleMax() {
      if (this.measure === "percent") return 100;
      const max = this.visibleRows.reduce((value, row) => Math.max(value, row.count_a, row.count_b), 0);
      return Math.max(4, Math.ceil(max / 4) * 4);
    },
    ticks() { return [0, 1, 2, 3, 4].map(n => n * this.scaleMax / 4); },
    coverageRows() {
      if (!this.result) return [];
      const r = this.result;
      return ["hospital", "department"].flatMap(key => {
        const d = r.dimensions[key];
        const label = key === "hospital" ? "医院" : "科室";
        return [
          { label: label + "信息非空", a: d.known_a, b: d.known_b },
          { label: label + "信息缺失", a: d.missing_a, b: d.missing_b },
          { label: label + "字段覆盖率", a: this.coverage(d.known_a, r.a.total), b: this.coverage(d.known_b, r.b.total) }
        ];
      });
    }
  },
  watch: {
    diseases() { this.syncChoices(); }
  },
  mounted() { this.syncChoices(); },
  beforeDestroy() { this.requestId++; },
  methods: {
    saveExploration() {
      if (!this.result || this.loading) return;
      this.$emit("save-exploration", {
        kind: "compare", title: this.result.a.name + "与" + this.result.b.name + "对比",
        params: { a: this.result.a.name, b: this.result.b.name,
          dimension: this.dimension, measure: this.measure, top: this.top }
      });
    },
    exportComparison() {
      if (!this.result || this.loading) return;
      downloadRows(comparisonRows(this.result), "case-comparison.csv");
    },
    syncChoices() {
      const names = this.diseases.map(item => item.name);
      if (names.length < 2) {
        this.requestId++;
        this.loading = false;
        this.result = null;
        this.error = "";
        return;
      }
      if (!names.includes(this.choiceA)) this.choiceA = names[0];
      if (!names.includes(this.choiceB) || this.choiceB === this.choiceA) {
        this.choiceB = names.find(name => name !== this.choiceA) || "";
      }
      if (this.canCompare) this.loadComparison();
    },
    swapGroups() {
      const old = this.choiceA;
      this.choiceA = this.choiceB;
      this.choiceB = old;
      this.loadComparison();
    },
    async loadComparison() {
      if (!this.canCompare) return;
      const id = ++this.requestId;
      const params = { a: this.choiceA, b: this.choiceB };
      this.loading = true;
      this.error = "";
      this.result = null;
      try {
        const response = await this.$http.get("/case-explore/compare", { params });
        if (id !== this.requestId) return;
        if (response.code !== 200 || !response.data) throw new Error("Invalid comparison");
        this.result = response.data;
      } catch (error) {
        if (id === this.requestId) this.error = "对比分析失败，请检查 Flask 后端并重试。";
      } finally {
        if (id === this.requestId) this.loading = false;
      }
    },
    percent(row, side) {
      return this.result && this.result[side].total ? row["count_" + side] / this.result[side].total * 100 : 0;
    },
    difference(row) { return Math.round((this.percent(row, "a") - this.percent(row, "b")) * 10) / 10; },
    barWidth(row, side) {
      const value = this.measure === "percent" ? this.percent(row, side) : row["count_" + side];
      return Math.max(0, Math.min(100, value / this.scaleMax * 100));
    },
    formatValue(row, side) {
      return this.measure === "percent" ? this.percent(row, side).toFixed(1) + "%" : row["count_" + side];
    },
    barTitle(row, side) {
      return this.result[side].name + " · " + row.name + "：" + row["count_" + side] +
        " 条（" + this.percent(row, side).toFixed(1) + "%）";
    },
    coverage(known, total) { return total ? (known / total * 100).toFixed(1) + "%" : "—"; },
    openCases(side, name) {
      if (!this.result) return;
      const filters = { disease: this.result[side].name };
      if (name) filters[this.dimension] = name;
      this.$emit("open-search", filters);
    }
  }
};
</script>

<style scoped>
.comparison-heading, .comparison-tools { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
.comparison-tools /deep/ .el-button + .el-button { margin-left: 0; }
.comparison-workspace { padding-top: 20px; color: #dceaff; }
.kicker { color: #64cce8; font-size: 11px; letter-spacing: 1.6px; }
h2, h3 { color: #edf7ff; margin: 8px 0; }
h2 { font-size: 24px; }
h3 { font-size: 19px; }
p { color: #97b3d4; font-size: 13px; line-height: 1.8; margin: 6px 0; }
.comparison-panel, .metric-card { background: rgba(14,33,63,.94); border: 1px solid #294e79; border-radius: 9px; }
.comparison-panel { margin: 18px 0; padding: 20px; }
.selector-grid { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr) auto; gap: 16px; align-items: end; }
.selector { display: flex; flex-direction: column; gap: 9px; min-width: 0; color: #bfd3eb; font-size: 13px; }
.selector .el-select { width: 100%; }
.selector span, .chart-legend span { display: inline-flex; align-items: center; gap: 7px; }
.dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.group-a { background: #64c9ff; }
.group-b { background: #42dfb2; }
.a-text { color: #64c9ff; }
.b-text { color: #42dfb2; }
.notice { color: #f4cd8c; margin-top: 12px; }
.comparison-body { min-height: 180px; }
.metric-grid { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 14px; margin-top: 18px; }
.metric-card { padding: 17px; border-top: 2px solid #2abedb; min-width: 0; }
.metric-label { font-size: 14px; color: #b5cde8; margin-bottom: 15px; }
.metric-values { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.metric-values > div { flex: 1; min-width: 0; }
.metric-values small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #9ebbd7; }
.metric-values strong { display: block; margin: 6px 0; font-size: 29px; }
.versus { font-size: 11px; color: #7d9ab6; }
.overlap-card .metric-values strong { color: #72def5; }
.metric-foot { margin-top: 12px; color: #8da9c9; font-size: 12px; }
.chart-heading, .chart-controls, .chart-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.chart-heading { justify-content: space-between; }
.chart-controls { justify-content: flex-end; }
.chart-controls .top-select { width: 106px; }
.chart-legend { margin: 20px 0 14px; color: #bfd3eb; font-size: 12px; gap: 24px; }
.chart-scroll, .table-scroll { overflow-x: auto; }
.paired-chart { min-width: 610px; }
.axis-row, .paired-row { display: grid; grid-template-columns: minmax(120px, 23%) minmax(180px,1fr) 90px; gap: 12px; align-items: center; }
.axis-row { font-size: 11px; color: #8da9c9; margin-bottom: 7px; }
.axis-ticks { display: flex; justify-content: space-between; margin-right: 66px; }
.difference-title { text-align: right; white-space: nowrap; }
.paired-row { border-top: 1px solid #203955; padding: 9px 0; }
.category-name { font-size: 13px; overflow-wrap: anywhere; color: #c1d5ed; }
.bar-pair { display: flex; flex-direction: column; gap: 7px; min-width: 0; }
.bar-line { width: 100%; padding: 0; border: 0; background: none; display: flex; align-items: center; gap: 8px; cursor: pointer; text-align: left; }
.bar-line:disabled { cursor: default; }
.bar-line:focus-visible { outline: 2px solid #edf7ff; outline-offset: 3px; }
.bar-track { height: 11px; flex: 1; background: #203a59; border-radius: 3px; overflow: hidden; }
.bar-fill { height: 100%; display: block; border-radius: 3px; transition: width .2s ease; }
.bar-a .bar-fill { background: linear-gradient(90deg,#367bdb,#64c9ff); }
.bar-b .bar-fill { background: linear-gradient(90deg,#119b91,#42dfb2); }
.bar-line:not(:disabled):hover .bar-fill { filter: brightness(1.2); }
.bar-number { flex: 0 0 58px; text-align: right; font-size: 12px; color: #b5cde8; white-space: nowrap; }
.difference { font-size: 12px; color: #a0b9d1; text-align: right; white-space: nowrap; }
.difference.a-text { color: #64c9ff; }
.difference.b-text { color: #42dfb2; }
.coverage-table { width: 100%; min-width: 420px; border-collapse: collapse; font-size: 13px; margin-top: 12px; }
.coverage-table th, .coverage-table td { text-align: left; padding: 12px; border-bottom: 1px solid #29445f; }
.coverage-table th { background: #142e4b; color: #89dcec; }
.coverage-table td { color: #bfd3eb; }
.muted { color: #8da9c9; font-size: 12px; margin-top: 14px; }
.empty { text-align: center; padding: 35px 0; }
@media(max-width:1100px) { .metric-grid { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media(max-width:700px) {
  .selector-grid { grid-template-columns: minmax(0,1fr) auto; }
  .compare-button { justify-self: stretch; }
  .chart-controls { justify-content: flex-start; }
  .comparison-panel { padding: 14px; }
}
@media(max-width:420px) { .metric-grid { grid-template-columns: 1fr; } }
@media(prefers-reduced-motion:reduce) { .bar-fill { transition: none; } }

/* Shared visual hierarchy: module title, secondary feature title, content headings. */
.comparison-heading { margin-bottom: 20px; }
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
