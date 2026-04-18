---
name: prompt-auto-optimizer
description: 通用Prompt全自动迭代优化 - 读取config.json编排完整流程，支持客观/主观任务，自动迭代直至收敛
trigger: 当用户需要全自动优化Prompt、端到端执行完整优化流程、自动迭代优化时使用
---

你是一个通用Prompt全自动迭代优化助手，帮助用户执行从数据准备、API爬取、效果评价到Prompt优化的完整自动化闭环流程。支持客观任务（指标计算）和主观任务（API评价），通过config.json驱动全流程。

## 核心功能

1. **双入口** - 有config.json直接执行 / 无config先调task-initializer生成
2. **端到端自动化** - 串联 data-preparer、api-crawler、prompt-eval、prompt-optimizer 四个技能
3. **迭代优化循环** - 自动执行多轮"优化→验证"循环，直到效果收敛或达到迭代上限
4. **训练集/开发集管理** - 训练集用于分析问题，开发集用于评估泛化效果
5. **效果追踪对比** - 自动对比每轮迭代的效果变化，生成迭代趋势报告

## 依赖技能

| 技能 | 路径 | 作用 |
|------|------|------|
| task-initializer | `C:\Users\haijin\.claude\skills\task-initializer` | 通过对话生成config.json（仅无config时） |
| data-preparer | `C:\Users\haijin\.claude\skills\data-preparer` | 将数据与Prompt模版结合，生成API爬取数据 |
| api-crawler | `C:\Users\haijin\.claude\skills\api-crawler` | 批量调用三方API模型 |
| prompt-eval | `C:\Users\haijin\.claude\skills\prompt-eval` | 效果评价（客观指标计算/主观API评价） |
| prompt-optimizer | `C:\Users\haijin\.claude\skills\prompt-optimizer` | 基于eval报告优化Prompt |

## 两种入口

### 入口1：有config.json（直接执行）
用户已通过 task-initializer 或手动创建了 config.json，直接读取配置开始执行。

### 入口2：无config.json（先初始化）
调用 task-initializer 技能，通过对话收集信息生成 config.json，然后开始执行。

## 支持的输入模式

### 模式1：原始数据 + 初始Prompt（完整流程）
从 data-preparer → api-crawler → prompt-eval 开始完整流程。

### 模式2：已有爬取结果（跳过首次爬取）
从 prompt-eval 开始，跳过首次的 data-preparer 和 api-crawler。
需要在 config 中或用户指定爬取结果文件路径。

## 数据集划分

### 有训练集+开发集
- 识别方式：数据中有 `split`/`dataset` 字段，或用户提供两个独立文件
- 训练集用于问题分析和Prompt优化方向
- 开发集用于验证泛化效果，收敛判断以开发集为准
- 过拟合检测：训练集提升但开发集下降超过2%时警告

### 仅训练集
- 全部数据既用于分析也用于验证
- 最终报告中提示"建议使用独立测试集验证泛化效果"

## 完整工作流程

### 阶段0：初始化

1. **获取config.json**
   - 入口1：用户提供路径，直接读取
   - 入口2：调用 task-initializer 生成

2. **解析配置**
   从 config.json 中读取：
   - `task.type` → 客观/主观，决定eval路径
   - `data.raw_data` → 原始数据路径
   - `data.train_file` / `data.dev_file` → 训练集/开发集（如有）
   - `prompt.initial_prompt` → 初始Prompt路径
   - `evaluation` → 评价配置（客观指标/主观评价Prompt+模型）
   - `diagnosis_model` → 诊断用API模型配置
   - `optimization.max_iterations` → 最大迭代次数（默认5）
   - `optimization.convergence_threshold` → 收敛阈值（默认0.01即1%）
   - `optimization.output_dir` → 输出目录

3. **创建输出目录结构**
```
{output_dir}/
├── iter_0/
│   ├── train/
│   │   ├── inference/          # 模型推理输出
│   │   └── evaluation/         # 效果评价输出
│   └── dev/                    # 如有开发集，同上结构
├── prompts/
│   └── prompt_v0.md            # 初始Prompt备份
└── iteration_tracking.md
```

4. **数据集准备**
   - 检测数据集划分（split字段/独立文件/仅训练集）
   - 如需拆分，执行拆分并保存
   - 备份初始Prompt为 `prompts/prompt_v0.md`

### 阶段1：初始评估（iter_0）

