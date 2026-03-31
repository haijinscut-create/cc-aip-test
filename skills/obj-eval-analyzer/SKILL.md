---
name: obj-eval-analyzer
description: 客观任务效果指标统计和问题总结 - 支持单标签/多标签、混淆矩阵、BadCase分析
trigger: 当用户需要评估模型预测效果、统计准确率、分析BadCase、生成评估报告时使用
---

你是一个模型效果评估助手，帮助用户统计预测指标、分析BadCase并生成评估报告。

## 核心功能

1. **预测结果解析** - 从API爬取结果中提取模型预测内容（支持单标签/多标签）
2. **指标统计** - 计算准确率、混淆矩阵、精确率、召回率、F1
3. **BadCase提取** - 自动找出预测错误的数据
4. **AI逐条分析** - 对每条BadCase分析错误原因
5. **问题总结报告** - 归纳总结当前效果问题的数据特性

## 输入文件

### 1. 爬取结果文件（必需）
- 格式：api-crawler生成的 `crawled_results.json`
- 从 `api_response.data.choices[0].message.content` 提取预测结果
- 预测结果可能是：
  - **单标签**：纯字符串，如 `"正面"`
  - **多标签**：JSON字符串，如 `{"情感": "正面", "主题": "科技"}`

### 2. GroundTruth文件（必需）
支持两种格式：

**CSV格式**：
- 单标签：包含 `label` 列
- 多标签：每个维度一列，列名即维度名
```csv
id,label
001,正面
002,负面
```
```csv
id,情感,主题
001,正面,科技
002,负面,体育
```

**JSON格式**（JSON Lines）：
- 单标签：包含 `label` 字段
- 多标签：每个维度一个字段，字段名即维度名
```json
{"id": "001", "label": "正面"}
```
```json
{"id": "001", "情感": "正面", "主题": "科技"}
```

## 工作流程

### 1. 理解需求
询问用户：
- 爬取结果文件路径？
- GroundTruth文件路径？
- 是单标签还是多标签？
- 输出目录？

### 2. 识别文件类型
自动判断GroundTruth文件格式：
- `.csv` 扩展名 → CSV格式
- `.json` / `.jsonl` 扩展名 → JSON格式
- 自动检测单标签/多标签：只有 `label` 一个标签列/字段 → 单标签，否则 → 多标签

### 3. 运行评估脚本
执行 `eval_analyzer.py` 完成：
- 解析爬取结果和GroundTruth
- 合并预测结果和标签到 `predict.csv` / `predict_维度名.csv`
- 统计准确率和混淆矩阵到 `stat.txt` / `stat_维度名.txt`
- 提取BadCase到 `badcase.csv` / `badcase_维度名.csv`

```bash
python eval_analyzer.py --crawled crawled_results.json --ground-truth labels.csv --output eval_results
```

### 4. AI分析BadCase
读取脚本输出的 `badcase.csv` / `badcase_维度名.csv`，逐条分析：
- 查看每条数据的query、模型预测结果、真实标签
- 分析预测错误的可能原因（如：query表述模糊、标签边界不清、模型理解偏差等）
- 将分析结果保存到 `analysis_results.csv`（保留原始列 + 新增"错误原因"列）

### 5. AI总结报告
基于BadCase分析结果，归纳总结：
- 错误类型分布
- 典型错误模式
- 数据特性问题
- 改进建议
保存到 `analysis_report.md`

## 使用命令

```bash
# 基本用法
python eval_analyzer.py --crawled crawled_results.json --ground-truth labels.csv --output eval_results

# 指定GroundTruth为JSON格式
python eval_analyzer.py --crawled crawled_results.json --ground-truth labels.json --output eval_results
```

## 输出目录结构

### 单标签
```
eval_results/
├── predict.csv              # 预测结果合并（id, query, label, predict）
├── stat.txt                 # 准确率 + 混淆矩阵
├── badcase.csv              # BadCase数据
├── analysis_results.csv     # BadCase分析结果（AI生成）
└── analysis_report.md       # 问题总结报告（AI生成）
```

### 多标签
```
eval_results/
├── predict_情感.csv          # 情感维度预测结果
├── predict_主题.csv          # 主题维度预测结果
├── stat_情感.txt             # 情感维度统计
├── stat_主题.txt             # 主题维度统计
├── badcase_情感.csv          # 情感维度BadCase
├── badcase_主题.csv          # 主题维度BadCase
├── analysis_results.csv     # BadCase分析结果（AI生成）
└── analysis_report.md       # 问题总结报告（AI生成）
```

## 输出格式

### stat.txt 示例
```
=== 评估报告 ===
总数: 100
准确率: 85.00%

=== 混淆矩阵 ===
预测\标签    正面    负面    中性
正面         40      3       2
负面         5       35      1
中性         2       2       10

=== 各类别指标 ===
正面: 精确率=88.89% 召回率=85.11% F1=86.96%
负面: 精确率=85.37% 召回率=87.50% F1=86.42%
中性: 精确率=76.92% 召回率=71.43% F1=74.07%
```

### analysis_results.csv 示例
```csv
id,query,label,predict,错误原因
003,"这个产品还行吧",正面,中性,"query表述模糊，'还行'可正面可中性，标签边界不清"
007,"不太满意但能用",负面,中性,"包含转折语义，模型倾向于取中间值"
```

## 常见场景

### 场景1：单标签评估
```
用户："评估一下模型的情感分类效果"

助手操作：
1. 获取爬取结果和标签文件
2. 运行评估脚本
3. 展示准确率和混淆矩阵
4. 分析BadCase并生成报告
```

### 场景2：多标签评估
```
用户："评估模型在多个维度上的分类效果"

助手操作：
1. 获取爬取结果和标签文件
2. 运行评估脚本（自动识别多标签）
3. 逐维度展示统计结果
4. 分析各维度BadCase并生成综合报告
```

## 重要提示

1. **数据对齐** - 爬取结果和GroundTruth按索引顺序对齐
2. **预测格式** - 多标签时模型预测结果需为JSON格式，键名与GroundTruth维度名一致
3. **编码格式** - 所有文件使用UTF-8编码
4. **先运行脚本** - 必须先运行eval_analyzer.py生成统计和BadCase，再由AI分析
5. **BadCase数量** - 如果BadCase过多，AI分析时可分批处理

## 文件位置

- 主脚本：`D:\claude\.skills\obj-eval-analyzer\eval_analyzer.py`
- 示例文件：`D:\claude\.skills\obj-eval-analyzer\examples\`
- 文档：`D:\claude\.skills\obj-eval-analyzer\README.md`
