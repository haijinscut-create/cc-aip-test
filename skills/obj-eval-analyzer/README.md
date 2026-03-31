# 客观任务效果评估工具 (Obj Eval Analyzer)

客观任务效果指标统计和问题总结工具，支持单标签/多标签评估。

## 功能特性

- 预测结果解析（单标签字符串 / 多标签JSON）
- 准确率、混淆矩阵、精确率、召回率、F1统计
- BadCase自动提取
- AI逐条分析错误原因
- 问题总结报告生成

## 快速开始

### 1. 准备文件

- 爬取结果文件：api-crawler生成的 `crawled_results.json`
- GroundTruth文件：CSV或JSON格式的标签文件

### 2. 运行评估

```bash
# 单标签评估
python eval_analyzer.py --crawled crawled_results.json --ground-truth labels.csv --output eval_results

# 多标签评估（自动识别）
python eval_analyzer.py --crawled crawled_results.json --ground-truth labels_multi.csv --output eval_results
```

### 3. 查看结果

脚本会生成：
- `predict.csv` / `predict_维度名.csv` - 预测结果合并
- `stat.txt` / `stat_维度名.txt` - 准确率和混淆矩阵
- `badcase.csv` / `badcase_维度名.csv` - BadCase数据

之后由AI助手分析BadCase并生成：
- `analysis_results.csv` - 逐条分析结果
- `analysis_report.md` - 问题总结报告

## GroundTruth文件格式

### CSV格式

单标签：
```csv
id,label
001,正面
002,负面
```

多标签（列名即维度名）：
```csv
id,情感,主题
001,正面,科技
002,负面,体育
```

### JSON格式（JSON Lines）

单标签：
```json
{"id": "001", "label": "正面"}
{"id": "002", "label": "负面"}
```

多标签（字段名即维度名）：
```json
{"id": "001", "情感": "正面", "主题": "科技"}
{"id": "002", "情感": "负面", "主题": "体育"}
```

## 命令行参数

```
--crawled PATH       爬取结果文件路径（必需）
--ground-truth PATH  GroundTruth文件路径（必需）
--output PATH        输出目录（默认: eval_results）
```

## 输出说明

### stat.txt 格式
```
=== 评估报告 ===
总数: 100
正确: 85
准确率: 85.00%

=== 混淆矩阵 ===
预测\标签    正面    负面    中性
正面         40      3       2
负面         5       35      1
中性         2       2       10

=== 各类别指标 ===
正面: 精确率=88.89% 召回率=85.11% F1=86.96% 样本数=47
负面: 精确率=85.37% 召回率=87.50% F1=86.42% 样本数=40
中性: 精确率=76.92% 召回率=71.43% F1=74.07% 样本数=14
```

## 完整工作流

```bash
# 1. 准备数据（data-preparer）
python data_preparer.py --template prompt.md --data raw_data.json --output prepared.json

# 2. 爬取模型结果（api-crawler）
python api_crawler.py --config api_config.json

# 3. 评估效果（eval-analyzer）
python eval_analyzer.py --crawled results/crawled_results.json --ground-truth labels.csv --output eval_results

# 4. AI分析BadCase并生成报告（由AI助手完成）
```

## 注意事项

1. 爬取结果和GroundTruth按索引顺序对齐
2. 多标签时模型预测结果需为JSON格式，键名与GroundTruth维度名一致
3. 所有文件使用UTF-8编码
4. 数据量不一致时自动截取较短的部分

## 文件位置

- 主脚本：`D:\claude\.skills\obj-eval-analyzer\eval_analyzer.py`
- 示例文件：`D:\claude\.skills\obj-eval-analyzer\examples\`
- 技能定义：`D:\claude\.skills\obj-eval-analyzer\skill.md`

## 许可证

MIT License
