# 医疗病例智能探索与分析中心 · 需求与设计说明

## 1. 模块定位与需求

本模块是医疗疾病数据分析大屏系统的独立扩展，以现有 MySQL `cases` 表为数据源。
它提供病例记录探索，而非临床诊断、医学因果推断或疾病发病率估计。

| 编号 | 功能需求 | 对应实现 |
|---|---|---|
| FR-01 | 展示病例总数、疾病、医院、科室及疾病分布 | CaseExplore.vue；GET /overview |
| FR-02 | 选择疾病、生成关联图谱、点击节点查看病例 | CaseRelationGraph.vue；GET /graph、/graph/cases |
| FR-03 | 关键词、疾病、医院、科室组合检索，排序与分页 | CaseSearch.vue；GET /search、/search/options |
| FR-04 | 比较两种疾病的病例规模、资源分布、共同资源与覆盖率 | CaseComparison.vue；GET /compare |
| FR-05 | 保存探索条件、分页浏览、恢复和删除方案 | CaseExplorationHistory.vue；GET/POST/DELETE /history |
| FR-06 | 导出筛选后的病例元数据与对比统计 | GET /search/export；caseExploreCsv.js |

非功能需求：

- NFR-01：模块化与可维护性。接口、业务编排、数据库访问、纯业务规则分别实现。
- NFR-02：数据完整性。原始 `cases` 表仅查询；探索方案写入独立的 `case_explore_history` 表。
- NFR-03：输入与资源约束。查询值采用参数绑定；动态字段名使用固定白名单；分页及导出设置上限。
- NFR-04：异常处理。后端返回统一 JSON 错误，前端提供错误提示；数据库连接在正常和异常路径均关闭。
- NFR-05：可测试性。服务层通过构造参数接收数据访问对象；纯业务规则不依赖 Flask 或数据库。
- NFR-06：隐私边界。界面和 CSV 只输出病例编号、疾病类别、医院、科室或汇总数据；不输出病例正文和患者姓名等字段。
- NFR-07：本地部署边界。本版沿用原系统访问方式，历史记录为共享数据，无独立身份认证、授权和用户隔离；不适合直接对公网或真实敏感医疗业务开放。

## 2. 总体架构

```mermaid
flowchart TB
    U[System user] --> V[Vue / Element UI]
    V --> C[Case exploration Blueprint]
    C --> S[Application service]
    S --> R[Repository]
    C --> D[Domain validation]
    S --> D
    R --> D
    R --> M[(MySQL)]
    M --- T[cases - read only]
    M --- H[case_explore_history - read and write]
```

### 2.1 文件与职责

| 文件 | 职责 |
|---|---|
| blueprint/case_explore.py | Flask Blueprint、HTTP 参数校验、状态码、响应与异常日志 |
| case_exploration/service.py | CaseExplorationService：编排查询、构建图谱、汇总对比、历史条件转换与 CSV 序列化 |
| case_exploration/repository.py | CaseExplorationRepository：SQL 查询、参数绑定、连接和事务生命周期 |
| case_exploration/domain.py | 字段白名单、查询条件构造、关联图谱与对比规则、策略工厂、CSV 单元格防护 |
| CaseExplore.vue | 五个选项卡、总览、组件联动、保存对话框和历史恢复 |
| CaseRelationGraph.vue | ECharts 图谱、节点详情、关联病例下钻 |
| CaseSearch.vue | 组合检索、分页、排序、基本信息与导出 |
| CaseComparison.vue | 对比指标、双系列分布、占比、检索跳转 |
| CaseExplorationHistory.vue | 探索方案分页、恢复、删除确认 |
| caseExploreCsv.js | CSV 内容构建及浏览器下载 |
| init_case_explore_history.py | 幂等创建历史表 |

## 3. UML 用例图

以下为 PlantUML 源码，可在支持 PlantUML 的编辑器中渲染。