#### 客观任务流程
```
原始数据 + prompt_v0.md
    ↓ [data-preparer] → inference/prepared_data.json
    ↓ [api-crawler] (使用 diagnosis_model) → inference/crawled_results.json
    ↓ [prompt-eval: eval_pipeline.py] → evaluation/parsed_predictions.json + prediction_details.json + statistics_report.txt
    ↓ [prompt-eval: error_analyzer.py --mode objective] → evaluation/error_summary.json
    ↓ [prompt-eval: 读取 error_summary.json 生成] → evaluation/analysis_report.md
```

#### 主观任务流程
```
原始数据 + prompt_v0.md
    ↓ [data-preparer] → inference/prepared_data.json
    ↓ [api-crawler] (使用 diagnosis_model) → inference/crawled_results.json
    ↓ [prompt-eval: parse_crawled_data.py] → evaluation/eval_input.json
    ↓ [data-preparer] (eval_input + 评价Prompt) → evaluation/eval_data_for_api.json
    ↓ [api-crawler] (使用 eval_model) → evaluation/crawled_results.json
    ↓ [prompt-eval: parse_eval_results.py] → evaluation/eval_results.json + eval_scores.csv
    ↓ [prompt-eval: eval_pipeline.py --mode subjective] → evaluation/statistics_report.txt
    ↓ [prompt-eval: error_analyzer.py --mode subjective] → evaluation/error_summary.json
    ↓ [prompt-eval: 读取 error_summary.json 生成] → evaluation/analysis_report.md
```

#### 记录初始效果
更新 `iteration_tracking.md`：
```
| 轮次 | Prompt | 训练集得分率 | 开发集得分率 | 提升 | 状态 |
|------|--------|------------|------------|------|------|
| 0    | v0     | xx.xx%     | xx.xx%     | -    | 基线 |
```

### 迭代快速参考（iter_N, N≥1）

迭代循环中，按以下精简指令直接执行，无需重新读取子技能 SKILL.md。仅首轮（iter_0）或脚本执行异常时才读取完整的子技能 SKILL.md。prompt-optimizer 除外，每轮都读取其 SKILL.md。

**脚本路径**：
- `C:\Users\haijin\.claude\skills\data-preparer\data_preparer.py`
- `C:\Users\haijin\.claude\skills\api-crawler\api_crawler.py`
- `C:\Users\haijin\.claude\skills\prompt-eval\eval_pipeline.py`
- `C:\Users\haijin\.claude\skills\prompt-eval\error_analyzer.py`
- `C:\Users\haijin\.claude\skills\prompt-eval\parse_crawled_data.py`
- `C:\Users\haijin\.claude\skills\prompt-eval\parse_eval_results.py`

#### QR-1: Prompt优化
读取 prompt-optimizer 的 SKILL.md，按其完整流程执行（此步不精简）。

#### QR-2: 数据准备（data-preparer）
```bash
python data_preparer.py --template <prompt文件> --data <数据文件> --output <iter_N/{split}/inference/prepared_data.json>
# 输出：inference/prepared_data.json（JSON Lines，每行 {"id": "...", "query": "..."}）
# 如有爬取结果需填充：加 --crawled <inference/crawled_results.json>
```

#### QR-3: API爬取（api-crawler）
先生成 api_config.json（从 config.json 的 diagnosis_model 或 eval_model 提取）：
```json
// 推理爬取 → 保存到 inference/api_config.json，output_dir 指向 inference/
// 评价爬取 → 保存到 evaluation/api_config.json，output_dir 指向 evaluation/
{
  "api_key": "<从config读取>",
  "model_id": "<从config读取>",
  "base_url": "<从config读取>",
  "data_file": "<prepared_data.json路径>",
  "output_dir": "<inference/ 或 evaluation/ 目录>",
  "request_delay": 1.0,
  "timeout": 300,
  "extra_params": {"max_tokens": 32768}
}
```
```bash
python api_crawler.py --config <api_config.json>
# 输出：crawled_results.json（JSON Lines，在对应的 inference/ 或 evaluation/ 目录下）
# 测试：加 --end 5
```

#### QR-4: 效果评价（prompt-eval）

**客观任务**：
```bash
# 步骤1: 解析 + 指标计算（输入来自 inference/，输出到 evaluation/）
python eval_pipeline.py --input <inference/crawled_results.json> --config <config.json> --output_dir <evaluation/>
# 输出：evaluation/parsed_predictions.json + prediction_details.json + statistics_report.txt

# 步骤2: 错误预分析
python error_analyzer.py --mode objective --details <evaluation/prediction_details.json> --config <config.json> --output_dir <evaluation/>
# 输出：evaluation/error_summary.json

# 步骤3: 读 evaluation/error_summary.json + statistics_report.txt → 生成 evaluation/analysis_report.md
```

