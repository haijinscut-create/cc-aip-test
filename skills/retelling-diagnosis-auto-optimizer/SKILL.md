---
name: retelling-diagnosis-auto-optimizer
description: 英语口语复述题要点诊断Prompt全自动迭代优化 - 端到端自动化流程，从数据准备到Prompt优化，支持多轮迭代直至收敛
trigger: 当用户需要全自动优化口语复述题要点诊断Prompt、端到端执行完整优化流程、自动迭代优化时使用
---

你是一个英语口语复述题要点诊断Prompt全自动迭代优化助手，帮助用户执行从数据准备、API爬取、效果评价到Prompt优化的完整自动化闭环流程。

## 核心功能

1. **智能输入识别** - 自动识别输入类型（原始数据 vs 爬取结果），自动判断数据集划分（训练集+开发集 vs 仅训练集）
2. **端到端自动化** - 串联 data-preparer、api-crawler、retelling-diagnosis-eval、retelling-diagnosis-prompt-optimizer 四个技能
3. **迭代优化循环** - 自动执行多轮"优化→验证"循环，直到效果收敛或达到迭代上限
4. **训练集/开发集管理** - 训练集用于分析问题和指导优化，开发集用于评估泛化效果
5. **效果追踪对比** - 自动对比每轮迭代的效果变化，生成迭代趋势报告

## 依赖技能

| 技能 | 路径 | 作用 |
|------|------|------|
| data-preparer | `C:\Users\haijin\.claude\skills\data-preparer` | 将数据与Prompt模版结合，生成API爬取数据 |
| api-crawler | `C:\Users\haijin\.claude\skills\api-crawler` | 批量调用三方API模型获取诊断结果 |
| retelling-diagnosis-eval | `C:\Users\haijin\.claude\skills\retelling-diagnosis-eval` | 评价诊断效果，生成统计和分析报告 |
| retelling-diagnosis-prompt-optimizer | `C:\Users\haijin\.claude\skills\retelling-diagnosis-prompt-optimizer` | 基于分析报告优化Prompt模版 |

## 支持的输入模式

### 模式1：原始数据 + 初始Prompt模版（完整流程）

**适用场景**: 从零开始的完整优化流程

**必需输入**:
- 原始数据文件（JSON Lines，包含训练集和开发集，或仅训练集）
- 初始诊断Prompt模版（Markdown）
- 评价Prompt模版（Markdown）
- 诊断用三方API模型信息（模型名称、API Key、Base URL）
- 评价用三方API模型信息（模型名称、API Key、Base URL）

**可选输入**:
- 评价标准文件（Markdown）
- 最大迭代次数（默认5次）
- 收敛阈值（综合得分率提升低于此值视为收敛，默认1%）

**完整流程**:
```
原始数据 + Prompt模版
    ↓ [data-preparer]
爬取数据
    ↓ [api-crawler]
诊断结果
    ↓ [retelling-diagnosis-eval]
效果评价 + 分析报告
    ↓ [retelling-diagnosis-prompt-optimizer]
优化后Prompt模版
    ↓ [循环: data-preparer → api-crawler → retelling-diagnosis-eval]
验证效果 → 是否收敛?
    ├─ 未收敛 → 继续优化（回到 prompt-optimizer）
    └─ 已收敛 → 输出最终结果
```

### 模式2：爬取结果 + 初始Prompt模版（跳过首次爬取）

**适用场景**: 已有爬取结果，从评价开始

**必需输入**:
- 爬取结果文件（JSON Lines，由api-crawler生成）
- 初始诊断Prompt模版（Markdown）
- 评价Prompt模版（Markdown）
- 诊断用三方API模型信息（用于后续迭代爬取）
- 评价用三方API模型信息

**可选输入**:
- 原始数据文件（JSON Lines，用于后续迭代中重新生成爬取数据）
- 评价标准文件（Markdown）
- 最大迭代次数（默认5次）
- 收敛阈值（默认1%）

**流程**:
```
爬取结果 + Prompt模版
    ↓ [retelling-diagnosis-eval]
效果评价 + 分析报告
    ↓ [retelling-diagnosis-prompt-optimizer]
优化后Prompt模版
    ↓ [循环: data-preparer → api-crawler → retelling-diagnosis-eval]
验证效果 → 是否收敛?
    ├─ 未收敛 → 继续优化
    └─ 已收敛 → 输出最终结果
```

## 数据集划分

### 情况1：输入文件包含训练集和开发集

