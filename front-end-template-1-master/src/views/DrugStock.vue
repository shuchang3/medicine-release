<template>
  <div class="drug-stock">
    <dv-border-box-13 class="section">
      <div class="section-inner">
        <div class="section-title">药品库存管理</div>
        <div class="filters">
          <span>药品分类</span>
          <el-select v-model="category" size="small" :disabled="busy">
            <el-option label="全部" value="" />
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
          <el-radio-group v-model="warnFilter" :disabled="busy">
            <el-radio :label="0">全部药品</el-radio>
            <el-radio :label="1">仅预警药品</el-radio>
          </el-radio-group>
          <button
            class="btn btn-primary btn-sm"
            :disabled="busy"
            @click="search"
          >
            查询
          </button>
          <button class="btn btn-sm" :disabled="busy" @click="reset">
            重置
          </button>
          <button
            class="btn btn-primary btn-sm"
            :disabled="busy"
            @click="openForm()"
          >
            新增药品
          </button>
        </div>
        <el-table
          v-loading="loading"
          :data="rows"
          :row-class-name="rowClass"
          class="stock-table"
          style="width: 100%"
        >
          <el-table-column label="序号" width="65">
            <template slot-scope="scope">{{
              (page - 1) * size + scope.$index + 1
            }}</template>
          </el-table-column>
          <el-table-column
            prop="drug_name"
            label="药品名称"
            min-width="120"
            show-overflow-tooltip
          />
          <el-table-column
            prop="spec"
            label="规格"
            min-width="90"
            show-overflow-tooltip
          />
          <el-table-column prop="category" label="分类" width="75" />
          <el-table-column prop="stock_num" label="当前库存" width="100" />
          <el-table-column prop="warn_num" label="预警阈值" width="100" />
          <el-table-column
            prop="producer"
            label="生产厂家"
            min-width="130"
            show-overflow-tooltip
          />
          <el-table-column prop="create_time" label="创建时间" width="175" />
          <el-table-column label="操作" width="225">
            <template slot-scope="scope">
              <button
                class="btn btn-xs btn-primary"
                :disabled="busy"
                @click="openForm(scope.row)"
              >
                编辑
              </button>
              <button
                class="btn btn-xs btn-danger"
                :disabled="busy"
                @click="remove(scope.row)"
              >
                删除
              </button>
              <button
                class="btn btn-xs btn-outline"
                :disabled="busy"
                @click="openRecords(scope.row)"
              >
                库存记录
              </button>
            </template>
          </el-table-column>
        </el-table>
        <div class="pagination">
          <button
            class="btn btn-sm"
            :disabled="busy || page <= 1"
            @click="load(page - 1)"
          >
            上一页
          </button>
          <span class="page-info"
            >第 {{ page }} / {{ totalPages }} 页，共 {{ total }} 条药品</span
          >
          <span class="page-jump"
            >跳转到
            <input
              v-model.number="pageInput"
              type="number"
              min="1"
              :max="totalPages"
              class="page-input"
              :disabled="busy"
              @keyup.enter="jump"
            />
            页
          </span>
          <button
            class="btn btn-sm"
            :disabled="busy || page >= totalPages"
            @click="load(page + 1)"
          >
            下一页
          </button>
        </div>
      </div>
    </dv-border-box-13>
    <el-dialog
      :title="form.id ? '编辑药品' : '新增药品'"
      :visible.sync="formVisible"
      width="500px"
      :close-on-click-modal="false"
      :close-on-press-escape="!saving"
      :show-close="!saving"
    >
      <el-form
        ref="drugForm"
        :model="form"
        :rules="rules"
        label-width="100px"
        :disabled="saving"
      >
        <el-form-item label="药品名称" prop="drug_name"
          ><el-input v-model.trim="form.drug_name" maxlength="100"
        /></el-form-item>
        <el-form-item label="规格" prop="spec"
          ><el-input v-model.trim="form.spec" maxlength="100"
        /></el-form-item>
        <el-form-item label="药品分类" prop="category">
          <el-select v-model="form.category"
            ><el-option v-for="c in categories" :key="c" :label="c" :value="c"
          /></el-select>
        </el-form-item>
        <el-form-item label="当前库存" prop="stock_num"
          ><el-input-number
            v-model="form.stock_num"
            :min="0"
            :max="maxInt"
            :precision="0"
        /></el-form-item>
        <el-form-item label="预警阈值" prop="warn_num"
          ><el-input-number
            v-model="form.warn_num"
            :min="0"
            :max="maxInt"
            :precision="0"
        /></el-form-item>
        <el-form-item label="生产厂家" prop="producer"
          ><el-input v-model.trim="form.producer" maxlength="100"
        /></el-form-item>
      </el-form>
      <span slot="footer">
        <el-button :disabled="saving" @click="formVisible = false"
          >取消</el-button
        >
        <el-button
          type="primary"
          :loading="saving"
          :disabled="saving"
          @click="submit"
          >确定</el-button
        >
      </span>
    </el-dialog>
    <el-dialog
      title="库存变更流水"
      :visible.sync="recordVisible"
      width="650px"
      :close-on-click-modal="false"
    >
      <el-table v-loading="recordLoading" :data="records" max-height="400">
        <el-table-column prop="change_num" label="变更数量" width="100" />
        <el-table-column prop="remark" label="备注" />
        <el-table-column prop="create_time" label="变更时间" width="175" />
      </el-table>
      <span slot="footer"
        ><el-button @click="recordVisible = false">关闭</el-button></span
      >
    </el-dialog>
  </div>