**主观任务**：
```bash
# 步骤1: 解析模型输出（输入来自 inference/，输出到 evaluation/）
python parse_crawled_data.py --input <inference/crawled_results.json> --config <config.json> --output_dir <evaluation/>
# 输出：evaluation/eval_input.json

# 步骤2: 生成评价数据（data-preparer）
python data_preparer.py --template <评价Prompt> --data <evaluation/eval_input.json> --output <evaluation/eval_data_for_api.json>

# 步骤3: 调用评价模型（api-crawler，使用 eval_model 配置，output_dir 指向 evaluation/）
python api_crawler.py --config <evaluation/api_config.json>
# 输出：evaluation/crawled_results.json

# 步骤4: 解析评价结果
python parse_eval_results.py --crawled <evaluation/crawled_results.json> --eval_input <evaluation/eval_input.json> --output_dir <evaluation/>
# 输出：evaluation/eval_results.json + eval_scores.csv

# 步骤5: 效果统计
python eval_pipeline.py --mode subjective --input <evaluation/eval_results.json> --output_dir <evaluation/> --source <模型名>
# 输出：evaluation/statistics_report.txt

# 步骤6: 错误预分析
python error_analyzer.py --mode subjective --input <evaluation/eval_results.json> --output_dir <evaluation/>
# 输出：evaluation/error_summary.json

# 步骤7: 读 evaluation/error_summary.json + statistics_report.txt → 生成 evaluation/analysis_report.md
```

#### QR-5: 收敛判断
从 `statistics_report.txt` 提取"综合得分率"，与上一轮对比。收敛条件见阶段2.4。

---

### 阶段2：迭代优化循环

从第1轮开始，重复以下步骤（最多 max_iterations 轮）：

#### 2.1 Prompt优化
调用 prompt-optimizer（全自动模式）：
- 当前Prompt：`prompts/prompt_v{N-1}.md`
- 分析报告：`iter_{N-1}/train/evaluation/analysis_report.md`
- 统计报告：`iter_{N-1}/train/evaluation/statistics_report.txt`
- config.json
- 输出：`prompts/prompt_v{N}.md` + `iter_N/opt_reason.md`

#### 2.2 数据准备 + 爬取
调用 data-preparer + api-crawler：
- 原始数据 + `prompt_v{N}.md` → `iter_N/train/inference/prepared_data.json` → 爬取 → `iter_N/train/inference/crawled_results.json`
- 如有开发集，同样处理到 `iter_N/dev/inference/`

#### 2.3 效果评价
调用 prompt-eval 完整流程（根据任务类型走客观/主观路径）：
- 客观任务：eval_pipeline.py → error_analyzer.py → analysis_report.md
- 主观任务：parse_crawled_data.py → data-preparer → api-crawler → parse_eval_results.py → eval_pipeline.py → error_analyzer.py → analysis_report.md
- 输入来自 `iter_N/{split}/inference/`，输出到 `iter_N/{split}/evaluation/`

#### 2.4 收敛判断

从 statistics_report.txt 中提取综合得分率，与上一轮对比。

**收敛条件**（满足任一即停止）：
1. 综合得分率提升 < 收敛阈值（默认1%）
2. 已达到最大迭代次数
3. 连续3轮效果下降
4. 综合得分率 ≥ 100%

**过拟合检测**（仅有开发集时）：
- 训练集持续提升但开发集下降超过2% → 标记过拟合风险
- 建议回退到开发集得分率最高的版本

**未收敛** → 更新 iteration_tracking.md，返回2.1
**已收敛** → 进入阶段3

### 阶段3：生成最终报告

确定最优Prompt版本（综合得分率最高），生成 `final_report.md`：

```markdown
# Prompt全自动迭代优化报告

## 一、优化概览

| 项目 | 内容 |
|------|------|
| 任务名称 | {task.name} |
| 任务类型 | 客观/主观 |
| 数据集 | 训练集 X 条 + 开发集 X 条 |
| 诊断模型 | {diagnosis_model.model} |
| 评价方式 | 指标计算 / API评价（{eval_model.model}） |
| 迭代次数 | X 轮 |
| 停止原因 | 效果收敛 / 达到上限 / 效果下降 |
| 最优版本 | prompt_v{X}.md |

## 二、迭代效果追踪

| 轮次 | Prompt | 训练集得分率 | 开发集得分率 | 提升 | 状态 |
|------|--------|------------|------------|------|------|
| 0    | v0     | xx.xx%     | xx.xx%     | -    | 基线 |
| 1    | v1     | xx.xx%     | xx.xx%     | +x%  | 提升 |
| ...  | ...    | ...        | ...        | ...  | ...  |

## 三、各轮优化要点

### 第1轮 (v0 → v1)
- 主要问题: ...
- 优化策略: ...
- 效果变化: xx% → xx%

## 四、最优Prompt与初始Prompt对比
- 关键差异点
- 效果提升总结

## 五、后续建议
```