```plantuml
@startuml
left to right direction
actor "系统使用者" as User
rectangle "医疗病例智能探索与分析中心" {
  usecase "查看数据总览" as UC1
  usecase "探索关联图谱" as UC2
  usecase "查看关联病例" as UC21
  usecase "高级检索病例" as UC3
  usecase "多维对比疾病" as UC4
  usecase "保存探索方案" as UC5
  usecase "浏览历史方案" as UC6
  usecase "恢复探索方案" as UC7
  usecase "删除探索方案" as UC8
  usecase "导出检索结果" as UC9
  usecase "导出对比统计" as UC10
}
User --> UC1
User --> UC2
User --> UC21
User --> UC3
User --> UC4
User --> UC5
User --> UC6
User --> UC7
User --> UC8
User --> UC9
User --> UC10
UC21 ..> UC2 : <<extend>>
UC7 ..> UC6 : <<extend>>
UC8 ..> UC6 : <<extend>>
UC9 ..> UC3 : <<extend>>
UC10 ..> UC4 : <<extend>>
@enduml
```

## 4. UML 类图与设计模式

```mermaid
classDiagram
    class CaseExplorationService {
        +repository
        +overview()
        +graph(disease)
        +graph_cases(disease, kind, name)
        +search_options()
        +search(keyword, filters, order, page, page_size)
        +compare(disease_a, disease_b)
        +list_history(page)
        +save_history(title, kind, params)
        +delete_history(item_id)
        +export_search(params)
    }
    class CaseExplorationRepository {
        +connection_factory
        +cursor_type
        -_cursor(write)
        +overview()
        +graph_data(disease)
        +graph_cases(disease, kind, name)
        +search_options()
        +search(keyword, filters, order, page, page_size)
        +comparison_data(disease_a, disease_b)
        +list_history(page)
        +save_history(title, kind, params)
        +delete_history(item_id)
        +export_records(params)
    }
    class HistoryPlanStrategy {
        <<abstract>>
        +field(raw, key, max_length, default)
        +normalize(raw)*
    }
    class SearchPlanStrategy {
        +normalize(raw)
    }
    class GraphPlanStrategy {
        +normalize(raw)
    }
    class ComparisonPlanStrategy {
        +normalize(raw)
    }
    class HistoryPlanFactory {
        +create(kind)
    }
    CaseExplorationService --> CaseExplorationRepository : delegates
    CaseExplorationService ..> HistoryPlanFactory : via normalization
    HistoryPlanFactory ..> HistoryPlanStrategy : creates
    HistoryPlanStrategy <|-- SearchPlanStrategy
    HistoryPlanStrategy <|-- GraphPlanStrategy
    HistoryPlanStrategy <|-- ComparisonPlanStrategy
```

### 4.1 实际应用的模式

**策略模式（Strategy）**：`HistoryPlanStrategy` 定义统一的 `normalize(raw)` 接口。
`SearchPlanStrategy`、`GraphPlanStrategy`、`ComparisonPlanStrategy` 分别实现不同探索方案的校验和规范化。
例如，图谱方案必须指定疾病，对比方案必须选择不同疾病，检索方案则校验筛选字段和排序方式。

**简单工厂模式（Simple Factory）**：`HistoryPlanFactory.create(kind)` 根据类型白名单实例化对应策略。
新增探索类型时，可新增具体策略并更新工厂映射；还需相应扩展前端和类型白名单。
这是简单工厂，不是 GoF 工厂方法模式或抽象工厂模式。

**外观式应用服务（Facade-style service）**：`CaseExplorationService` 为 HTTP 层提供统一的业务入口，
隐藏 SQL 操作、图谱构建和结果序列化细节。接口层只负责请求处理和响应。

**Repository 数据访问模式与依赖注入**：`CaseExplorationRepository` 集中管理 SQL 和事务。
构造函数接收连接工厂和游标类型；应用服务构造函数接收 repository。
因此单元测试可用 Mock 或测试数据库适配器替代真实 MySQL，而无需启动 Web 服务。

### 4.2 高内聚、低耦合

- SQL 不再散落于 Flask 路由；接口层与数据库访问细节分离。
- 纯规则模块不导入 Flask、PyMySQL 或前端代码。
- 查询筛选条件构造函数同时用于分页检索与 CSV 导出，避免两个实现的筛选口径不一致。
- 图谱、检索、对比和历史共用现有路由，通过明确的 Vue 组件事件实现联动。
- 连接管理与写事务集中在 `_cursor()`，读取失败也会关闭连接；写入失败执行回滚。

