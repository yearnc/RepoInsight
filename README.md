# RepoInsight

RepoInsight 是一个面向 Python 开源项目的提交历史与代码演化分析工具，使用 Git 历史数据与 AST/libcst 静态分析技术，自动生成多维统计结果、图表与 Markdown 分析报告。

本项目为《开源软件基础》课程大作业成果，采用 MIT 协议开源。

## 功能特性

- **提交历史采集**：基于 GitPython 与批量 `git log --numstat` 解析，支持本地仓库与远程仓库 URL，采集提交元数据与文件级增删行数。
- **提交信息分类**：结合 Conventional Commits 规范与关键词规则，将提交划分为 14 种类型并提取作用域。
- **多维统计分析**：提交类型分布、时间分布（年/月/星期/小时）、作者贡献与集中度、热点文件、缺陷修复比例与趋势。
- **AST 静态分析**：统计 Python 文件、类、函数数量与函数级圈复杂度，输出高复杂度函数榜单。
- **版本演化对比**：使用 libcst 提取函数签名（支持仅位置参数、可变参数、仅关键字参数与类型注解），对比两个修订版本之间的签名新增、删除与修改。
- **数据持久化**：核心数据访问类 `RepoDatabase`（`repoinsight/storage.py`）负责将提交记录、文件变更、静态分析结果与统计指标持久化至 SQLite 数据库。
- **可视化与报告**：使用 matplotlib 生成 6 类图表，输出结构化的 Markdown 分析报告。
- **命令行接口**：提供 `analyze` 子命令，一条命令完成全流程分析。

## 项目结构

```text
repoinsight/
├── repoinsight/
│   ├── __init__.py        # 版本信息
│   ├── __main__.py        # python -m 入口
│   ├── cli.py             # 命令行参数解析
│   ├── models.py          # 数据模型
│   ├── collector.py       # Git 历史采集
│   ├── classify.py        # 提交信息分类
│   ├── statistics.py      # 统计分析
│   ├── storage.py         # RepoDatabase 数据访问类（SQLite）
│   ├── ast_analysis.py    # ast 与 libcst 分析
│   ├── charts.py          # 可视化绘图
│   └── report.py          # 分析流水线与报告生成
├── tests/                 # 单元测试（70 个用例）
├── docs/
│   ├── analysis/flask/    # Flask 实例分析结果与图表
│   ├── 大作业报告.md
│   └── 大作业报告.docx
├── pyproject.toml
├── requirements.txt
├── LICENSE
└── README.md
```

## 环境要求

- Python 3.10 及以上
- Git 2.x
- 依赖包：GitPython、libcst、matplotlib、pytest、pytest-cov（见 `requirements.txt`）

## 安装依赖

```bash
pip install -r requirements.txt
```

如在国内网络环境，可使用镜像加速：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 使用方法

### 分析本地仓库

```bash
git clone https://github.com/pallets/flask.git data/repos/flask
python -m repoinsight analyze --repo data/repos/flask --out docs/analysis/flask \
    --old-rev 1.0 --new-rev HEAD
```

### 直接分析远程仓库

```bash
python -m repoinsight analyze --repo https://github.com/pallets/flask.git --out outputs/flask
```

### 命令行参数

| 参数 | 说明 |
| --- | --- |
| `--repo` | 仓库路径或远程仓库 URL（必填） |
| `--out` | 输出目录，默认为 `outputs` |
| `--max-commits` | 最多分析的提交数量 |
| `--old-rev` / `--new-rev` | 演化对比的旧版本与新版本 |
| `--top-n` | 各类统计榜单条数，默认 15 |

分析完成后，输出目录包含：

- `analysis_report.md`：Markdown 格式分析报告
- `charts/*.png`：提交类型、逐年提交、时间分布、核心贡献者、热点文件、高复杂度函数共 6 张图表
- `repoinsight.db`：SQLite 数据库，包含 `commits`、`file_changes`、`file_analyses`、`function_complexity`、`metrics` 五张表

## 测试

```bash
python -m pytest --cov=repoinsight --cov-report=term-missing
```

测试套件共 70 个测试用例，覆盖历史采集、提交分类、统计计算、RepoDatabase 存储层、AST 分析、libcst 演化对比、图表绘制、报告生成与命令行入口，语句覆盖率为 96%。

## Flask 实例分析结果

对 Flask 官方仓库（5566 次提交、857 位贡献者、83 个 Python 文件）的分析结果位于 `docs/analysis/flask/`，主要结论包括：

- 合并提交 1734 次，缺陷修复类提交 798 次，占非合并提交的 20.82%；
- 前三名贡献者提交占比合计 59.83%，呈现核心维护者主导的协作结构；
- 热点文件集中在 `flask/app.py`、`src/flask/app.py`、`CHANGES.rst` 等核心模块与变更日志；
- 函数平均圈复杂度为 1.47，复杂度最高的函数为 `Blueprint.register`（22）；
- 从 1.0 到 HEAD，函数签名新增 236 个、删除 193 个、修改 29 个。

详细报告见 `docs/大作业报告.docx` 与 `docs/大作业报告.md`。

## 开源许可

本项目使用 MIT License，详见 `LICENSE` 文件。
