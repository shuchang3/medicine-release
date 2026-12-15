
# 医疗疾病数据分析大屏可视化系统

> 📖 **环境配置、启动步骤、常见问题排查**详见 **[docs/运行手册.md](docs/运行手册.md)**

AI 对话模块交付材料：[交付索引](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-第6步交付清单.md) · [模块说明](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-模块说明.md) · [交互时序图](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-交互时序图.md) · [演示与答辩](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-演示与答辩材料.md) · [验收报告](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-第5步测试与验收报告.md)。

病例智能探索模块交付材料：[需求与设计说明（含 UML）](docs/case_exploration_design.md) · [REST API 接口说明](docs/case_exploration_api.md) · [测试与交付验收](docs/case_exploration_acceptance.md)。

## 项目简介

本项目是一个基于Python和Vue.js的医疗疾病数据分析可视化系统，集成了数据分析、机器学习预测、报告生成、AI智能对话和病例智能探索等功能。系统采用深蓝色科技风格UI设计，提供直观的数据可视化展示和智能的医疗咨询服务。

## 核心功能

### 1. 数据可视化大屏
- 实时展示医疗数据统计信息
- 疾病分布地图可视化
- 多维度数据图表展示（饼图、柱状图、折线图等）
- 动态数据更新和交互

### 2. 疾病预测分析
- 基于机器学习的疾病预测模型
- 支持多种算法（随机森林、SVM、神经网络等）
- 预测结果可视化展示
- 模型性能评估指标

### 3. 数据管理
- 医疗数据表格展示
- 数据筛选和排序功能
- 数据导入导出
- 数据统计分析

### 4. 报告生成
- 自动生成数据分析报告
- 支持多种报告格式
- 可定制报告模板
- 报告下载和打印

### 5. AI医疗助手
- **多对话管理**：支持创建、切换、重命名、删除多个对话
- **智能问答**：基于DeepSeek大模型的医疗咨询服务
- **快速咨询**：提供常见医疗问题快速入口
- **Markdown支持**：AI回复支持富文本格式显示
- **本地历史**：同一浏览器来源保存对话，清理超过30天未更新的记录，支持刷新后恢复
- **会话正确性**：历史按对话隔离，回复按原请求归属，等待时可切换其他对话
- **异常恢复**：支持取消、重试、放弃和重连，断线后不自动重发旧问题

### 6. 医疗病例智能探索与分析中心
- **数据总览**：展示病例记录总数、疾病类别、关联医院、科室数量及疾病分布。
- **关联图谱**：基于 ECharts 展示疾病与医院、科室在病例记录中的共现关系，支持节点交互、关联病例查看及检索联动。
- **病例高级检索**：支持关键词、疾病、医院、科室组合筛选，病例编号排序、分页及基本信息查看。
- **多维对比分析**：对比两种疾病的病例记录规模、医院与科室分布、共同资源及记录占比，支持图表与检索联动。
- **探索历史**：支持检索、图谱、对比方案的保存、分页浏览、恢复与删除；恢复时根据保存的条件重新查询当前数据库。
- **数据导出**：支持筛选后的病例基本信息和疾病对比统计 CSV 导出；检索导出最多 5000 条记录。
- **数据边界**：原始 `cases` 表仅供本模块查询，探索方案独立保存至 `case_explore_history` 表，不保存病例正文或患者姓名。

## 技术栈

### 后端技术
- **Python 3.8+**
- **Flask**: Web框架
- **Flask-SocketIO**: WebSocket通信
- **SQLAlchemy**: ORM数据库操作
- **Pandas**: 数据处理和分析
- **Scikit-learn**: 机器学习算法
- **OpenAI SDK**: 集成DeepSeek API
- **NumPy**: 数值计算

### 前端技术
- **Vue.js 2.x**: 前端框架
- **Vue Router**: 路由管理
- **Element UI**: UI组件库
- **ECharts**: 数据可视化图表
- **Socket.IO Client**: WebSocket客户端
- **Marked**: Markdown解析
- **Axios**: HTTP请求

