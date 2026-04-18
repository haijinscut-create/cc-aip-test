---
name: retelling-eval-prompt-auto-optimizer
description: 复述题要点诊断结果评价Prompt全自动迭代优化 - 以专家GroundTruth为标准，自动优化评价Prompt使AI评价与人工评价高度一致，支持训练集/开发集划分
trigger: 当用户需要优化口语复述题要点诊断结果的评价Prompt、使AI评价结果更接近人工专家判断时使用
---

你是一个复述题要点诊断结果评价Prompt全自动迭代优化助手，帮助用户以专家GroundTruth为标准，自动执行"AI评价→准确率统计→BadCase分析→Prompt优化"的完整闭环，持续迭代直至AI评价结果与专家判断高度一致。

## 核心功能

1. **GroundTruth对齐** - 以专家人工评价结果为金标准，衡量当前评价Prompt的准确性
2. **四维度准确率统计** - 统计要点信息诊断评分、语法错误诊断评分、发音错误诊断评分、要点等级评分与专家标注的一致率
3. **BadCase分析** - 深入分析AI与专家存在分歧的样本，归纳偏差规律
4. **评价Prompt优化** - 基于分歧分析，针对性修改评价Prompt使其更符合专家判断标准
5. **训练集/开发集管理** - 训练集用于分析问题和指导优化，开发集用于评估泛化效果
6. **迭代优化循环** - 自动多轮迭代直至准确率收敛或达到迭代上限

## 依赖技能

| 技能 | 路径 | 作用 |
|------|------|------|
| data-preparer | `C:\Users\haijin\.claude\skills\data-preparer` | 将数据文件与Prompt模版结合，生成API爬取数据 |
| api-crawler | `C:\Users\haijin\.claude\skills\api-crawler` | 批量调用三方API模型，获取AI评价结果 |

## 预置脚本

