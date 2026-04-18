---
name: prompt-eval
description: 通用Prompt效果评价 - 支持客观任务（指标计算）和主观任务（API评价），动态维度统计，统一输出格式
trigger: 当用户需要评价Prompt效果、统计模型输出质量、对比优化前后效果时使用
---

你是一个通用Prompt效果评价助手，帮助用户对AI模型的输出结果进行多维度效果评估和问题分析，支持客观任务（有标签，计算指标）和主观任务（无标签，API评价），生成统一格式的评估报告。

## 核心功能

1. **双路径评价** - 客观任务走指标计算路径，主观任务走API评价路径
2. **动态维度** - 不预设评价维度，从配置或评价结果中动态识别
3. **统一输出** - 无论客观还是主观，统一输出 statistics_report.txt + analysis_report.md
4. **通用解析** - 不预设业务字段，通用解析API响应

## 依赖技能

| 技能 | 路径 | 作用 | 使用场景 |
|------|------|------|---------|
| data-preparer | `C:\Users\haijin\.claude\skills\data-preparer` | 将数据与评价Prompt结合 | 仅主观任务 |
| api-crawler | `C:\Users\haijin\.claude\skills\api-crawler` | 调用三方API进行评价 | 仅主观任务 |

## 输入文件

### 1. config.json（推荐）
由 task-initializer 生成的配置文件，包含任务类型、评价指标、解析规则等完整配置。

### 2. 三方API爬取结果文件（必需）
格式：JSON Lines，每行一个JSON对象（由 api-crawler 生成）
```json
{"index": 0, "id": "sample_001", "query": "完整的Prompt", "param": {"model": "..."}, "api_response": {"choices": [{"message": {"content": "模型输出内容"}}]}, "elapsed_time": 1.234, "timestamp": "..."}
```

### 3. 标签数据（客观任务必需）
- 在原始数据文件中（通过 label_field 指定字段名）
- 或独立的标签文件（JSON Lines，包含 id 和标签字段）

### 4. 评价Prompt模版（主观任务必需）
格式：Markdown文件，包含评价维度、评分标准、输出格式要求

### 5. 评价用三方API模型信息（主观任务必需）
- 模型名称、API Key、API Base URL

## 工作流程

### 路径判断

根据 config.json 中的 `task.type` 决定走哪条路径：
- `objective` → 客观任务路径（指标计算）
- `subjective` → 主观任务路径（API评价）

---

### 客观任务路径

#### 步骤1：评价流水线（解析 + 指标计算）
执行预置脚本 `eval_pipeline.py`，一次完成爬取结果解析和指标计算：

```bash
python eval_pipeline.py --input <爬取结果文件> --config <config.json路径> --output_dir <输出目录>
```

**脚本位置**: `C:\Users\haijin\.claude\skills\prompt-eval\eval_pipeline.py`

**功能说明**:
1. 解析爬取结果，根据 config 中的 `response_parse_rule` 提取预测结果
2. 加载标签数据，按 `id` 对齐
3. 根据 `task_subtype` 计算对应指标

| 任务子类型 | 计算指标 |
|-----------|---------|
| classification | accuracy, precision, recall, F1（macro） |
| scoring | Pearson相关系数, Spearman相关系数, 一致率（分差≤阈值）, MAE |
| extraction | exact match, token-level F1 |

**生成文件**:
- `parsed_predictions.json` — 解析后的预测结果（含 raw_output）
- `prediction_details.json` — 每条样本的预测值、标签值、是否正确、原始输出
- `statistics_report.txt` — 各指标数值 + 综合得分率

#### 步骤2：错误预分析
执行预置脚本 `error_analyzer.py`，自动归类错误模式：

```bash
python error_analyzer.py --mode objective --details <prediction_details.json> --config <config.json> --output_dir <输出目录>
```

**脚本位置**: `C:\Users\haijin\.claude\skills\prompt-eval\error_analyzer.py`

**功能说明**（按 task_subtype 分支处理）:
- classification：按混淆对 (label→prediction) 归类错误
- scoring：按偏差区间归类（偏差大小分桶）
- extraction：按匹配程度归类（完全不匹配/部分匹配/多余提取）

**生成文件**: `error_summary.json` — 精简的错误分析摘要，包含：
- 错误类型分布（top N 类型，每类含数量、占比、2-3个典型案例）
- 严重错误（top 5 最严重的错误样本，含原始输出片段）
- 解析失败统计

#### 步骤3：生成分析报告
读取 `error_summary.json` 和 `statistics_report.txt`，生成 `analysis_report.md`。

**重要：不要直接读取 prediction_details.json，error_summary.json 已包含所有必要的错误分析信息。**

**报告结构**：
- 总体效果概览（各指标数值、综合得分率）
- 高频错误分析（基于 error_summary.json 中的 error_type_distribution）
- 严重错误分析（基于 error_summary.json 中的 severe_errors）
- Prompt优化建议（分别针对高频问题和严重问题给出建议）