### 数据库
- **MySQL 5.7+ / 8.0+**：作为病例数据和爬虫数据的主存储（`medicalinfo` 数据库）
- **SQLite (`data/data.db`)**：历史示例 / 轻量级测试（可选，不再作为主数据源）

## 项目结构

```
基于python医疗疾病数据分析大屏可视化系统/
│
├── app.py                       # Flask 主应用入口（REST API、数据管理、报告生成等）
├── websocket_chat.py            # WebSocket 服务（AI 医疗助手，对接 DeepSeek）
├── requirements.txt             # Python 依赖包
├── .env                         # 环境配置文件（DeepSeek & 数据库等）
├── medicalinfo.sql              # MySQL 初始化脚本（病例数据表结构和示例数据）
├── init_case_explore_history.py # 病例探索历史表增量初始化脚本
├── start-websocket.bat         # Windows 聊天服务启动脚本
│
├── blueprint/                   # 后端业务接口模块
│   ├── case_explore.py           # 病例探索 Flask Blueprint（REST API）
│   └── ...
│
├── case_exploration/            # 病例探索独立业务模块
│   ├── __init__.py
│   ├── service.py               # 应用服务与业务编排
│   ├── repository.py            # SQL 查询、数据访问与事务管理
│   └── domain.py                # 业务规则、策略模式与简单工厂模式
│
├── tests/                       # 自动化测试
│   ├── test_case_explore*.py    # 病例探索模块回归测试
│   └── ...
│
├── docs/                        # 项目设计、运行与交付文档
│   ├── case_exploration_design.md
│   ├── case_exploration_api.md
│   ├── case_exploration_acceptance.md
│   └── ...
│
├── spiders/                     # 爬虫与定时任务模块
│   ├── spiderMain.py            # 爬虫主程序（按疾病爬取病例）
│   ├── spiderDetail.py          # 详情页解析
│   ├── data_sync_manager.py     # CSV -> MySQL 数据同步
│   ├── model_trainer.py         # 定时训练 / 评估模型
│   ├── start_scheduler.py       # 定时任务统一入口（APScheduler）
│   └── ...
│
├── utils/                       # 工具模块
│   ├── __init__.py
│   ├── db_config.py             # 统一数据库配置（从 .env 读取 DB_*）
│   ├── query.py                 # 通用 MySQL 查询封装
│   └── ...
│
├── machine/                     # 机器学习 / AI 模块
│   ├── __init__.py
│   ├── tree.py                  # BERT 模型与相似病例检索（MedicalAI）
│   └── ...
│
└── front-end-template-1-master/  # Vue前端项目
    ├── package.json              # 前端依赖配置
    ├── vue.config.js            # Vue配置
    │
    ├── public/                  # 静态资源
    │   └── index.html
    │
    └── src/                     # 源代码
        ├── main.js              # 入口文件
        ├── App.vue              # 根组件
        │
        ├── router/              # 路由配置
        │   └── index.js
        │
        ├── views/               # 页面组件
        │   ├── Index.vue        # 首页大屏
        │   ├── Pred.vue         # 疾病预测
        │   ├── TableData.vue    # 数据管理
        │   ├── Report.vue       # 报告生成
        │   ├── AiChat.vue       # AI医疗助手
        │   └── CaseExplore.vue  # 病例智能探索与分析中心
        │
        ├── components/          # 公共组件
        │   ├── Header.vue       # 导航栏
        │   ├── CaseRelationGraph.vue      # 疾病关联图谱
        │   ├── CaseSearch.vue            # 病例高级检索
        │   ├── CaseComparison.vue        # 多维疾病对比
        │   ├── CaseExplorationHistory.vue # 探索历史管理
        │   ├── caseExploreCsv.js         # CSV 导出工具
        │   └── ...
        │
        └── assets/              # 静态资源
            ├── css/
            ├── images/
            └── ...
```

## 模型权重获取（首次运行必做）