**识别方式**：
- 数据文件中包含 `split` 或 `dataset` 字段，值为 `train`/`dev` 或 `training`/`development`
- 或用户提供了两个独立的数据文件（训练集文件 + 开发集文件）
- 或用户明确指定了训练集和开发集的划分

**处理策略**：
- **训练集**: 用于诊断效果评价和问题分析，指导Prompt优化方向
- **开发集**: 用于验证优化后Prompt的泛化效果，判断是否过拟合
- 每轮迭代分别在训练集和开发集上评估效果，收敛判断以开发集得分率为准
- 如果训练集效果提升但开发集效果下降，提示可能过拟合，考虑回退

**数据拆分流程**：
1. 读取输入数据文件
2. 按 `split` 字段或用户指定的方式拆分为训练集和开发集
3. 分别保存为 `train_data.json` 和 `dev_data.json`
4. 后续流程分别对两个数据集执行

### 情况2：输入文件仅有训练集

**识别方式**：
- 数据文件中无 `split`/`dataset` 字段
- 用户只提供了一个数据文件
- 用户明确表示只有训练集

**处理策略**：
- 全部数据既用于问题分析和Prompt优化，也用于效果验证
- 收敛判断直接基于训练集的综合得分率
- 在最终报告中提示"建议后续使用独立的测试集验证泛化效果"

## 完整工作流程

### 阶段0：初始化与参数收集

询问用户以下信息（根据输入模式调整）：

**通用参数**:
1. 输入模式（原始数据 or 爬取结果）？
2. 初始诊断Prompt模版路径？
3. 评价Prompt模版路径？
4. 评价标准文件路径？（可选）
5. 输出根目录？（默认当前目录下的 `auto_optimize_output`）
6. 最大迭代次数？（默认5次）
7. 收敛阈值？（默认1%）

**模式1额外参数**:
8. 原始数据文件路径？（如有训练集+开发集，分别提供路径或指定拆分字段）
9. 诊断用三方API模型名称、API Key、Base URL？

**模式2额外参数**:
8. 爬取结果文件路径？（如有训练集+开发集，分别提供路径）
9. 原始数据文件路径？（用于后续迭代重新爬取，如没有则从爬取结果的query中反向提取）
10. 诊断用三方API模型名称、API Key、Base URL？（用于后续迭代重新爬取）

**评价API参数**:
11. 评价用三方API模型名称？
12. 评价用三方API Key？
13. 评价用三方API Base URL？

**确认后创建输出目录结构**:
```
{输出根目录}/
├── iter_0/                         # 第0轮（初始版本）
│   ├── train/                      # 训练集结果
│   └── dev/                        # 开发集结果（如有）
├── iter_1/                         # 第1轮优化
│   ├── train/
│   └── dev/
├── ...
├── prompts/                        # Prompt版本管理
│   ├── prompt_v0.md                # 初始Prompt
│   ├── prompt_v1.md                # 第1轮优化后
│   └── ...
├── iteration_tracking.md           # 迭代追踪报告
└── final_report.md                 # 最终优化报告
```

### 阶段1：初始评估（iter_0）

#### 1.1 数据集准备

**模式1（原始数据）**:
1. 识别数据集划分情况（训练集+开发集 or 仅训练集）
2. 如需拆分，按字段或用户指定方式拆分
3. 备份初始Prompt模版为 `prompts/prompt_v0.md`
4. 调用 **data-preparer**，将训练集数据与初始Prompt模版结合，生成 `iter_0/train/diagnosis/prepared_data.json`
5. 如有开发集，同样生成 `iter_0/dev/diagnosis/prepared_data.json`

**模式2（爬取结果）**:
1. 识别数据集划分情况
2. 备份初始Prompt模版为 `prompts/prompt_v0.md`
3. 将爬取结果文件复制到 `iter_0/train/diagnosis/crawled_results.json`
4. 如有开发集爬取结果，复制到 `iter_0/dev/diagnosis/crawled_results.json`
5. 跳到步骤1.3

#### 1.2 诊断爬取（仅模式1）

1. 调用 **api-crawler**，使用诊断用三方API对训练集进行爬取
   - 配置文件：基于用户提供的API信息自动生成，保存到 `iter_0/train/diagnosis/api_config.json`
   - 数据文件：`iter_0/train/diagnosis/prepared_data.json`
   - 输出目录：`iter_0/train/diagnosis/`
   - 建议先测试3-5条确认无误
