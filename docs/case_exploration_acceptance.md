# 病例智能探索 · 测试与交付验收

## 1. 安装与运行

依次应用第1至第6阶段增量补丁。若此前阶段已经应用，不要重复应用。
在项目根目录执行（Windows PowerShell）：

```powershell
git apply --check case-exploration-phase6.patch
git apply case-exploration-phase6.patch
.\venv\Scripts\python.exe init_case_explore_history.py
```

历史表初始化脚本是幂等的，不清空原始病例或已有历史。重启 Flask 后端。
本阶段未修改前端文件；若前端未运行，按原启动方式启动。

```powershell
Start-Process .\start-backend.bat
# 仅当前端已关闭时：
Start-Process .\front-end-template-1-master\start-dev.bat
```

本地访问 `http://localhost:8080/caseExplore`，确认服务已正常启动。

## 2. 自动化测试

新增独立分层测试（不依赖 Flask、PyMySQL 或实际 MySQL）：

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_case_explore_architecture.py" -v
```

全模块回归测试：

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_case_explore*.py" -v
```

补丁生成环境已验证：新增16项分层测试全部通过，其中包括纯规则测试、Mock 测试、
基于 SQLite 测试适配器和合成数据的业务流程测试。SQLite 仅是测试替身，
不是本项目支持的生产数据库，也不能替代 MySQL 集成测试。
前五阶段33项 Flask 测试仍需在项目实际 Python 环境中运行，不预填为通过。

| 测试文件 | 编写的测试数 | 补丁生成时的执行状态 |
|---|---:|---|
| test_case_explore.py | 3 | 待本地回归 |
| test_case_explore_graph.py | 6 | 待本地回归 |
| test_case_explore_search.py | 7 | 待本地回归 |
| test_case_explore_compare.py | 7 | 待本地回归 |
| test_case_explore_history.py | 10 | 待本地回归 |
| test_case_explore_architecture.py | 16 | 已通过（非真实 MySQL 环境） |
| 合计 | 49 | 16项通过，33项待回归 |

## 3. 浏览器与真实数据库验收清单

请在本地逐项执行，记录实际结果和截图。不要把下列预期结果直接当作实测结果。

| 编号 | 操作 | 预期结果 | 实测 |
|---|---|---|---|
| AT-01 | 打开病例智能探索 | 总览真实数据正常，五个选项卡均可访问 | 待填写 |
| AT-02 | 切换图谱疾病 | 节点、边权和相关病例数更新 | 待填写 |
| AT-03 | 点击医院或科室节点并进入检索 | 检索条件与所选节点一致 | 待填写 |
| AT-04 | 组合关键词、疾病、医院、科室 | 返回匹配记录，无匹配时显示空结果 | 待填写 |
| AT-05 | 切换页码、页大小、编号排序 | 页面显示与请求参数一致 | 待填写 |
| AT-06 | 选择不同疾病对比，切换维度与占比 | 指标与图表更新、占比口径一致 | 待填写 |
| AT-07 | 点击对比图色条 | 自动进入高级检索并填充疾病及资源条件 | 待填写 |
| AT-08 | 分别保存三种探索方案 | 历史列表出现记录 | 待填写 |
| AT-09 | 恢复方案 | 正确跳转并恢复查询条件、重新查询 | 待填写 |
| AT-10 | 重启 Flask | 已保存探索历史仍存在 | 待填写 |
| AT-11 | 删除历史方案 | 仅删除对应历史；原始病例总数不受影响 | 待填写 |
| AT-12 | 导出检索及对比 CSV | Excel可打开，数据口径正确，不含病例正文 | 待填写 |
| AT-13 | 输入不合法的 API 参数 | 返回明确错误，不执行非法查询 | 待填写 |
| AT-14 | 安全地模拟数据库连接失败后恢复 | 显示错误、恢复后能重新查询 | 待填写 |

不要为了测试停止其他成员共享的数据库服务；连接失败测试仅针对自己的独立开发环境。

## 4. 提交前检查

```powershell
git status --short
git diff --stat
git diff --check
```

检查补丁与其他组员修改的交叉部分。只提交本模块源码、测试、设计文档以及本模块所需的入口注册。
不得提交 `.env`、API Key、数据库密码、模型权重、真实患者数据、venv、node_modules 或缓存文件。
如果 app.py、前端路由等共享文件包含其他修改，应分块暂存或与组员协调，不直接全部暂存。

## 5. 个人贡献汇总

- 独立新增病例智能探索一级页面及五个业务选项卡。
- 实现10个 REST 路由、参数绑定、关联图谱、分页检索、多维对比、历史记录持久化和 CSV 导出。
- 重构为 HTTP controller、application service、repository 和 domain 规则层。
- 应用策略模式、简单工厂模式、Repository 及构造参数依赖注入。
- 编写49个自动化测试用例（包含待本地回归的33项既有测试），提供需求分析、UML、接口文档和验收清单。
- 正式课程报告中应结合本地运行截图、实际测试结果及真实 Git 提交信息呈现，不虚构通过率或代码贡献。
