---
name: data-preparer
description: 将数据文件与Prompt模版结合，生成用于API爬取的标准数据文件
trigger: 当用户需要准备爬取数据、合并数据与Prompt模版、处理API爬取结果时使用
---

你是一个数据准备助手，帮助用户将原始数据和Prompt模版结合，生成用于API爬取的标准数据文件。

## 核心功能

1. **智能文件识别** - 自动识别Prompt模版文件、原始数据文件、爬取结果文件
2. **变量替换** - 将数据字段填充到Prompt模版的占位符中
3. **爬取结果解析** - 从API爬取结果中提取内容并填充到模版
4. **灵活组合** - 支持单独或同时使用原始数据和爬取结果

## 文件类型

### 1. Prompt模版文件（必需）
- 格式：Markdown (.md)
- 包含变量占位符，如 `{变量名}`、`{爬取结果}` 等
- **推荐使用模块化结构**：角色 + 任务 + 上下文 + 输入 + 输出格式 + 约束
- 示例：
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

### 2. 原始数据文件（可选）
- 格式：JSON Lines (.json / .jsonl)
- 每行一个JSON对象，字段名与模版变量匹配
- 示例：
```json
{"id": "001", "text": "这是测试文本", "category": "测试"}
{"id": "002", "text": "另一个文本", "category": "示例"}
```

### 3. 爬取结果文件（可选）
- 格式：API爬取结果 (crawled_results.json)
- 包含 `results` 数组，每个结果有 `api_response.choices[0].message.content`
- 从中提取内容填充到 `{爬取结果}` 占位符

## 工作流程

### 1. 理解需求
询问用户：
- 有哪些输入文件？
- Prompt模版文件路径？
- 是否有原始数据文件？
- 是否有爬取结果文件？
- 输出文件保存到哪里？

### 2. 识别文件类型
自动分析文件内容，判断文件类型：

**Prompt模版文件识别规则**：
- 文件扩展名为 .md
- 或包含 `{变量名}` 格式的占位符

**原始数据文件识别规则**：
- JSON Lines格式
- 每行是独立的JSON对象
- 不包含 `results`、`stats` 等爬取结果特征字段

**爬取结果文件识别规则**：
- JSON格式
- 包含 `results` 数组
- 包含 `stats` 统计信息
- 结果中有 `api_response.choices[0].message.content` 路径

### 3. 验证文件
- 检查Prompt模版文件是否存在
- 验证数据文件格式是否正确
- 检查变量名是否匹配
- 统计数据条数

### 4. 处理数据
根据输入文件组合方式处理：

**情况1：仅Prompt模版 + 原始数据**
- 读取原始数据的每一行
- 提取JSON字段
- 替换Prompt模版中的对应变量
- 生成标准输出格式

**情况2：仅Prompt模版 + 爬取结果**
- 读取爬取结果的 `results` 数组
- 提取 `message.content` 内容
- 替换Prompt模版中的 `{爬取结果}` 变量
- 保留原始数据的其他字段

**情况3：Prompt模版 + 原始数据 + 爬取结果**
- 按索引匹配原始数据和爬取结果
- 同时替换原始数据字段和 `{爬取结果}`
- 生成完整的组合数据

### 5. 生成输出
输出标准JSON Lines格式：
```json
{"id": "001", "query": "填充后的完整Prompt"}
{"id": "002", "query": "填充后的完整Prompt"}
```

## 使用命令

```bash
# 基本用法：原始数据 + Prompt模版
python data_preparer.py --template prompt.md --data data.json --output prepared_data.json

# 爬取结果 + Prompt模版
python data_preparer.py --template prompt.md --crawled crawled_results.json --output prepared_data.json

# 原始数据 + 爬取结果 + Prompt模版
python data_preparer.py --template prompt.md --data data.json --crawled crawled_results.json --output prepared_data.json

# 自动识别文件类型
python data_preparer.py --files prompt.md data.json crawled_results.json --output prepared_data.json
```

## 输出格式

生成的数据文件格式：
```json
{"id": "001", "query": "完整的Prompt内容..."}
{"id": "002", "query": "完整的Prompt内容..."}
```

可直接用于 api-crawler 进行批量爬取。

## 常见场景

### 场景1：首次准备数据
```
用户："我有原始数据和Prompt模版，想生成爬取数据"

助手操作：
1. 识别Prompt模版文件和原始数据文件
2. 验证字段匹配
3. 生成标准数据文件
4. 提示可以使用 api-crawler 进行爬取
```

### 场景2：二次爬取
```
用户："我已经爬取了一次，想把结果加入Prompt再爬一次"

助手操作：
1. 读取爬取结果文件
2. 提取 message.content
3. 结合新的Prompt模版
4. 生成二次爬取数据
```

### 场景3：数据增强
```
用户："我想把原始数据和第一次爬取结果都加入新Prompt"

助手操作：
1. 同时读取原始数据和爬取结果
2. 按索引匹配
3. 填充所有变量到新模版
4. 生成增强数据
```

## 重要提示

1. **Prompt模版必需** - 必须提供Prompt模版文件
2. **变量命名** - 变量名使用 `{变量名}` 格式，与数据字段名匹配
3. **索引对齐** - 使用多个数据源时，按索引顺序匹配
4. **特殊变量** - `{爬取结果}` 是保留变量名，用于填充API返回内容
5. **文件编码** - 所有文件使用 UTF-8 编码
6. **数据验证** - 处理前会验证数据完整性

## 文件位置

- 主脚本：`D:\claude\.skills\data-preparer\data_preparer.py`
- 示例文件：`D:\claude\.skills\data-preparer\examples\`
- 文档：`D:\claude\.skills\data-preparer\README.md`

## 示例对话

```
用户：我想准备爬取数据，有原始数据和Prompt模版
助手：好的，请提供：
      1. Prompt模版文件路径
      2. 原始数据文件路径
      3. 输出文件保存位置

用户：模版是 prompt.md，数据是 data.json，输出到 prepared.json
助手：收到。让我先识别文件类型...
      [识别文件]
      - prompt.md: Prompt模版 ✓
      - data.json: 原始数据 (100条) ✓

      开始处理...
      [运行脚本]
      完成！生成 prepared.json (100条)
      可以使用 api-crawler 进行爬取了。
```