</template>

<script>
const MAX_INT = 2147483647;
const emptyForm = () => ({
  drug_name: "",
  spec: "",
  category: "",
  stock_num: 0,
  warn_num: 10,
  producer: "",
});
const integerRule = (rule, value, callback) => {
  if (!Number.isInteger(value) || value < 0 || value > MAX_INT)
    callback(new Error("请输入有效的非负整数"));
  else callback();
};
export default {
  name: "DrugStock",
  data() {
    return {
      categories: ["内服", "外用", "注射"],
      maxInt: MAX_INT,
      category: "",
      warnFilter: 0,
      applied: { category: "", warn_filter: 0 },
      page: 1,
      pageInput: 1,
      size: 10,
      total: 0,
      rows: [],
      loading: false,
      saving: false,
      deleting: false,
      recordLoading: false,
      formVisible: false,
      recordVisible: false,
      form: emptyForm(),
      records: [],
      rules: {
        drug_name: [
          {
            required: true,
            whitespace: true,
            message: "请输入药品名称",
            trigger: "blur",
          },
        ],
        category: [
          { required: true, message: "请选择药品分类", trigger: "change" },
        ],
        stock_num: [{ validator: integerRule, trigger: "change" }],
        warn_num: [{ validator: integerRule, trigger: "change" }],
      },
    };
  },
  computed: {
    totalPages() {
      return Math.max(1, Math.ceil(this.total / this.size));
    },
    busy() {
      return this.loading || this.saving || this.deleting || this.recordLoading;
    },
  },
  created() {
    this.load(1);
  },
  methods: {
    // 原 Axios 拦截器已返回 JSON；开发代理会剥离 /api。
    async api(method, action, data) {
      const res = await this.$http.request({
        method,
        url: "/drug/" + action,
        ...(method === "get" || method === "delete"
          ? { params: data }
          : { data }),
      });
      if (!res || res.code !== 200)
        throw new Error((res && res.msg) || "请求失败");
      return res.data;
    },
    error(e) {
      this.$message.error(
        (e.response && e.response.data && e.response.data.msg) ||
          e.message ||
          "请求失败，请稍后重试",
      );
    },
    rowClass({ row }) {
      return row.stock_num < row.warn_num ? "warning-row" : "";
    },
    async load(target) {
      if (this.loading) return;
      this.loading = true;
      try {
        let data = await this.api("get", "list", {
          ...this.applied,
          page: target,
          size: this.size,
        });
        const last = Math.max(1, Math.ceil(data.total / this.size));
        if (target > last) {
          target = last;
          data = await this.api("get", "list", {
            ...this.applied,
            page: target,
            size: this.size,
          });
        }
        this.rows = data.list;
        this.total = data.total;
        this.page = this.pageInput = target;
      } catch (e) {
        this.rows = [];
        this.total = 0;
        this.page = this.pageInput = 1;
        this.error(e);
      } finally {
        this.loading = false;
      }
    },
    search() {
      if (this.busy) return;
      this.applied = { category: this.category, warn_filter: this.warnFilter };
      return this.load(1);
    },
    reset() {
      this.category = "";
      this.warnFilter = 0;
      return this.search();
    },
    jump() {
      if (this.busy) return;
      if (
        !Number.isInteger(this.pageInput) ||
        this.pageInput < 1 ||
        this.pageInput > this.totalPages
      ) {
        this.pageInput = this.page;
        this.$message.error("请输入有效页码");
        return;
      }
      this.load(this.pageInput);
    },
    openForm(row) {
      if (this.busy) return;
      this.form = row
        ? {
            ...emptyForm(),
            ...row,
            spec: row.spec || "",
            producer: row.producer || "",
          }
        : emptyForm();
      this.formVisible = true;
      this.$nextTick(() => {
        if (this.$refs.drugForm) this.$refs.drugForm.clearValidate();
      });
    },
    async submit() {
      if (this.saving) return;
      this.saving = true;
      try {
        const valid = await new Promise((resolve) =>
          this.$refs.drugForm.validate(resolve),
        );
        if (!valid) return;
        const editing = !!this.form.id;
        await this.api(
          editing ? "put" : "post",
          editing ? "update" : "add",
          this.form,
        );
        this.$message.success(editing ? "修改成功" : "新增成功");
        this.formVisible = false;
        await this.load(editing ? this.page : 1);
      } catch (e) {
        this.error(e);
      } finally {
        this.saving = false;
      }
    },
    async remove(row) {
      if (this.busy) return;
      this.deleting = true;
      try {
        try {
          await this.$confirm("确认删除该药品吗？", "提示", {
            type: "warning",
            confirmButtonText: "确定",
            cancelButtonText: "取消",
          });
        } catch (e) {
          if (e === "cancel" || e === "close") return;
          throw e;
        }
        await this.api("delete", "delete", { id: row.id });
        this.$message.success("删除成功");
        await this.load(this.page);
      } catch (e) {
        this.error(e);
      } finally {
        this.deleting = false;
      }
    },
    async openRecords(row) {
      if (this.busy) return;
      this.records = [];
      this.recordVisible = true;
      this.recordLoading = true;
      try {
        this.records = await this.api("get", "record", { drug_id: row.id });
      } catch (e) {
        this.error(e);
      } finally {
        this.recordLoading = false;
      }
    },
  },
};
</script>