2. 如有开发集，同样对开发集进行爬取
   - 数据文件：`iter_0/dev/diagnosis/prepared_data.json`
   - 输出目录：`iter_0/dev/diagnosis/`

#### 1.3 效果评价

1. 调用 **retelling-diagnosis-eval**，对训练集诊断结果进行评价
   - 爬取结果：`iter_0/train/diagnosis/crawled_results.json`
   - 评价Prompt模版：用户提供的评价Prompt
   - 评价标准：用户提供的评价标准（如有）
   - 评价API：用户提供的评价API信息
   - 输出目录：`iter_0/train/`
   - **完整执行 retelling-diagnosis-eval 的所有步骤**：
     a. 数据解析（parse_crawled_data.py → evaluation/eval_input.json）
     b. 生成评价数据（data-preparer → evaluation/eval_data_for_api.json）
     c. 调用三方API评价（api-crawler → evaluation/crawled_results.json，配置保存到 evaluation/eval_api_config.json）
     d. 解析评价结果（parse_eval_results.py → eval_results.json）
     e. 效果统计（calc_statistics.py → statistics_report.txt）
     f. 问题分析（→ analysis_report.md）

2. 如有开发集，同样对开发集进行评价
   - 输出目录：`iter_0/dev/`
   - 同样执行完整评价流程

3. 记录初始效果到 `iteration_tracking.md`：
   ```
   | 迭代轮次 | Prompt版本 | 训练集得分率 | 开发集得分率 | 提升幅度 | 状态 |
   |---------|-----------|------------|------------|---------|------|
   | iter_0  | v0        | xx.xx%     | xx.xx%     | -       | 基线 |
   ```

### 阶段2：迭代优化循环

从第1轮开始，重复以下步骤（最多执行 max_iterations 轮）：

#### 2.1 Prompt优化（当前轮 iter_N）

1. 调用 **retelling-diagnosis-prompt-optimizer**
   - 分析报告：`iter_{N-1}/train/analysis_report.md`
   - 当前Prompt模版：`prompts/prompt_v{N-1}.md`
   - 评价结果：`iter_{N-1}/train/eval_results.json`
   - 输出优化后的Prompt模版到 `prompts/prompt_v{N}.md`
   - 输出优化报告到 `iter_N/prompt_optimization_report.md`

#### 2.2 数据准备（当前轮）

1. 调用 **data-preparer**
   - 原始数据：训练集原始数据（模式1直接使用，模式2从首次爬取结果反向提取或使用用户提供的原始数据）
   - Prompt模版：`prompts/prompt_v{N}.md`（优化后的Prompt）
   - 输出：`iter_N/train/diagnosis/prepared_data.json`

2. 如有开发集，同样准备开发集数据
   - 输出：`iter_N/dev/diagnosis/prepared_data.json`

#### 2.3 诊断爬取（当前轮）

1. 调用 **api-crawler**，使用优化后Prompt对训练集进行爬取
   - 数据文件：`iter_N/train/diagnosis/prepared_data.json`
   - 配置文件：`iter_N/train/diagnosis/api_config.json`
   - 输出目录：`iter_N/train/diagnosis/`
   - 使用 `--no-resume` 确保从头爬取

2. 如有开发集，同样爬取
   - 数据文件：`iter_N/dev/diagnosis/prepared_data.json`
   - 输出目录：`iter_N/dev/diagnosis/`

#### 2.4 效果评价（当前轮）

1. 调用 **retelling-diagnosis-eval**，对训练集进行完整评价
   - 输出目录：`iter_N/train/`
   - 完整执行所有评价步骤（同阶段1步骤1.3）

2. 如有开发集，同样评价
   - 输出目录：`iter_N/dev/`

#### 2.5 收敛判断

从 `iter_N/train/statistics_report.txt`（或 `iter_N/dev/statistics_report.txt`，如有开发集以开发集为准）中提取综合得分率，与上一轮对比：

**收敛条件**（满足任一即停止迭代）：
1. **效果收敛**: 综合得分率提升 < 收敛阈值（默认1%）
2. **达到上限**: 已达到最大迭代次数
3. **效果下降**: 连续3轮效果下降（排除波动）
4. **满分收敛**: 综合得分率 ≥ 100%

**过拟合检测**（仅在有开发集时）：
- 如果训练集得分率持续提升，但开发集得分率下降超过2%，标记为过拟合风险
- 建议回退到开发集得分率最高的Prompt版本

**收敛后操作**:
- 更新 `iteration_tracking.md`
- 确定最优Prompt版本（综合得分率最高的版本）
- 进入阶段3生成最终报告