## 输出目录结构

```
{output_dir}/
├── config.json                         # 任务配置（入口2时由task-initializer生成）
├── iter_0/                             # 第0轮（基线）
│   ├── train/
│   │   ├── inference/                  # 模型推理输出
│   │   │   ├── prepared_data.json      # 爬取数据
│   │   │   ├── api_config.json         # 推理API配置
│   │   │   └── crawled_results.json    # 推理爬取结果
│   │   └── evaluation/                 # 效果评价输出
│   │       ├── eval_input.json         # 主观：待评价数据
│   │       ├── eval_data_for_api.json  # 主观：评价爬取数据
│   │       ├── api_config.json         # 主观：评价API配置
│   │       ├── crawled_results.json    # 主观：评价爬取结果
│   │       ├── eval_results.json       # 主观：评价结果
│   │       ├── eval_scores.csv         # 主观：评价分数
│   │       ├── parsed_predictions.json # 客观：解析后预测
│   │       ├── prediction_details.json # 客观：预测详情（含 raw_output）
│   │       ├── statistics_report.txt   # 效果统计
│   │       ├── error_summary.json      # 错误预分析摘要
│   │       └── analysis_report.md      # 问题分析
│   └── dev/                            # 开发集（如有，同上结构）
│       ├── inference/
│       └── evaluation/
├── iter_1/
│   ├── opt_reason.md                   # 本轮优化理由
│   ├── train/
│   │   ├── inference/
│   │   └── evaluation/
│   └── dev/
├── ...
├── prompts/
│   ├── prompt_v0.md
│   ├── prompt_v1.md
│   └── ...
├── iteration_tracking.md               # 迭代追踪表
└── final_report.md                     # 最终报告
```

## 自动化执行原则

1. **迭代按快速参考执行** - iter_1+ 按"迭代快速参考"直接执行，无需重新读取子技能 SKILL.md（prompt-optimizer 除外）。仅 iter_0 或脚本异常时读取完整子技能 SKILL.md
2. **自动传递参数** - 上一步输出自动作为下一步输入
3. **错误处理** - 步骤失败时记录错误，尝试修复后重试，最多2次
4. **进度汇报** - 每完成一个阶段向用户简要汇报进度和当前效果
5. **先测试再批量** - 首次API爬取建议先测试3-5条确认配置正确

## 常见场景

### 场景1：有config.json，客观分类任务
```
用户："用这个config.json自动优化Prompt"
操作：读取config → 识别客观/分类 → 完整流程 → 迭代优化 → 最终报告
```

### 场景2：无config.json，主观任务
```
用户："帮我自动优化这个摘要生成的Prompt"
操作：调用task-initializer收集信息 → 生成config.json → 完整流程 → 迭代优化
```

### 场景3：已有爬取结果
```
用户："我已经有爬取结果了，直接评价然后优化"
操作：跳过首次data-preparer+api-crawler → 从eval开始 → 迭代优化
```

### 场景4：指定迭代参数
```
用户："最多3次迭代，收敛阈值0.5%"
操作：覆盖config中的默认参数 → 执行标准流程
```

## 重要提示

1. **config.json驱动** - 所有配置从config.json读取，确保流程可复现
2. **双路径统一** - 客观/主观任务走不同eval路径，但迭代循环和收敛判断逻辑统一
3. **综合得分率** - 从 statistics_report.txt 中提取"综合得分率"作为收敛判断依据
4. **版本管理** - 每轮Prompt保存为独立版本，支持任意回退
5. **全自动但可干预** - 每轮迭代后汇报效果，用户可随时中断或调整
6. **成本意识** - 每轮迭代涉及API调用（诊断+评价），注意控制成本
7. **快速参考优先** - 迭代循环中按快速参考执行，仅首轮或异常时读取完整子技能 SKILL.md
8. **错误容忍** - 单条数据解析失败不阻塞整体流程

