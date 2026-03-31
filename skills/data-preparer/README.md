# 数据准备工具 (Data Preparer)

将数据文件与Prompt模版结合，生成用于API爬取的标准数据文件。

## 功能特性

- ✅ **智能文件识别** - 自动识别Prompt模版、原始数据、爬取结果文件
- ✅ **灵活组合** - 支持单独或同时使用多种数据源
- ✅ **变量替换** - 自动将数据字段填充到Prompt模版
- ✅ **爬取结果解析** - 从API返回中提取内容并填充
- ✅ **标准输出** - 生成JSON Lines格式，可直接用于api-crawler

## 安装

无需额外安装，Python 3.6+ 即可运行。

## 快速开始

### 1. 准备文件

**Prompt模版** (`prompt.md`) - 推荐使用模块化结构：
```markdown
## 角色 (Role)
你是一位文本分析专家。

## 任务 (Task)
对给定文本进行分析。

## 输入 (Input)
**文本**: {text}
**类别**: {category}
**参考结果**: {爬取结果}

## 输出格式 (Output Format)
请以JSON格式输出分析结果。

## 约束 (Constraints)
1. 分析必须客观准确
2. 输出必须遵循JSON格式
```

**原始数据** (`data.json`):
```json
{"id": "001", "text": "测试文本", "category": "测试"}
{"id": "002", "text": "示例文本", "category": "示例"}
```

### 2. 运行处理

```bash
# 基本用法
python data_preparer.py --template prompt.md --data data.json --output prepared.json

# 自动识别文件类型
python data_preparer.py --files prompt.md data.json --output prepared.json
```

### 3. 查看结果

生成的 `prepared.json`:
```json
{"id": "001", "query": "# 任务说明\n**文本**: 测试文本\n**类别**: 测试\n..."}
{"id": "002", "query": "# 任务说明\n**文本**: 示例文本\n**类别**: 示例\n..."}
```

## 使用场景

### 场景1：原始数据 + Prompt模版

适用于首次准备爬取数据。

```bash
python data_preparer.py \
  --template prompt.md \
  --data raw_data.json \
  --output prepared_data.json
```

### 场景2：爬取结果 + 新Prompt模版

适用于二次爬取，将第一次的结果作为输入。

```bash
python data_preparer.py \
  --template new_prompt.md \
  --crawled crawled_results.json \
  --output prepared_data_v2.json
```

### 场景3：原始数据 + 爬取结果 + Prompt模版

适用于数据增强，同时使用原始数据和爬取结果。

```bash
python data_preparer.py \
  --template enhanced_prompt.md \
  --data raw_data.json \
  --crawled crawled_results.json \
  --output enhanced_data.json
```

## 文件格式说明

### Prompt模版文件

- 格式：Markdown (.md)
- 变量占位符：`{变量名}`
- 特殊变量：`{爬取结果}` 用于填充API返回内容
- **推荐使用模块化结构**：角色 + 任务 + 上下文 + 输入 + 输出格式 + 约束

示例：
```markdown
## 角色 (Role)
你是一位专业的文本分析专家。

## 任务 (Task)
对给定文本进行全面分析。

## 上下文 (Context)
这是第二轮评估，需要结合第一轮结果。

## 输入 (Input)
**文本**: {text}
**类别**: {category}
**第一轮结果**: {爬取结果}

## 输出格式 (Output Format)
请以JSON格式输出分析结果。

## 约束 (Constraints)
1. 分析必须客观准确
2. 输出必须遵循JSON格式
```

### 原始数据文件

- 格式：JSON Lines (.json / .jsonl)
- 每行一个JSON对象
- 字段名与模版变量匹配

示例：
```json
{"id": "001", "text": "内容1", "category": "类别1"}
{"id": "002", "text": "内容2", "category": "类别2"}
```

### 爬取结果文件

- 格式：api-crawler生成的 `crawled_results.json`
- 包含 `results` 数组和 `stats` 统计信息
- 自动提取 `api_response.choices[0].message.content`

## 命令行参数

```
--template PATH    Prompt模版文件路径（必需）
--data PATH        原始数据文件路径（可选）
--crawled PATH     爬取结果文件路径（可选）
--files PATH...    自动识别的文件列表（可选）
--output PATH      输出文件路径（必需）
```

## 文件类型自动识别

使用 `--files` 参数可以自动识别文件类型：

```bash
python data_preparer.py \
  --files prompt.md data.json crawled_results.json \
  --output output.json
```

识别规则：
- `.md` 扩展名 → Prompt模版
- 包含 `results` 和 `stats` → 爬取结果
- JSON Lines格式 → 原始数据

## 输出格式

生成的文件为JSON Lines格式，每行包含：
- `id`: 数据ID
- `query`: 填充后的完整Prompt

可直接用于 `api-crawler` 进行批量爬取。

## 示例工作流

### 完整的两次爬取流程

```bash
# 第一次爬取
# 1. 准备数据
python data_preparer.py \
  --template prompt_v1.md \
  --data raw_data.json \
  --output prepared_v1.json

# 2. 执行爬取
python api_crawler.py --config api_config.json

# 第二次爬取
# 3. 准备增强数据（包含第一次结果）
python data_preparer.py \
  --template prompt_v2.md \
  --data raw_data.json \
  --crawled results/crawled_results.json \
  --output prepared_v2.json

# 4. 执行第二次爬取
python api_crawler.py --config api_config.json
```

## 注意事项

1. **Prompt模版必需** - 必须提供Prompt模版文件
2. **至少一个数据源** - 必须提供原始数据或爬取结果之一
3. **变量命名** - 使用 `{变量名}` 格式，与数据字段匹配
4. **索引对齐** - 多数据源时按索引顺序匹配
5. **文件编码** - 所有文件使用UTF-8编码
6. **特殊变量** - `{爬取结果}` 是保留变量名

## 故障排查

### 变量未替换

**问题**: 输出中仍有 `{变量名}` 占位符

**解决**:
- 检查数据文件中是否有对应字段
- 确认字段名拼写正确
- 验证JSON格式是否正确

### 文件识别错误

**问题**: 自动识别的文件类型不正确

**解决**:
- 使用明确的参数 `--template`、`--data`、`--crawled`
- 检查文件格式是否符合规范

### 爬取结果提取失败

**问题**: 显示 `[提取失败]`

**解决**:
- 确认爬取结果文件格式正确
- 检查 `api_response.choices[0].message.content` 路径是否存在

## 文件位置

- 主脚本：`D:\claude\.skills\data-preparer\data_preparer.py`
- 示例文件：`D:\claude\.skills\data-preparer\examples\`
- 技能定义：`D:\claude\.skills\data-preparer\skill.md`

## 与 api-crawler 配合使用

```bash
# 1. 准备数据
python data_preparer.py --template prompt.md --data data.json --output prepared.json

# 2. 配置api-crawler
cp examples/qwen_config.json api_config.json
# 编辑 api_config.json，设置 "data_file": "prepared.json"

# 3. 执行爬取
python api_crawler.py --config api_config.json

# 4. 查看结果
cat results/crawled_results.json
```

## 许可证

MIT License