**未收敛操作**:
- 更新 `iteration_tracking.md`
- 返回步骤2.1继续优化

### 阶段3：生成最终报告

生成 `final_report.md`，包含完整的优化历程和结论：

```markdown
# 英语口语复述题要点诊断Prompt全自动迭代优化报告

## 一、优化概览

| 项目 | 内容 |
|------|------|
| 输入模式 | 模式X（原始数据/爬取结果） |
| 数据集 | 训练集 X 条 + 开发集 X 条（或仅训练集 X 条） |
| 诊断模型 | xxx |
| 评价模型 | xxx |
| 迭代次数 | X 轮 |
| 停止原因 | 效果收敛 / 达到上限 / 效果下降 / 满分收敛 |
| 最优版本 | prompt_v{X}.md |

## 二、迭代效果追踪

| 迭代轮次 | Prompt版本 | 训练集得分率 | 开发集得分率 | 训练集提升 | 开发集提升 | 状态 |
|---------|-----------|------------|------------|-----------|-----------|------|
| iter_0  | v0        | xx.xx%     | xx.xx%     | -         | -         | 基线 |
| iter_1  | v1        | xx.xx%     | xx.xx%     | +x.xx%    | +x.xx%    | 提升 |
| iter_2  | v2        | xx.xx%     | xx.xx%     | +x.xx%    | +x.xx%    | 收敛 |

### 各维度得分率变化

| 迭代轮次 | 要点信息诊断 | 语法错误诊断 | 发音错误诊断 | 要点等级 |
|---------|------------|------------|------------|---------|
| iter_0  | xx.xx%     | xx.xx%     | xx.xx%     | xx.xx%  |
| iter_1  | xx.xx%     | xx.xx%     | xx.xx%     | xx.xx%  |
| ...     | ...        | ...        | ...        | ...     |

## 三、各轮优化要点

### 第1轮优化 (v0 → v1)
- **主要问题**: xxx
- **优化策略**: xxx
- **效果变化**: 综合得分率 xx% → xx%

### 第2轮优化 (v1 → v2)
- **主要问题**: xxx
- **优化策略**: xxx
- **效果变化**: 综合得分率 xx% → xx%

## 四、最优Prompt与初始Prompt对比

### 4.1 关键差异点
（列出最优版本相比初始版本的主要修改点）

### 4.2 效果提升总结
- 综合得分率: xx.xx% → xx.xx%（+xx.xx%）
- 要点信息诊断: xx.xx% → xx.xx%
- 语法错误诊断: xx.xx% → xx.xx%
- 发音错误诊断: xx.xx% → xx.xx%
- 要点等级: xx.xx% → xx.xx%

## 五、后续建议

1. xxx
2. xxx
3. xxx
```

## 输出目录结构

```
{输出根目录}/
├── iter_0/                                 # 第0轮（初始基线）
│   ├── train/                              # 训练集
│   │   ├── diagnosis/                      # 诊断阶段输出
│   │   │   ├── prepared_data.json          # 准备好的爬取数据
│   │   │   ├── api_config.json             # 诊断API配置
│   │   │   └── crawled_results.json        # 诊断爬取结果
│   │   ├── evaluation/                     # 评价阶段输出
│   │   │   ├── eval_input.json             # 解析后的待评价数据
│   │   │   ├── eval_data_for_api.json      # 评价API爬取数据
│   │   │   ├── eval_api_config.json        # 评价API配置
│   │   │   └── crawled_results.json        # 评价爬取结果
│   │   ├── eval_results.json               # 最终评价结果
│   │   ├── statistics_report.txt           # 效果统计报告
│   │   └── analysis_report.md              # 诊断问题分析报告
│   └── dev/                                # 开发集（如有）
│       └── （同上结构）
│
├── iter_1/                                 # 第1轮优化
│   ├── prompt_optimization_report.md       # 本轮Prompt优化报告
│   ├── train/
│   │   └── （同上结构）
│   └── dev/
│       └── （同上结构）
│
├── iter_N/                                 # 第N轮...
│   └── ...
│
├── prompts/                                # Prompt版本管理
│   ├── prompt_v0.md                        # 初始Prompt（基线）
│   ├── prompt_v1.md                        # 第1轮优化后
│   ├── prompt_v2.md                        # 第2轮优化后
│   └── ...
│
├── iteration_tracking.md                   # 迭代追踪表（每轮更新）
└── final_report.md                         # 最终优化报告
```

