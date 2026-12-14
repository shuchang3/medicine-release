# 病例智能探索 · REST API 接口说明

Flask Blueprint 前缀：`/case-explore`。前端通过现有 `/api` 开发代理访问。
第六阶段不改变第五阶段已经交付的10个路由声明和正常响应结构。

普通成功响应：

```json
{"code": 200, "msg": "success", "data": {}}
```

普通失败响应包含 `code`、`msg`、`data:null`，HTTP 状态码对应错误。
CSV 成功响应例外：直接返回 UTF-8 BOM 编码的 `text/csv` 文件。

| 方法 | 路径（相对前缀） | 请求参数 | data / 响应 |
|---|---|---|---|
| GET | /overview | 无 | summary、diseases |
| GET | /graph | disease（必填） | disease、total_cases、nodes、links、limit_per_dimension |
| GET | /graph/cases | disease；kind=disease/hospital/department；name（医院或科室节点必填） | total、records、limit |
| GET | /search/options | 无 | hospital、department 名称数组 |
| GET | /search | keyword、disease、hospital、department、order、page、page_size | total、page、page_size、records |
| GET | /compare | a、b（不同疾病类别） | a、b、dimensions、top_limit |
| GET | /history | page（默认1） | records、total、page、page_size |
| POST | /history | JSON: title、kind、params | id |
| DELETE | /history/<item_id> | 历史方案编号 | id |
| GET | /search/export | keyword、disease、hospital、department、order | CSV 文件 |

## 检索参数

- `keyword`：不超过100字符，在病例编号、疾病、医院和科室中做字面部分匹配。
- `disease`、`hospital`、`department`：非空时精确匹配，单字段最多255字符。
- `order`：newest（编号降序，默认）或 oldest（编号升序），不代表就诊时间。
- `page`：1 至 100000；超出实际结果页数时回到最后一页。
- `page_size`：10（默认）、20、50。
- 多个非空筛选条件使用 AND 组合。关键词内部的四个匹配字段使用 OR。
- `records` 中仅包含 `id`、`disease`、`hospital`、`department`。

## 关联图谱及对比响应

图谱节点：`id`、`name`、`kind`、`count`；关联边：`source`、`target`、`count`。
`/compare` 的 a、b 分别包含 name 和 total；
dimensions 中包含 hospital 与 department 两个分组，分组字段：

- distinct_a / distinct_b：非空名称去重数量。
- shared_count：两组共同出现的名称数量。
- known_a / known_b、missing_a / missing_b：非空及缺失记录数。
- category_count：两个组非空名称并集的数量。
- rows：每项包含 name、count_a、count_b，最多20项，按合计病例数降序排列。

## 历史方案请求示例

检索方案：

```json
{
  "title": "感冒病例检索",
  "kind": "search",
  "params": {"disease": "感冒", "keyword": "", "hospital": "", "department": "", "order": "newest"}
}
```

图谱方案：

```json
{"title":"感冒关联图谱","kind":"graph","params":{"disease":"感冒"}}
```

对比方案：

```json
{
  "title":"感冒与胃炎对比",
  "kind":"compare",
  "params":{"a":"感冒","b":"胃炎","dimension":"hospital","measure":"count","top":10}
}
```

其中 compare 的 `dimension` 支持 hospital/department，`measure` 支持 count/percent，
`top` 支持整数 5/10/20。历史名称长度1至120字符，未知参数不写入。
历史列表的记录含 id、title、kind、params、created_at，默认每页15条。

## 错误与限制

- 400：参数不合法、重复对比对象、导出超限等。
- 404：图谱或对比的疾病没有匹配病例、历史方案不存在等。
- 500：数据库或内部处理失败。
- 导出检索结果最多5000条病例；CSV 对公式型文本进行转义。
- 历史查询与写入前，必须运行 `init_case_explore_history.py`。
- 当前为共享本地开发模块，没有独立鉴权机制。不要直接部署至公网。