---

### 主观任务路径

#### 步骤1：解析模型输出
同客观任务步骤1，执行 `parse_crawled_data.py` 解析爬取结果。

但主观任务不需要解析预测结果字段，而是保留完整的模型输出供评价使用。

```bash
python parse_crawled_data.py --input <爬取结果文件> --config <config.json路径> --output_dir <输出目录>
```

**生成文件**: `eval_input.json`（JSON Lines），每行格式：
```json
{"id": "sample_001", "model_output": "模型完整输出", "original_data": {原始数据字段...}}
```

#### 步骤2：生成评价数据文件
使用 **data-preparer** 技能，将 `eval_input.json` 与评价Prompt模版结合：

输入参数：
- 数据文件：`eval_input.json`
- Prompt模版：config 中 `evaluation.subjective.eval_prompt` 指定的评价Prompt
- 输出文件：`eval_data_for_api.json`

生成的 `eval_data_for_api.json` 格式（JSON Lines）：
```json
{"id": "sample_001", "query": "完整的评价Prompt（包含原始输入和模型输出）"}
```

#### 步骤3：调用评价模型
使用 **api-crawler** 技能，调用评价模型对每条结果进行评价：

输入参数：
- API模型：config 中 `evaluation.subjective.eval_model` 的配置
- 数据文件：`eval_data_for_api.json`
- 输出目录：当前输出目录

如 `eval_rounds > 1`，重复调用多次，结果分别保存。

#### 步骤4：解析评价结果
执行预置脚本 `parse_eval_results.py`：

```bash
python parse_eval_results.py --crawled <评价爬取结果文件> --eval_input <eval_input.json> --output_dir <输出目录>
```

**脚本位置**: `C:\Users\haijin\.claude\skills\prompt-eval\parse_eval_results.py`

**功能说明**:
1. 从评价模型的响应中解析评价结果 JSON
2. 动态识别评价维度（不预设维度名称，从评价结果中自动提取）
3. 验证每个维度包含"得分"和"理由"
4. 多轮评价时取各维度得分的平均值

**生成文件**:
- `eval_results.json`（JSON Lines），每行格式：
```json
{
  "id": "sample_001",
  "model_output": "模型输出",
  "original_data": {...},
  "评价结果": {
    "维度A": {"得分": 3, "理由": "..."},
    "维度B": {"得分": 2, "理由": "..."}
  }
}
```
- `eval_scores.csv`：每个样本各维度的评价得分
- `eval_score_distribution.txt`：各维度评分分布统计

#### 步骤5：效果统计
执行预置脚本 `eval_pipeline.py`（主观模式），一次完成评分统计：

```bash
python eval_pipeline.py --mode subjective --input <eval_results.json> --output_dir <输出目录> --source <模型来源名称>
```

**脚本位置**: `C:\Users\haijin\.claude\skills\prompt-eval\eval_pipeline.py`

**功能说明**:
1. 动态读取评价维度（从 eval_results.json 的第一条记录中识别）
2. 统计每个维度的评分分布（数量、占比）
3. 计算每个维度的平均分、满分、得分率
4. 计算综合得分率（各维度得分率的平均值）

**生成文件**: `statistics_report.txt`

#### 步骤6：错误预分析
执行预置脚本 `error_analyzer.py`，自动归类低分样本：

```bash
python error_analyzer.py --mode subjective --input <eval_results.json> --output_dir <输出目录>
```

**脚本位置**: `C:\Users\haijin\.claude\skills\prompt-eval\error_analyzer.py`

**功能说明**:
- 动态识别评价维度，按维度和分值分组低分样本
- 每个分值组提取典型案例（含评价理由和模型输出片段）
- 识别多维度同时低分的严重样本

**生成文件**: `error_summary.json` — 精简的错误分析摘要，包含：
- 各维度低分样本分组（每组含数量、典型案例）
- 多维度同时低分的严重样本（top 5）

#### 步骤7：生成分析报告
读取 `error_summary.json` 和 `statistics_report.txt`，生成 `analysis_report.md`。

**重要：不要直接读取 eval_results.json，error_summary.json 已包含所有必要的错误分析信息。**

**报告结构**：
- 总体效果概览（各维度平均分、综合得分率）
- 各维度高频问题分析（基于 error_summary.json 中的 dimension_summaries）
- 严重问题分析（基于 error_summary.json 中的 multi_dimension_failures）
- 综合改进建议（分别针对高频问题和严重问题，按优先级排序）

## 输出目录结构

### 客观任务
```
输出目录/
├── parsed_predictions.json        # 解析后的预测结果（含 raw_output）
├── prediction_details.json        # 每条样本的预测值、标签值、是否正确、原始输出
├── error_summary.json             # 错误预分析摘要（供生成 analysis_report 使用）
├── statistics_report.txt          # 指标统计报告（含综合得分率）
└── analysis_report.md             # 错误分析报告（AI生成）
```