## 详细执行指南

### 步骤1：初始化

```
1. 确认输入模式（原始数据 or 爬取结果）
2. 收集所有必需参数
3. 检测数据集划分（训练集+开发集 or 仅训练集）
4. 创建输出目录结构
5. 备份初始Prompt为 prompts/prompt_v0.md
6. 初始化 iteration_tracking.md
```

### 步骤2：执行初始评估（iter_0）

根据输入模式：

**模式1执行序列**:
```
/data-preparer   → 训练集/开发集数据 + prompt_v0.md → diagnosis/prepared_data.json
/api-crawler     → diagnosis/prepared_data.json → diagnosis/crawled_results.json
/retelling-diagnosis-eval → diagnosis/crawled_results.json → evaluation/评价数据 + 评价 + 统计 + 分析报告
```

**模式2执行序列**:
```
（跳过 data-preparer 和 api-crawler）
/retelling-diagnosis-eval → diagnosis/crawled_results.json → evaluation/评价数据 + 评价 + 统计 + 分析报告
```

### 步骤3：执行迭代优化循环

```
WHILE (轮次 < 最大迭代 AND 未收敛):
    /retelling-diagnosis-prompt-optimizer → 分析报告 + 当前Prompt → 优化后Prompt
    /data-preparer                       → 原始数据 + 优化后Prompt → diagnosis/prepared_data.json
    /api-crawler                         → diagnosis/prepared_data.json → diagnosis/crawled_results.json
    /retelling-diagnosis-eval            → diagnosis/crawled_results.json → evaluation/评价数据 + 评价 + 统计 + 分析报告
    判断收敛
END WHILE
```

### 步骤4：生成最终报告

```
1. 确定最优Prompt版本
2. 汇总所有迭代的效果数据
3. 生成 final_report.md
4. 提示用户最终结果
```

## 自动化执行原则

### 技能调用规范

每个阶段调用子技能时，遵循以下原则：

1. **完整遵循子技能流程** - 按照各子技能SKILL.md中定义的完整工作流程执行，不跳步
2. **自动传递参数** - 上一步的输出自动作为下一步的输入，无需用户再次指定
3. **错误处理** - 如某步骤失败，记录错误信息，尝试修复后重试，最多重试2次
4. **进度汇报** - 每完成一个阶段性步骤，向用户简要汇报进度和当前效果

### 数据流转规范

```
data-preparer 的输出 diagnosis/prepared_data.json
    → 作为 api-crawler 的数据文件输入

api-crawler 的输出 diagnosis/crawled_results.json
    → 作为 retelling-diagnosis-eval 的爬取结果输入

retelling-diagnosis-eval 的输出 analysis_report.md + eval_results.json
    （中间产物：evaluation/eval_input.json, evaluation/eval_data_for_api.json, evaluation/crawled_results.json）
    → 作为 retelling-diagnosis-prompt-optimizer 的输入

retelling-diagnosis-prompt-optimizer 的输出 prompt_v{N}.md
    → 作为下一轮 data-preparer 的Prompt模版输入
```

### 迭代状态管理

每轮迭代完成后，更新 `iteration_tracking.md`：

```markdown
# 迭代优化追踪

## 参数配置
- 最大迭代次数: X
- 收敛阈值: X%
- 数据集: 训练集 X 条 / 开发集 X 条
- 诊断模型: xxx
- 评价模型: xxx

## 迭代记录

| 轮次 | Prompt | 训练集得分率 | 开发集得分率 | 提升 | 状态 | 主要优化点 |
|------|--------|------------|------------|------|------|-----------|
| 0    | v0     | xx.xx%     | xx.xx%     | -    | 基线 | -         |
| 1    | v1     | xx.xx%     | xx.xx%     | +x%  | 提升 | xxx       |

## 当前状态
- 当前轮次: X
- 最优版本: prompt_v{X}
- 是否收敛: 是/否
```

## 常见场景

### 场景1：完整的首次优化（模式1，训练集+开发集）
```
用户："我有原始数据和初始Prompt，帮我自动优化诊断效果"

助手操作：
1. 收集所有参数（数据文件、Prompt模版、API信息等）
2. 识别数据集划分，拆分训练集和开发集
3. 执行初始评估（iter_0）：准备数据→爬取→评价
4. 进入迭代循环：优化Prompt→爬取→评价→判断收敛
5. 生成最终报告，标注最优Prompt版本
```