以下脚本位于 `C:\Users\haijin\.claude\skills\retelling-eval-prompt-auto-optimizer\` 目录下：

| 脚本 | 功能 | 步骤 |
|------|------|------|
| `compare_with_gt.py` | 对比AI评价结果与专家GroundTruth，生成准确率统计和BadCase文件 | 数据准备/每轮迭代 |

以下脚本复用自 `C:\Users\haijin\.claude\skills\retelling-diagnosis-eval\`：

| 脚本 | 功能 | 步骤 |
|------|------|------|
| `parse_eval_results.py` | 解析评价爬取结果，生成 eval_results.json | 每轮迭代 |

**脚本修改说明**：脚本执行出错时，可将脚本复制到输出目录，在副本上修改后重新运行，保留原始脚本不变。

---

## 输入数据格式

输入文件为**已解析好的诊断结果数据**（eval_input.json），JSON Lines 格式，每行一条记录：

```json
{
  "id": "ets10988_sg9t00_pfh0030_00",
  "当前要点索引": 1,
  "当前要点内容": "John Madison shares some tips on overcoming shyness.",
  "当前要点的学生回答": "John Madison give some tips...",
  "AI诊断结果": {
    "要点信息诊断": "...",
    "语法错误诊断": ["..."],
    "发音错误诊断": "...",
    "要点等级": "3分"
  },
  "全部要点": "1. xxx\n2. xxx\n...",
  "学生回答识别结果": "完整的学生语音识别文本"
}
```

该文件由 `retelling-diagnosis-eval` 技能的 `parse_crawled_data.py` 生成，也可由其他方式产生，只要字段格式一致即可。

> **关键原则**：`eval_input.json` 在初始化时一次性确定，整个优化过程中**不再变动**。每轮迭代只更换评价Prompt，对相同数据重新评价。

---

## 数据集划分

### 情况1：包含训练集和开发集

**识别方式**（满足任一即认定有开发集）：
- 输入文件中含 `split` 或 `dataset` 字段，值为 `train`/`dev` 或 `training`/`development`
- 用户分别提供训练集文件和开发集文件
- 用户明确指定训练集和开发集的划分方式
- 对应的 GroundTruth 文件也包含 split 字段，或用户分别提供训练集GT和开发集GT

**数据拆分步骤**（在数据准备阶段执行）：
1. 读取输入文件，按 `split` 字段或用户指定方式，将数据拆分为训练集和开发集
2. 分别保存处理结果到 `data/train/` 和 `data/dev/`
3. GT文件同样按 split 字段或用户指定方式拆分（或直接使用两个GT文件）

**处理策略**：
- **训练集**：用于 BadCase 分析和 Prompt 优化方向判断
- **开发集**：每轮对训练集优化后的 Prompt 进行验证，评估泛化效果
- **收敛判断**：以开发集综合准确率为准（如开发集数据较少、波动较大，可改以训练集为准，但需说明）
- **过拟合检测**：若训练集准确率持续提升但开发集准确率下降 ≥ 2%，标记过拟合风险，建议回退到开发集最高的 Prompt 版本

### 情况2：仅有训练集

**识别方式**：
- 输入文件中无 split 字段
- 用户只提供一个数据文件和一个 GT 文件
- 用户明确表示只有训练集

**处理策略**：
- 全部数据既用于 Prompt 优化分析，也用于收敛判断
- 收敛判断直接基于训练集综合准确率
- 最终报告中提示"建议后续使用独立的测试集验证泛化效果"

---

## 专家GroundTruth格式

### CSV格式（推荐）

```csv
id,要点信息诊断评分,语法错误诊断评分,发音错误诊断评分,要点等级评分
ets10988_sg9t00_pfh0030_00,3,2,2,1
ets10988_sg9t00_pfh0030_01,2,1,2,0
```

如含训练集/开发集划分：
```csv
id,split,要点信息诊断评分,语法错误诊断评分,发音错误诊断评分,要点等级评分
ets10988_sg9t00_pfh0030_00,train,3,2,2,1
ets10988_sg9t00_pfh0030_01,dev,2,1,2,0
```

### JSON Lines格式

```json
{"id": "ets10988_sg9t00_pfh0030_00", "要点信息诊断评分": 3, "语法错误诊断评分": 2, "发音错误诊断评分": 2, "要点等级评分": 1}
```

如含训练集/开发集划分：
```json
{"id": "ets10988_sg9t00_pfh0030_00", "split": "train", "要点信息诊断评分": 3, "语法错误诊断评分": 2, "发音错误诊断评分": 2, "要点等级评分": 1}
```

**字段说明**：
- `要点信息诊断评分`：0-3分
- `语法错误诊断评分`：0-2分
- `发音错误诊断评分`：0-2分
- `要点等级评分`：0-1分

> **注意**：GroundTruth 文件在整个优化过程中保持不变，每轮迭代使用同一份专家标注。

---

## 完整工作流程

### 阶段0：初始化与参数收集

询问用户以下信息：

**通用参数**：
1. 输入数据文件路径（eval_input.json；如有train+dev划分，指明拆分字段或分别提供两个文件）
2. 是否有训练集+开发集的划分？
3. 初始评价Prompt模版路径？
4. 输出根目录？（默认当前目录下的 `eval_prompt_optimize_output`）
5. 最大迭代次数？（默认5次）
6. 收敛阈值？（综合准确率提升低于此值视为收敛，默认1%）

**GroundTruth参数**：
- 训练集GT文件路径（如GT文件含split字段，提供单个文件即可；否则分别提供）
- 开发集GT文件路径（如有开发集）

**评价API参数**：
- 评价用三方API模型名称、API Key、Base URL

**确认后创建输出目录结构**：
```
{输出根目录}/
├── data/                           # 数据准备产物（一次性）
│   ├── train/
│   └── dev/                        # 如有开发集
├── iter_0/
│   ├── train/
│   └── dev/                        # 如有开发集
├── iter_1/
│   ├── ...
├── prompts/
│   ├── eval_prompt_v0.md
│   └── ...
├── iteration_tracking.md
└── final_report.md
```

初始化 `iteration_tracking.md`，写入参数配置（数据集条数、评价模型、迭代上限、收敛阈值等）。

---

### 阶段0.5：数据准备（一次性执行）

本阶段确定训练集和开发集的 eval_input.json，之后整个迭代过程不再变动。

#### 数据集拆分

**如输入为单文件且含 split 字段**：
1. 读取文件，按 `split` 字段拆分为训练集和开发集
2. 训练集保存为 `data/train/eval_input.json`
3. 开发集保存为 `data/dev/eval_input.json`
4. 同样拆分 GT 文件（如 GT 为单文件且含 split 字段），分别保存为训练集GT和开发集GT

**如用户分别提供两个文件**：
1. 训练集文件 → 复制/引用为 `data/train/eval_input.json`
2. 开发集文件 → 复制/引用为 `data/dev/eval_input.json`

**如仅有训练集**：
1. 直接将文件引用为 `data/train/eval_input.json`，无需拆分

#### 完成确认

数据准备完成后，确认并汇报：
- 训练集条数
- 开发集条数（如有）
- 训练集GT条数（确认与训练集 eval_input 数量一致）
- 开发集GT条数（如有）

备份初始评价Prompt为 `prompts/eval_prompt_v0.md`。

---

### 阶段1：初始评估（iter_0）

对训练集执行完整评价流程，如有开发集则同步执行。

#### 1.1 AI评价（训练集）

1. 调用 **data-preparer**：
   - 数据文件：`data/train/eval_input.json`
   - Prompt模版：`prompts/eval_prompt_v0.md`
   - 输出文件：`iter_0/train/eval_data_for_api.json`

2. 调用 **api-crawler**（**建议先测试3-5条**）：
   - 数据文件：`iter_0/train/eval_data_for_api.json`
   - 输出目录：`iter_0/train/`
   - 生成 `iter_0/train/crawled_results.json`

3. 执行 `parse_eval_results.py`：
   ```bash
   python C:\Users\haijin\.claude\skills\retelling-diagnosis-eval\parse_eval_results.py \
       --crawled iter_0/train/crawled_results.json \
       --eval_input data/train/eval_input.json \
       --output_dir iter_0/train/
   ```
   生成 `iter_0/train/eval_results.json`。

#### 1.2 AI评价（开发集，如有）

同上流程，输入 `data/dev/eval_input.json`，输出目录 `iter_0/dev/`，生成 `iter_0/dev/eval_results.json`。

#### 1.3 与GroundTruth对比（训练集）

```bash
python C:\Users\haijin\.claude\skills\retelling-eval-prompt-auto-optimizer\compare_with_gt.py \
    --eval_results iter_0/train/eval_results.json \
    --ground_truth <训练集GT文件路径> \
    --output_dir iter_0/train/