## 5. UML 时序图

### 5.1 疾病关联图谱与病例下钻

```mermaid
sequenceDiagram
    actor U as User
    participant V as Graph component
    participant C as Flask controller
    participant S as Application service
    participant R as Repository
    participant M as MySQL
    U->>V: Select disease
    V->>C: GET /case-explore/graph
    C->>S: graph(disease)
    S->>R: graph_data(disease)
    R->>M: Bound queries for counts and groups
    M-->>R: Case totals and resource counts
    R-->>S: Raw grouped records
    S-->>C: Nodes and weighted edges
    C-->>V: JSON response
    V-->>U: Render interactive graph
    U->>V: Select resource node
    V->>C: GET /case-explore/graph/cases
    C->>S: graph_cases(disease, kind, name)
    S->>R: graph_cases(disease, kind, name)
    R->>M: Query matching case metadata
    M-->>R: Count and records
    R-->>S: Matching records
    S-->>C: Result
    C-->>V: JSON response
    V-->>U: Show associated cases
```

### 5.2 探索方案保存与恢复

```mermaid
sequenceDiagram
    actor U as User
    participant V as Vue components
    participant C as Flask controller
    participant F as Strategy factory
    participant S as Application service
    participant R as Repository
    participant M as MySQL
    U->>V: Save applied query
    V->>C: POST /case-explore/history
    C->>F: Select and apply validation strategy
    F-->>C: Normalized parameters
    C->>S: save_history(title, kind, params)
    S->>F: Validate at service boundary
    F-->>S: Validated parameters
    S->>R: Save plan
    R->>M: INSERT history record
    M-->>R: Record ID
    R->>M: COMMIT
    R-->>S: Record ID
    S-->>C: Result
    C-->>V: Success JSON
    U->>V: Open history
    V->>C: GET /case-explore/history
    C->>S: list_history(page)
    S->>R: list_history(page)
    R->>M: Read saved plans
    M-->>R: History records
    R-->>S: Records
    S-->>C: Normalized saved parameters
    C-->>V: JSON response
    U->>V: Restore plan
    V->>V: Restore filters and target tab
    V->>C: Request current analysis data
    C-->>V: Recomputed result
```

## 6. 数据设计

本模块不修改原有病例表。仅使用已验证的字段：`id`、`type`、`docHospital`、`department`。
探索记录表与病例表没有外键关系，因为保存的是查询条件而不是病例快照。

| 表 | 字段 | 说明 |
|---|---|---|
| cases | id | 病例记录编号 |
| cases | type | 疾病类别 |
| cases | docHospital | 医院名称 |
| cases | department | 科室名称 |
| case_explore_history | id BIGINT UNSIGNED | 自增主键 |
| case_explore_history | title VARCHAR(120) | 方案名称 |
| case_explore_history | kind VARCHAR(16) | search / graph / compare |
| case_explore_history | params_json TEXT | 经策略校验的查询条件 JSON |
| case_explore_history | created_at DATETIME | 保存时间，由数据库生成 |

## 7. 统计和使用限制

1. 统计对象是数据库病例记录，不是去重后的患者。医院与科室是名称统计，不代表经标准化的机构实体。
2. 图谱中的关联边是数据库记录的共现计数，并非医学因果关系。
3. 对比占比以各疾病组全部病例记录数为分母；字段缺失单独统计。图表最多展示每维度20个高频名称。
4. 图谱每种资源类型最多展示8个节点，节点关联列表最多展示20条记录，可跳转分页检索。
5. 查询分页支持每页10/20/50条，医院和科室下拉选项最多1000个；支持手动输入全称。
6. 检索导出最多5000条，超限明确返回错误，不静默截断。
7. 历史方案仅保存过滤条件，恢复时查询当前数据库，因此可能与保存时结果不同。
8. 本版不提供患者身份信息、医学诊断功能、实时推送、语义检索或跨用户隔离；这些不是当前已实现功能。