`machine/medical_model.pth`（390.22 MB）与 `machine/bert-base-chinese/pytorch_model.bin`（392.51 MB）
体积较大，**未纳入 git 仓库**（避免占用 LFS 配额、拖慢克隆），从
[v1.0-weights Release](https://github.com/jully-91/medical-data-visualization/releases/tag/v1.0-weights) 下载。

### 方式一：一键下载脚本（推荐）

在项目根目录（与 `app.py` 同级）执行：

```powershell
.\venv\Scripts\python.exe download_weights.py
```

脚本会自动下载两个权重、放到正确目录，并校验文件大小（已存在且大小正确则跳过，支持断点续传）。

### 方式二：手动下载

| 文件 | 下载地址 | 放置路径 |
|---|---|---|
| `medical_model.pth` | [点击下载](https://github.com/jully-91/medical-data-visualization/releases/download/v1.0-weights/medical_model.pth) | `machine/medical_model.pth` |
| `pytorch_model.bin` | [点击下载](https://github.com/jully-91/medical-data-visualization/releases/download/v1.0-weights/pytorch_model.bin) | `machine/bert-base-chinese/pytorch_model.bin` |

也可用命令行下载（Windows PowerShell）：

```powershell
curl.exe -L -o machine/medical_model.pth "https://github.com/jully-91/medical-data-visualization/releases/download/v1.0-weights/medical_model.pth"
curl.exe -L -o machine/bert-base-chinese/pytorch_model.bin "https://github.com/jully-91/medical-data-visualization/releases/download/v1.0-weights/pytorch_model.bin"
```

校验文件大小：

| 文件 | 期望字节数 |
|---|---|
| `medical_model.pth` | 409,170,336 |
| `pytorch_model.bin` | 411,577,189 |

> **未放置权重时**：大屏可视化、数据管理、报告生成等功能均可正常使用，
> 仅「数据预测」页面会提示「模型尚未加载」。

### 方式三：自行重新训练

若无法下载，也可基于数据库中的病例数据重新训练（需先完成下方数据库初始化）：

```powershell
.\venv\Scripts\python.exe -m machine.tree
```

默认 10 个 epoch，28 核 CPU 约 9 分钟。脚本会自动生成
`machine/medical_model.pth` 与 `machine/classes.npy`。

## 安装部署

### 环境要求

#### Python版本
- **最低要求**：Python 3.8
- **推荐版本**：Python 3.8 - 3.10
- **测试版本**：Python 3.8.10, 3.9.13, 3.10.11

**版本说明**：
- Python 3.7及以下：不支持（Flask 2.3、NumPy 1.23、Pandas 1.4等核心依赖需要3.8+）
- Python 3.8-3.10：完全兼容，推荐使用
- Python 3.11+：可能存在部分依赖兼容性问题，需要调整依赖版本

#### Node.js版本
- **最低要求**：Node.js 14.x
- **推荐版本**：Node.js 16.x 或 18.x LTS
- npm 6.x 或更高版本（或使用 yarn）

### 1. 克隆项目
```bash
git clone [项目地址]
cd 基于python医疗疾病数据分析大屏可视化系统
```

### 2. 后端安装

#### 创建Python虚拟环境（推荐）
**必须用 Python 3.10.x 创建**（`torch==2.1.2` / `pandas==1.4.3` / `matplotlib==3.5.2`
只在 3.10/3.11 有预编译轮子）。请在项目根目录执行：

```powershell
# Windows：直接用 3.10 的绝对路径创建，避免被 PATH 里的其他版本顶掉
& "C:\Users\<你>\AppData\Local\Programs\Python\Python310\python.exe" -m venv venv

# macOS/Linux
python3.10 -m venv venv
```

> **不必 `activate`**：后面的命令统一写成 `.\venv\Scripts\python.exe xxx.py`，
> 等价于"激活后再跑"，而且更不容易搞错用的是哪个解释器。
> 如果你更喜欢激活，Windows 下执行 `.\venv\Scripts\Activate.ps1` 即可。

> ⚠️ venv 是**绑定解释器绝对路径**的。如果以后卸载/移动了 Python 3.10，
> venv 会直接失效（报 `No Python at ...`），只能删掉重建。

#### 安装Python依赖
```bash
pip install -r requirements.txt
```

#### 配置环境变量
在项目根目录创建或编辑 `.env` 文件，至少配置以下内容（生产环境务必使用安全值）：
```env
# DeepSeek API 配置（请替换为你自己的密钥）
DEEPSEEK_API_KEY=your-deepseek-api-key-here

# Flask 配置
FLASK_SECRET_KEY=your-flask-secret-key-here

# 数据库配置（统一从这里读取，供 Flask / 爬虫 / AI 模块 共用）
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_NAME=medicalinfo
DB_CHARSET=utf8mb4
DB_PASSWORD=your-db-password-here
```

### 3. 前端安装

```bash
cd front-end-template-1-master
npm install
```

### 4. 启动项目

#### 4.1 准备数据库（第一次运行必须执行）

1. 确保本机已安装并启动 MySQL，记住主机、端口、用户名和密码。
2. 根据上一节修改 `.env` 中的 `DB_*` 配置，保证能够连接到目标 MySQL。
3. 在项目根目录导入数据库结构（任选一种方式）：

   **方式 A：使用脚本一键导入（推荐）**
   ```powershell
   # 在项目根目录（与 app.py 同级）
   .\venv\Scripts\python.exe -m spiders.import_database
   ```
   > 成功输出：`成功执行 345 条SQL命令` / `✓ cases表创建成功` / `✓ 表中共有 344 条记录`

   **方式 B：使用 MySQL 客户端导入 SQL 文件**
   ```bash
   # 登录 MySQL 后执行
   SOURCE /path/to/medicalinfo.sql;
   ```

#### 病例探索模块增量初始化

完成 MySQL 基础数据库配置后，在项目根目录执行：

```powershell
.\venv\Scripts\python.exe init_case_explore_history.py
```

该脚本用于创建独立的 `case_explore_history` 表，可重复执行，不清空原有病例或已有探索历史。
已部署的系统升级本模块时，无需重新导入 `medicalinfo.sql`，只需执行上述增量初始化并按正常方式启动或重启 Flask 服务。

#### 4.2 启动后端服务

打开两个终端，**都在项目根目录（与 `app.py` 同级）**。
用 venv 里的解释器启动，**不需要先 `activate`**，直接写相对路径即可：

```powershell
# 终端 1：Flask 主服务（REST API + 数据管理 + 报告生成）→ 5000
.\venv\Scripts\python.exe app.py

# 终端 2：WebSocket 服务（AI 医疗助手，对接 DeepSeek）→ 5001
.\venv\Scripts\python.exe websocket_chat.py
```

> **启动顺序**：先 5000，再 8080（前端 `/api` 代理指向 5000）。
> **后端首次启动约 1~2 分钟**：要加载 390 MB 模型并为 344 条病例计算特征向量，
> 控制台会先打印 `✅ 模型权重加载成功！` → `✅ 向量库构建完成，共 344 条病例` →
> `* Running on http://127.0.0.1:5000`。

> 不想开终端就双击 **`start-all.bat`**，一次把三个服务都拉起来。

#### 4.3 启动前端服务

```powershell
cd front-end-template-1-master
$env:NODE_OPTIONS="--openssl-legacy-provider"   # Node 17+ 必须设置，否则报 0308010C
npm run serve
```

> 前端目录下也有 **`start-dev.bat`**，双击即可启动（已内置 `NODE_OPTIONS` / `chcp 65001`）。

#### 4.4 （可选）启动定时任务 / 爬虫调度

如果希望定时自动爬取数据、同步 CSV 到数据库并周期性重训练模型，可以额外启动定时任务系统：

```powershell
# 在项目根目录
.\venv\Scripts\python.exe -m spiders.start_scheduler --action start
```

常用命令：
```powershell
# 查看当前已注册的任务
.\venv\Scripts\python.exe -m spiders.start_scheduler --action list

# 立即运行某个任务（例如：crawl_all_diseases）
.\venv\Scripts\python.exe -m spiders.start_scheduler --action run --job crawl_all_diseases
```

#### 4.5 停止服务

| 启动方式 | 停止方法 |
|---|---|
| 双击 `start-*.bat` | 直接**关闭对应标题的窗口**（`Flask-5000` / `SocketIO-5001` / `Vue-8080`）；或在窗口内按 `Ctrl+C`，出现“终止批处理操作吗(Y/N)?”时按 `Y` |
| 手动开终端 | 在对应终端按 `Ctrl+C` |

窗口找不到了、端口被占用、或进程卡死时，**按端口强制结束**：

```powershell
5000,5001,8080 | ForEach-Object {
    Get-NetTCPConnection -LocalPort $_ -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique |
        ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }
}
```

确认是否已全部停止 —— **两个命令都没有输出，才算真的停干净**：

```powershell
# 1) 三个端口应全部释放（无输出 = 已释放）
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 5000,5001,8080 }

# 2) 应无本项目的残留进程（无输出 = 已清理）
Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='node.exe'" |
    Where-Object { $_.CommandLine -match 'websocket_chat|app\.py|vue-cli-service' }
```

> 💡 `websocket_chat.py` 使用 Flask debug 模式（reloader），实际是**三层进程**
> （终端 → venv 启动器 → 真实 python）。按端口杀往往只命中一层，残留进程会立刻重新占端口。
> 若复查发现端口仍被占用，用命令定向清理：
>
> ```powershell
> Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
>     Where-Object { $_.CommandLine -match 'websocket_chat|app\.py' } |
>     ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
> ```

> ⚠️ 不建议随手执行 `Get-Process -Name python,node | Stop-Process -Force`，
> 会连**其他项目**的 Python / Node 进程一起杀掉。

### 5. 访问系统
- 前端地址：http://localhost:8080
- Flask API：http://localhost:5000
- WebSocket：http://localhost:5001

## 使用说明

### 系统导航
1. **首页** - 数据可视化大屏，展示关键医疗数据指标
2. **数据预测** - 使用机器学习模型进行疾病预测分析
3. **数据管理** - 查看和管理医疗数据记录
4. **报告生成** - 生成数据分析报告
5. **AI医疗助手** - 智能医疗咨询对话
6. **病例智能探索** - 病例数据总览、关联图谱、高级检索、多维对比与探索历史

### AI医疗助手使用指南

#### 基本操作
- **新建对话**：点击左侧"新建对话"按钮开始新的咨询
- **切换对话**：点击左侧对话列表切换历史对话
- **发送消息**：输入问题后按Enter发送，Shift+Enter换行
- **快速提问**：点击快速问题卡片直接开始对话

#### 对话管理
- **重命名**：鼠标悬停在对话上，点击编辑图标修改标题
- **删除**：点击删除图标移除不需要的对话
- **自动保存**：所有对话自动保存30天

#### 支持的咨询类型
- 症状分析和初步诊断建议
- 用药指导和注意事项
- 体检报告解读
- 疾病预防和健康管理
- 医疗常识科普

### 病例智能探索使用指南

启动 Flask 后端与 Vue 前端后，在导航栏选择“病例智能探索”，或访问：
http://localhost:8080/caseExplore 。

| 功能 | 操作说明 |
|---|---|
| 数据总览 | 查看当前病例记录规模、疾病分布及关联资源统计，可刷新数据 |
| 关联图谱 | 选择疾病，点击医院或科室节点查看关联病例，并进入高级检索 |
| 病例高级检索 | 输入关键词或组合筛选条件，查看分页结果、基本信息或导出 CSV |
| 多维对比分析 | 选择两种不同疾病，切换医院/科室维度、记录数/占比，查看对比结果及导出统计 |
| 探索历史 | 保存当前探索条件，在历史列表中恢复或删除方案 |

> 本模块统计的是数据库病例记录，并非去重患者数或疾病发病率。图谱边表示病例记录中的共现计数，不代表医学因果关系。历史方案只保存查询条件，恢复时以当前数据为准。当前历史记录为本地共享数据，未提供独立用户鉴权和隔离，不宜直接部署到公网或用于真实敏感医疗业务。

## 配置说明

### 数据库配置
当前项目 **默认使用 MySQL 数据库 `medicalinfo`** 作为病例与爬虫数据的主存储，所有 Python 代码通过 `utils/db_config.py` 统一读取 `.env` 中的 `DB_*` 配置。

推荐流程：

1. 在 MySQL 中创建 `medicalinfo` 数据库，并通过 `medicalinfo.sql` 或 `python -m spiders.import_database` 导入表结构与基础数据。
2. 在 `.env` 中正确配置 `DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME/DB_CHARSET`。
3. 确保 MySQL 服务启动后，再运行 `python app.py`、爬虫脚本或 AI 模型训练脚本。

### AI模型配置
1. 注册DeepSeek账号获取API Key
2. 在 `.env` 文件中配置 `DEEPSEEK_API_KEY`
3. 可在 `websocket_chat.py` 中调整模型参数

聊天后端和前端必须配套使用消息协议 v1。未配置密钥时，页面显示“模型未配置”，后端返回 `MODEL_NOT_CONFIGURED`，不作为成功问答；配置变动后需重启聊天服务。详细状态、限制与事件说明见 [AI 模块说明](docs/ai对话功能补充说明，时序图和验收材料/AI对话模块-模块说明.md)。

### 端口配置
- Flask主服务：5000（app.py）
- WebSocket服务：5001（websocket_chat.py）
- Vue前端：8080（vue.config.js）

## 常见问题

### Q1: AI助手连接失败？
- 检查WebSocket服务是否正常启动（端口5001）
- 确认DeepSeek API Key配置正确
- 检查网络连接是否正常

### Q2: 依赖安装失败？

#### Python依赖安装问题

**1. 版本要求**
- **必须**：Python >= 3.8（推荐3.8-3.10）
- 检查版本：`python --version` 或 `python3 --version`
- 如版本过低，请从 [Python官网](https://www.python.org/) 下载合适版本
- **注意**：Python 3.11+ 可能需要调整部分依赖版本

**2. 使用国内镜像源**
```bash
# 清华大学镜像源
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 阿里云镜像源
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 豆瓣镜像源
pip install -r requirements.txt -i https://pypi.douban.com/simple/
```

**3. 常见依赖问题解决**
```bash
# httpx版本冲突（OpenAI SDK相关）
pip install httpx==0.24.1 anyio==3.7.1 httpcore==0.17.3 --force-reinstall

# Flask-SocketIO安装失败
pip install python-socketio==5.9.0 python-engineio==4.7.1 eventlet==0.33.3

# 机器学习库安装失败（scikit-learn）
pip install numpy scipy scikit-learn --upgrade
```

**4. Windows特定问题**
- 如遇到编译错误，安装Visual C++ Build Tools
- 某些包可能需要管理员权限：以管理员身份运行CMD
- 使用Anaconda环境可避免大部分依赖问题

#### Node.js依赖安装问题

**1. 版本要求**
- Node.js >= 14.x
- npm >= 6.x
- 检查版本：`node -v` 和 `npm -v`

**2. 使用国内镜像**
```bash
# 临时使用
npm install --registry https://registry.npmmirror.com

# 永久设置（推荐）
npm config set registry https://registry.npmmirror.com
npm install

# 使用cnpm（需先安装）
npm install -g cnpm --registry=https://registry.npmmirror.com
cnpm install
```

**3. 常见前端依赖问题**
```bash
# 清理缓存
npm cache clean --force

# 删除node_modules后重装
rm -rf node_modules package-lock.json
npm install

# 特定包版本问题
npm install marked@4.3.0 --save
npm install socket.io-client@4.5.4 --save
```

**4. 权限和网络问题**
- Linux/Mac：使用 `sudo npm install` 解决权限问题
- 代理环境：配置npm代理 `npm config set proxy http://proxy.example.com:8080`
- 防火墙：临时关闭防火墙或添加npm到白名单

### Q3: 数据可视化不显示？
- 检查后端API服务是否正常（端口5000）
- 查看浏览器控制台是否有错误信息
- 确认数据库中有数据

### Q4: 聊天记录丢失？
- 聊天记录保存在浏览器localStorage中
- 清除浏览器数据会导致记录丢失
- 系统自动保留30天内的对话

## 开发说明

### 添加新功能
1. 后端API：在 `app.py` 中添加新路由
2. 前端页面：在 `src/views/` 下创建Vue组件
3. 路由配置：在 `src/router/index.js` 中添加路由

### 病例探索模块架构与设计模式

病例探索模块采用前后端分离与后端分层设计，前端通过现有 `/api` 代理访问 Flask Blueprint 的 `/case-explore` 接口，共实现 10 个 REST 路由。

| 层次 | 对应实现 | 职责 |
|---|---|---|
| 表现层 | `CaseExplore.vue` 及各功能组件 | 页面交互、图表展示、组件联动 |
| Controller | `blueprint/case_explore.py` | HTTP 参数处理、响应及异常处理 |
| Service | `case_exploration/service.py` | 业务流程编排及统一业务入口 |
| Repository | `case_exploration/repository.py` | 数据访问、参数化 SQL、连接与事务管理 |
| Domain | `case_exploration/domain.py` | 纯业务规则、参数校验、图谱与对比构建、CSV 序列化 |

- **策略模式（Strategy）**：针对检索、图谱和对比方案分别实现历史参数校验策略。
- **简单工厂模式（Simple Factory）**：由 `HistoryPlanFactory` 根据探索类型创建对应策略。
- **外观式应用服务（Facade-style Service）**：通过 `CaseExplorationService` 统一封装业务入口。
- **Repository 模式与依赖注入**：集中数据库访问，并通过构造参数注入依赖，方便测试和维护。

详细设计及 UML 源码见 [病例探索需求与设计说明](docs/case_exploration_design.md)。

### 病例探索模块自动化测试

在项目根目录、已安装项目依赖的 Python 虚拟环境中执行：

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -p "test_case_explore*.py" -v
```

测试覆盖数据总览、关联图谱、高级检索、多维对比、历史管理、CSV 导出及分层业务逻辑。

此前本地回归测试结果：**49 项测试全部通过（49/49）**。自动化测试使用 Mock、纯规则测试及测试数据库适配器等方式，不等同于真实 MySQL 和浏览器的全系统集成验收；完整验收场景见 [测试与交付验收](docs/case_exploration_acceptance.md)。

### 数据格式
- API响应格式：JSON
- 时间格式：ISO 8601
- 编码：UTF-8

### 代码规范
- Python: PEP 8
- JavaScript: ESLint
- Vue: Vue Style Guide

## 注意事项

1. **数据安全**：生产环境部署时请更换所有默认密钥
2. **API限制**：DeepSeek API有调用频率限制，请合理使用
3. **浏览器兼容**：建议使用Chrome、Firefox、Edge等现代浏览器
4. **数据备份**：定期备份数据库和重要配置文件

## 许可证

本项目仅供学习和研究使用，不得用于商业目的。

## 联系方式

如有问题或建议，请通过以下方式联系：
- 项目Issues
- 邮箱：[联系邮箱]

## 更新日志

### 病例智能探索模块扩展
- ✅ 新增病例智能探索一级页面及五个功能选项卡
- ✅ 新增独立的病例探索 REST API、历史方案持久化及 CSV 导出
- ✅ 完成分层架构、策略模式、简单工厂模式及模块设计文档
- ✅ 完成 49 项本地自动化回归测试
- ✅ 优化病例探索页面标题层级与系统导航栏标题样式

### v1.0.0 (2024-12)
- ✅ 基础功能实现
- ✅ 数据可视化大屏
- ✅ 机器学习预测模块
- ✅ AI医疗助手集成
- ✅ 多对话管理功能
- ✅ Markdown渲染支持
- ✅ 响应式设计优化

---

**声明**：本系统提供的医疗建议仅供参考，不能替代专业医生的诊断和治疗。如有健康问题，请及时就医。