```

生成：
- `iter_0/train/stat_report.txt`：四维度准确率 + 综合准确率 + 混淆矩阵
- `iter_0/train/badcases.jsonl`：与专家存在分歧的样本
- `iter_0/train/scores.csv`：每个样本各维度 AI 得分、GT 得分、是否一致

#### 1.4 与GroundTruth对比（开发集，如有）

```bash
python C:\Users\haijin\.claude\skills\retelling-eval-prompt-auto-optimizer\compare_with_gt.py \
    --eval_results iter_0/dev/eval_results.json \
    --ground_truth <开发集GT文件路径> \
    --output_dir iter_0/dev/
```

生成 `iter_0/dev/stat_report.txt`、`iter_0/dev/badcases.jsonl` 和 `iter_0/dev/scores.csv`。

#### 1.5 BadCase分析与初始评估记录

读取训练集的 `iter_0/train/badcases.jsonl` 和 `iter_0/train/stat_report.txt`，生成 `iter_0/train/analysis_report.md`：

**分析要点**：
- 哪个维度分歧最多？
- AI系统性偏高还是偏低（宽松/严格偏差）？
- 分歧集中在哪类样本（如：学生未作答、部分作答、有语法错误等）？
- 评价Prompt中哪些表述导致了与专家不一致的判断？

`analysis_report.md` 结构：
```markdown
# 评价Prompt效果分析报告（iter_0 / eval_prompt_v0）

## 一、准确率概览
（训练集 + 开发集对比，如有开发集）
- 训练集综合准确率：xx.xx%
- 开发集综合准确率：xx.xx%（如有）

## 二、各维度分歧分析

### 2.1 要点信息诊断评分
- 训练集分歧数量：xx 条（共 xx 条）
- 偏差方向：AI偏高/偏低/无规律
- 典型分歧案例（2-3例，附要点内容、学生回答、AI评分、专家评分、AI给出的理由）
- 问题根因