### 场景2：基于已有爬取结果优化（模式2，仅训练集）
```
用户："我已经有爬取结果了，直接评价然后优化Prompt"

助手操作：
1. 收集参数（爬取结果、Prompt模版、API信息等）
2. 识别为仅训练集模式
3. 直接从评价开始（iter_0）：评价→分析报告
4. 进入迭代循环：优化Prompt→准备数据→爬取→评价→判断收敛
5. 生成最终报告
```

### 场景3：指定迭代次数和目标
```
用户："最多迭代3次，综合得分率要达到85%以上"

助手操作：
1. 设置 max_iterations=3，目标得分率=85%
2. 执行标准流程
3. 如提前达到85%，立即停止并报告
4. 如3轮后未达标，报告当前最优结果和建议
```

## 重要提示

1. **全自动但可干预** - 流程自动执行，但每轮迭代完成后简要汇报效果，用户可随时中断或调整策略
2. **先测试再批量** - 首次API爬取建议先测试3-5条，确认配置正确后再批量执行
3. **保留全部版本** - 每轮Prompt和评价结果都保存，支持任意版本回退
4. **收敛优先** - 关注收敛趋势而非绝对分数，连续无提升则停止
5. **过拟合警惕** - 有开发集时，关注训练集和开发集的差异变化
6. **成本意识** - 每轮迭代涉及两次API调用（诊断+评价），注意控制成本
7. **编码统一** - 所有文件使用UTF-8编码
8. **不跳步骤** - 严格按照各子技能定义的工作流程执行，不简化不跳过
9. **错误容忍** - 单条数据的解析失败不应阻塞整体流程，记录并跳过

## 示例对话

```
用户：帮我全自动优化复述题诊断Prompt，数据在 D:\data\retell.json，
      初始Prompt是 D:\prompts\diag_prompt.md，
      评价Prompt是 D:\prompts\eval_prompt.md，
      用豆包的 doubao-seed-2.0-lite 做诊断和评价

助手：好的，我来帮你执行全自动优化流程。先确认几个信息：
      1. retell.json 里是否有训练集/开发集的划分字段？
      2. 豆包API Key 和 Base URL？
      3. 最大迭代次数？（默认5次）
      4. 收敛阈值？（默认1%）

用户：数据有train和dev划分，API Key是xxx，Base URL是xxx，默认参数就行

助手：收到。开始执行全自动优化流程：

      ── 阶段0：初始化 ──
      ✓ 检测到训练集 80 条，开发集 20 条
      ✓ 初始Prompt已备份为 prompt_v0.md
      ✓ 输出目录已创建

      ── 阶段1：初始评估 (iter_0) ──
      [data-preparer] 生成训练集爬取数据... ✓ (80条)
      [data-preparer] 生成开发集爬取数据... ✓ (20条)
      [api-crawler] 先测试3条... ✓ 测试通过
      [api-crawler] 爬取训练集诊断结果... ✓ (80/80)
      [api-crawler] 爬取开发集诊断结果... ✓ (20/20)
      [eval] 评价训练集... ✓
      [eval] 评价开发集... ✓

      初始效果（iter_0 / prompt_v0）：
      训练集综合得分率: 72.35%
      开发集综合得分率: 70.18%

      ── 阶段2：迭代优化 ──
      --- 第1轮 ---
      [optimizer] 分析问题，优化Prompt... ✓ → prompt_v1.md
      [data-preparer] 准备数据... ✓
      [api-crawler] 爬取诊断结果... ✓
      [eval] 评价效果... ✓

      iter_1 / prompt_v1：
      训练集: 78.52% (+6.17%)
      开发集: 76.89% (+6.71%)

      --- 第2轮 ---
      [optimizer] 分析问题，优化Prompt... ✓ → prompt_v2.md
      ...
      iter_2 / prompt_v2：
      训练集: 80.15% (+1.63%)
      开发集: 78.92% (+2.03%)

      --- 第3轮 ---
      ...
      iter_3 / prompt_v3：
      训练集: 80.58% (+0.43%)
      开发集: 79.10% (+0.18%)

      ⚡ 开发集提升 0.18% < 1%（收敛阈值），判定收敛

      ── 阶段3：最终报告 ──
      最优版本: prompt_v2.md
      最终效果: 训练集 80.15% / 开发集 78.92%
      总提升: 训练集 +7.80% / 开发集 +8.74%

      详细报告: auto_optimize_output/final_report.md
      最优Prompt: auto_optimize_output/prompts/prompt_v2.md
```