<style scoped>
.drug-stock {
  width: 100%;
  color: #fff;
  padding-bottom: 20px;
}
.section {
  padding: 8px;
}
.section-inner {
  padding: 15px 20px;
}
.section-title {
  color: #3f96a5;
  font-size: 18px;
  font-weight: bold;
  margin-bottom: 15px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-bottom: 15px;
  font-size: 13px;
}
.filters .el-select {
  width: 135px;
}
.filters /deep/ .el-radio {
  color: #b2c6de;
}
.stock-table {
  background: transparent;
  color: #fff;
  font-size: 12px;
}
.stock-table /deep/ th {
  background: #153d74;
  color: #fff;
}
.stock-table /deep/ tr {
  background: #071831;
}
.stock-table /deep/ tr:nth-child(2n) {
  background: #0a203f;
}
.stock-table /deep/ td,
.stock-table /deep/ th.is-leaf {
  border-bottom-color: #224a81;
}
.stock-table /deep/ .el-table__body tr:hover > td {
  background: #1b2d4a;
}
.stock-table /deep/ .warning-row,
.stock-table /deep/ .warning-row .btn {
  color: #ff7777;
}
.stock-table /deep/ .warning-row .btn {
  background: #1b2d4a;
  border-color: #ff7777;
}
.stock-table /deep/ .el-table__empty-text {
  color: #b2c6de;
}
.stock-table::before {
  background: #224a81;
}
.pagination {
  margin-top: 10px;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  font-size: 12px;
  color: #b2c6de;
}
.page-info {
  white-space: nowrap;
}
.page-jump {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.page-input {
  width: 52px;
  padding: 3px 6px;
  border-radius: 12px;
  border: 1px solid #3f96a5;
  background: transparent;
  color: #fff;
  text-align: center;
}
.btn {
  border-radius: 20px;
  border: 1px solid transparent;
  background: #1b2d4a;
  color: #52a2e4;
  cursor: pointer;
  transition: all 0.2s;
}
.btn:hover {
  background: #23406a;
}
.btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn-xs {
  font-size: 11px;
  padding: 3px 10px;
  margin-right: 4px;
}
.btn-sm {
  font-size: 12px;
  padding: 5px 14px;
}
.btn-primary {
  background: #1c6fe9;
  color: #fff;
}
.btn-danger {
  background: #e53935;
  color: #fff;
}
.btn-outline {
  background: transparent;
  border-color: #52a2e4;
}
</style>