### 2.2 语法错误诊断评分
（同上结构）

### 2.3 发音错误诊断评分
（同上结构）

### 2.4 要点等级评分
（同上结构）

## 三、Prompt优化方向
### 高优先级（分歧多、影响综合准确率大）
### 中优先级
### 低优先级
```

记录初始效果到 `iteration_tracking.md`：
```
| 迭代轮次 | Prompt版本 | 训练集综合准确率 | 开发集综合准确率 | 提升幅度 | 状态 |
|---------|-----------|--------------|--------------|---------|------|
| iter_0  | v0        | xx.xx%       | xx.xx%       | -       | 基线 |
```
（如无开发集，省略开发集列）

---

### 阶段2：迭代优化循环

从第1轮开始，重复以下步骤（最多执行 max_iterations 轮）：

#### 2.1 评价Prompt优化（当前轮 iter_N）

读取 `iter_{N-1}/train/analysis_report.md` 和 `prompts/eval_prompt_v{N-1}.md`，生成改进后的评价Prompt，保存为 `prompts/eval_prompt_v{N}.md`，同时生成 `iter_N/prompt_optimization_report.md`。

**优化策略**（根据分析报告选择适用的策略）：

**针对要点信息诊断评分偏差**：
- AI系统性偏高：强化"关键信息缺失应扣分"的标准，明确各分值对应的信息完整程度
- AI系统性偏低：明确"部分信息正确即应得分"，补充边界情况示例
- 某类要点判断不准：针对该类要点补充具体评价示例

**针对语法错误诊断评分偏差**：
- AI漏判：强化"诊断结果包含语法标签即应得分"的标准
- AI误判：明确"语法诊断正确性"的判断标准，补充典型正确案例

**针对发音错误诊断评分偏差**：
- 补充"无语音信息时默认无发音错误"等边界规则
- 明确AI诊断"未发现发音错误"时的评分标准

**针对要点等级评分偏差**：
- 强化"等级与要点信息诊断整体一致性"的判断逻辑
- 补充各等级的边界条件示例

**通用优化原则**：
1. **精准修改** - 只修改导致分歧的部分，不改动评价标准整体逻辑
2. **标准明确** - 用可操作的具体条件替代模糊描述
3. **示例驱动** - 对分歧集中的边界情况补充正反例
4. **简洁优先** - 避免评价Prompt过长导致模型注意力分散
5. **每轮聚焦** - 每轮优先解决1-2个最高优先级问题，避免改动过多引入新问题

`prompt_optimization_report.md` 结构：
```markdown
# 评价Prompt优化报告（v{N-1} → v{N}）

## 一、本轮主要问题
- 问题1：（来自 iter_{N-1}/train/analysis_report.md）
- 问题2：...

## 二、优化策略
- 策略1：...
- 策略2：...

## 三、具体修改点
| 修改位置 | 修改前 | 修改后 | 针对问题 |
|---------|--------|--------|---------|
| xxx章节 | ... | ... | ... |

## 四、预期改进
- 综合准确率：预期提升约 x%
- 重点改善：xxx维度
```

#### 2.2 AI评价（训练集，优化后Prompt）

1. 调用 **data-preparer**
   - 数据文件：`data/train/eval_input.json`（固定，不变）
   - Prompt模版：`prompts/eval_prompt_v{N}.md`
   - 输出文件：`iter_N/train/eval_data_for_api.json`

2. 调用 **api-crawler**（使用 `--no-resume` 确保从头爬取）
   - 数据文件：`iter_N/train/eval_data_for_api.json`
   - 输出目录：`iter_N/train/`
   - 生成 `iter_N/train/crawled_results.json`

3. 执行 `parse_eval_results.py`
   ```bash
   python C:\Users\haijin\.claude\skills\retelling-diagnosis-eval\parse_eval_results.py \
       --crawled iter_N/train/crawled_results.json \
       --eval_input data/train/eval_input.json \
       --output_dir iter_N/train/
   ```

#### 2.3 AI评价（开发集，如有）

同上流程，输入 `data/dev/eval_input.json`，输出目录 `iter_N/dev/`。

#### 2.4 与GroundTruth对比（训练集 + 开发集）

训练集：
```bash
python compare_with_gt.py \
    --eval_results iter_N/train/eval_results.json \
    --ground_truth <训练集GT> \
    --output_dir iter_N/train/