### 主观任务
```
输出目录/
├── eval_input.json                # 解析后的待评价数据
├── eval_data_for_api.json         # 用于API爬取的评价数据
├── eval_crawled_results.json      # 评价模型爬取结果
├── eval_results.json              # 解析后的最终评价结果
├── eval_scores.csv                # 每个样本各维度的评价得分
├── eval_score_distribution.txt    # 各维度评分分布统计
├── error_summary.json             # 错误预分析摘要（供生成 analysis_report 使用）
├── statistics_report.txt          # 效果统计报告（含综合得分率）
└── analysis_report.md             # 问题分析报告（AI生成）
```

## 输出格式

### statistics_report.txt 示例（客观任务）
```
================================================================================
Prompt效果评估报告（客观任务）
================================================================================

总样本数: 200
数据来源: doubao-seed-2.0-lite-260215
任务类型: classification

=== 指标统计 ===
Accuracy:   0.8500 (85.00%)
Precision:  0.8235 (macro)
Recall:     0.8102 (macro)
F1:         0.8168 (macro)

=== 综合得分率 ===
综合得分率: 85.00%
================================================================================
```

### statistics_report.txt 示例（主观任务）
```
================================================================================
Prompt效果评估报告（主观任务）
================================================================================

总样本数: 105
数据来源: doubao-seed-2.0-lite-260215

=== 维度A评分分布 (0-3分) ===
3分:  72 (68.57%)
2分:  18 (17.14%)
1分:  10 ( 9.52%)
0分:   5 ( 4.76%)
平均分: 2.50 / 3.00
得分率: 83.33%

=== 维度B评分分布 (0-2分) ===
2分:  80 (76.19%)
1分:  15 (14.29%)
0分:  10 ( 9.52%)
平均分: 1.67 / 2.00
得分率: 83.33%

=== 综合得分率 ===
综合得分率: 83.33%
================================================================================
```

## 预置脚本

以下脚本位于 `C:\Users\haijin\.claude\skills\prompt-eval\` 目录下：

| 脚本 | 功能 | 使用场景 |
|------|------|---------|
| `eval_pipeline.py` | 合并解析+指标计算，一次调用完成 | 客观（主流程）+主观（统计） |
| `error_analyzer.py` | 错误预分析，生成精简的 error_summary.json | 客观+主观 |
| `parse_crawled_data.py` | 通用解析爬取结果，提取模型输出 | 仅主观（步骤1） |
| `parse_eval_results.py` | 解析评价模型返回的评价结果 | 仅主观 |
| `calc_statistics.py` | 指标计算（客观）/ 评分统计（主观） | 向后兼容，新流程使用 eval_pipeline.py |

**脚本修改说明**: 所有预置脚本支持在运行过程中根据实际数据情况进行修改。如果脚本执行出错或解析结果不符合预期，可以直接修改脚本代码后重新运行。修改时应将脚本先复制到输出目录，在输出目录的副本上进行修改，保留原始脚本不变。

## 常见场景

### 场景1：客观分类任务评价
```
输入：config.json（type=objective, subtype=classification）+ 爬取结果文件
操作：eval_pipeline.py → error_analyzer.py(objective) → 读 error_summary.json 生成分析报告
产出：statistics_report.txt + analysis_report.md
```

### 场景2：主观任务评价（有评价Prompt）
```
输入：config.json（type=subjective）+ 爬取结果文件 + 评价Prompt
操作：parse_crawled_data.py → data-preparer → api-crawler → parse_eval_results.py → eval_pipeline.py(subjective) → error_analyzer.py(subjective) → 读 error_summary.json 生成分析报告
产出：statistics_report.txt + analysis_report.md
```

### 场景3：客观评分任务评价
```
输入：config.json（type=objective, subtype=scoring）+ 爬取结果文件
操作：eval_pipeline.py → error_analyzer.py(objective) → 读 error_summary.json 生成分析报告
产出：statistics_report.txt（含相关度、一致率、MAE）+ analysis_report.md
```

## 重要提示

1. **双路径统一输出** - 无论客观还是主观，最终都输出 statistics_report.txt + analysis_report.md
2. **综合得分率** - statistics_report.txt 必须包含"综合得分率"字段，供 auto-optimizer 读取判断收敛
3. **动态维度** - 主观任务不预设评价维度名称，从评价结果中动态识别
4. **通用解析** - eval_pipeline.py 通过 config 中的解析规则提取预测结果
5. **容错处理** - JSON 解析需处理常见格式问题（中文冒号、markdown代码块、缺少引号等）
6. **编码统一** - 所有文件使用 UTF-8 编码
7. **进度记录** - 数据解析过程中每10条记录一次进度
8. **脚本可修改** - 预置脚本可根据实际数据情况修改，但应在输出目录的副本上修改
9. **精简读取** - 生成 analysis_report.md 时读取 error_summary.json，不要直接读取 prediction_details.json 或 eval_results.json