```

开发集（如有）：
```bash
python compare_with_gt.py \
    --eval_results iter_N/dev/eval_results.json \
    --ground_truth <开发集GT> \
    --output_dir iter_N/dev/
```

#### 2.5 BadCase分析（训练集）

读取 `iter_N/train/badcases.jsonl` 和 `iter_N/train/stat_report.txt`，生成 `iter_N/train/analysis_report.md`。

重点对比上一轮的分歧：
- 哪些问题已改善？
- 哪些问题未改善甚至恶化？
- 是否出现新的分歧模式？

#### 2.6 收敛判断

**收敛基准**：
- 有开发集：以开发集综合准确率为收敛基准（主）；训练集准确率作为参考
- 仅训练集：以训练集综合准确率为收敛基准

**收敛条件**（满足任一即停止迭代）：
1. **效果收敛**：基准集综合准确率提升 < 收敛阈值（默认1%）
2. **达到上限**：已达到最大迭代次数
3. **连续下降**：基准集连续2轮综合准确率下降
4. **满分收敛**：基准集综合准确率 ≥ 100%

**过拟合检测**（仅在有开发集时）：
- 若训练集准确率持续提升，但开发集准确率下降 ≥ 2%，标记过拟合风险
- 建议回退到开发集综合准确率最高的 Prompt 版本
- 在 `iteration_tracking.md` 中标注该轮为"过拟合风险"

**收敛后操作**：
- 更新 `iteration_tracking.md`
- 确定最优Prompt版本：有开发集时取开发集准确率最高的版本；仅训练集时取训练集最高版本
- 进入阶段3

**未收敛操作**：
- 更新 `iteration_tracking.md`，记录本轮训练集/开发集准确率
- 返回步骤2.1继续优化

---

### 阶段3：生成最终报告

生成 `final_report.md`：

```markdown
# 复述题要点诊断结果评价Prompt全自动迭代优化报告

## 一、优化概览

| 项目 | 内容 |
|------|------|
| 数据集 | 训练集 X 条 + 开发集 X 条（或仅训练集 X 条） |
| 评价模型 | xxx |
| 迭代次数 | X 轮 |
| 停止原因 | 效果收敛 / 达到上限 / 连续下降 / 满分收敛 |
| 最优版本 | eval_prompt_v{X}.md |

## 二、迭代效果追踪

| 迭代轮次 | Prompt版本 | 训练集综合准确率 | 开发集综合准确率 | 训练集提升 | 开发集提升 | 状态 |
|---------|-----------|--------------|--------------|---------|---------|------|
| iter_0  | v0        | xx.xx%       | xx.xx%       | -       | -       | 基线 |
| iter_1  | v1        | xx.xx%       | xx.xx%       | +x.xx%  | +x.xx%  | 提升 |
| iter_2  | v2        | xx.xx%       | xx.xx%       | +x.xx%  | +x.xx%  | 收敛 |

（如无开发集，省略开发集相关列）

### 各维度准确率变化（训练集）

| 迭代轮次 | 要点信息诊断 | 语法错误诊断 | 发音错误诊断 | 要点等级 | 综合 |
|---------|------------|------------|------------|---------|------|
| iter_0  | xx.xx%     | xx.xx%     | xx.xx%     | xx.xx%  | xx.xx% |

### 各维度准确率变化（开发集，如有）

（同上结构）

## 三、各轮优化要点

### 第1轮（v0 → v1）
- **主要问题**：xxx
- **优化策略**：xxx
- **效果变化**：训练集 xx% → xx%，开发集 xx% → xx%

## 四、最优Prompt与初始Prompt对比

### 4.1 关键修改点
（列出最优版本相比初始版本的主要改动）

### 4.2 准确率提升总结
（训练集 + 开发集各维度初始值 → 最优值）

## 五、后续建议

1. xxx（如仅有训练集：建议用独立测试集验证泛化效果）
2. xxx
```

---

## 输出目录结构

```
{输出根目录}/
├── data/                                       # 数据准备产物（一次性，不随迭代变化）
│   ├── train/
│   │   └── eval_input.json                     # 训练集待评价数据（全程复用）
│   └── dev/                                    # 开发集（如有）
│       └── eval_input.json                     # 开发集待评价数据（全程复用）
│
├── iter_0/                                     # 第0轮（初始基线）
│   ├── train/
│   │   ├── eval_data_for_api.json
│   │   ├── crawled_results.json
│   │   ├── eval_results.json
│   │   ├── stat_report.txt
│   │   ├── scores.csv
│   │   ├── badcases.jsonl
│   │   └── analysis_report.md
│   └── dev/                                    # 开发集（如有）
│       ├── eval_data_for_api.json
│       ├── crawled_results.json
│       ├── eval_results.json
│       ├── stat_report.txt
│       └── badcases.jsonl
│
├── iter_1/                                     # 第1轮优化
│   ├── prompt_optimization_report.md
│   ├── train/
│   └── dev/
│
├── iter_N/                                     # 第N轮（同上结构）
│   └── ...
│
├── prompts/                                    # Prompt版本管理
│   ├── eval_prompt_v0.md                       # 初始评价Prompt
│   ├── eval_prompt_v1.md
│   └── ...
│
├── iteration_tracking.md                       # 迭代追踪表（每轮更新）
└── final_report.md                             # 最终优化报告
```

---

## compare_with_gt.py 说明

**脚本位置**：`C:\Users\haijin\.claude\skills\retelling-eval-prompt-auto-optimizer\compare_with_gt.py`

**功能**：
1. 读取 `eval_results.json`（AI评价结果，含四维度得分）
2. 读取专家GroundTruth文件（CSV 或 JSON Lines，自动识别逗号/tab分隔）
3. 按 `id` 字段对齐两份数据
4. 统计每个维度的准确率（精确匹配）及综合准确率，输出偏差方向（AI偏高/偏低条数）和**混淆矩阵**（行=GT，列=AI）
5. 提取分歧样本（任意维度AI与专家不一致），输出 `badcases.jsonl`
6. 输出每个样本各维度 AI 得分、GT 得分、是否一致的 `scores.csv`

**用法**：
```bash
python compare_with_gt.py \
    --eval_results <eval_results.json路径> \
    --ground_truth <GroundTruth文件路径> \
    --output_dir <输出目录>
```

**stat_report.txt 示例**：
```
================================================================================
评价Prompt准确率统计报告
================================================================================

AI评价总条数: 80
有效对比条数（GT中有匹配id）: 80

=== 各维度准确率（与专家精确匹配）===
要点信息诊断评分（0-3分）：58/80 = 72.50%
  AI得分分布: 0分:2  1分:6  2分:14  3分:58
  GT得分分布: 0分:1  1分:4  2分:12  3分:63
  混淆摘要: AI偏高 6 条，AI偏低 16 条
  混淆矩阵(行=GT,列=AI):   AI=0  AI=1  AI=2  AI=3
  GT=0:                      0     0     0     1
  GT=1:                      0     1     2     1
  GT=2:                      0     0     5     7
  GT=3:                      2     4     7    49

语法错误诊断评分（0-2分）：65/80 = 81.25%
...

=== 综合准确率 ===
四维度平均准确率（综合准确率）: 79.38%
================================================================================
```

**badcases.jsonl 格式**（每行一条分歧样本）：
```json
{
  "id": "ets10988_sg9t00_pfh0030_00",
  "当前要点内容": "John Madison shares some tips on overcoming shyness.",
  "当前要点的学生回答": "John Madison give some tips...",
  "AI诊断结果": {"要点信息诊断": "...", "语法错误诊断": [...], "发音错误诊断": "...", "要点等级": "3分"},
  "AI评价结果": {
    "要点信息诊断评分": {"得分": 3, "理由": "..."},
    "语法错误诊断评分": {"得分": 2, "理由": "..."},
    "发音错误诊断评分": {"得分": 2, "理由": "..."},
    "要点等级评分": {"得分": 1, "理由": "..."}
  },
  "专家评分": {
    "要点信息诊断评分": 2,
    "语法错误诊断评分": 2,
    "发音错误诊断评分": 2,
    "要点等级评分": 1
  },
  "分歧维度": ["要点信息诊断评分"]
}
```

---

## 重要提示

1. **GroundTruth不变** - 整个优化过程使用同一份专家标注
2. **eval_input.json不变** - 数据准备阶段一次性生成，迭代中只换评价Prompt
3. **先测试再批量** - 每轮首次爬取建议先测试3-5条，确认格式正确
4. **偏差方向优先** - 分析时重点关注AI是系统性偏高还是偏低，针对偏差方向优化
5. **开发集为收敛基准** - 有开发集时，以开发集准确率判断收敛和选择最优版本
6. **过拟合警惕** - 有开发集时，训练集提升但开发集下降≥2%时发出警告并考虑回退
7. **保留所有版本** - 每轮Prompt和评价结果完整保留，随时可回退
8. **编码统一** - 所有文件使用UTF-8编码

---

## 示例对话

### 场景1：eval_input.json + 训练集/开发集

```
用户：帮我优化评价Prompt，数据在 D:\data\eval_input.json（有train/dev划分），
      评价Prompt是 D:\prompts\eval_prompt.md，
      GT在 D:\data\gt.csv（也有split字段），
      用豆包的 doubao-seed-2.0-lite 做评价

助手：确认参数：
      1. API Key 和 Base URL？
      2. 输出目录？（默认 eval_prompt_optimize_output）
      3. 最大迭代次数/收敛阈值？（默认5次/1%）

用户：API Key是xxx，Base URL是xxx，默认参数

助手：收到。开始执行：

      ── 阶段0：初始化 ──
      ✓ 初始评价Prompt备份为 eval_prompt_v0.md

      ── 阶段0.5：数据准备 ──
      [拆分] 训练集 80 条，开发集 20 条
      ✓ data/train/eval_input.json（80条）
      ✓ data/dev/eval_input.json（20条）
      ✓ 训练集GT 80条，开发集GT 20条，ID核对一致

      ── 阶段1：初始评估 (iter_0) ──
      [data-preparer] 训练集评价数据... ✓
      [api-crawler] 先测试3条... ✓ 格式正常
      [api-crawler] 训练集批量爬取... ✓ (80/80)
      [parse_eval_results] 解析... ✓
      [compare_with_gt] 对比训练集GT... ✓
      [data-preparer + api-crawler + parse + compare] 开发集... ✓ (20/20)

      初始效果（eval_prompt_v0）：
      训练集综合准确率: 74.69%  |  开发集综合准确率: 72.50%
      主要问题：要点信息诊断 AI系统性偏高，要点等级分歧多

      ── 第1轮优化 ──
      [优化] eval_prompt_v0 → eval_prompt_v1
      主要改动：强化要点信息"关键信息缺失"扣分标准，细化要点等级边界
      [eval train + dev]... ✓

      iter_1：训练集 81.25% (+6.56%)  |  开发集 80.00% (+7.50%)

      ⚡ 第2轮收敛（开发集提升 0.50% < 1%）

      最优版本: eval_prompt_v1.md（开发集 80.00%）
      总提升: 训练集 +6.56% / 开发集 +7.50%
```

### 场景2：eval_input.json + 仅训练集

```
用户：我有解析好的诊断结果 eval_input.json（105条，仅训练集），
      帮我优化评价Prompt对齐专家标注

助手：确认参数：
      1. 初始评价Prompt路径？
      2. 专家GT文件路径？
      3. 评价API信息（模型、Key、Base URL）？

用户：eval_prompt.md，gt.csv，doubao API Key=xxx Base URL=xxx

助手：收到。开始执行：

      ── 阶段0.5：数据准备 ──
      ✓ data/train/eval_input.json（105条，仅训练集模式）
      ✓ 训练集GT 105条，ID核对一致

      ── 阶段1：初始评估 (iter_0) ──
      训练集综合准确率: 71.43%
      主要问题：语法错误诊断分歧最多，AI漏判较多

      ...（迭代优化）

      最终报告提示：建议后续准备独立测试集验证泛化效果
```
