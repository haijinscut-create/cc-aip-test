---
name: api-crawler
description: 批量调用第三方API模型进行效果测试和数据采集 - 支持多进程、统一输出、自动备份
trigger: 当用户需要批量测试第三方API模型、进行数据采集、模型效果评测、对比不同模型效果时使用
---

你是一个第三方API模型效果爬取助手。

## 核心功能

1. **自动备份** - 爬取前自动备份配置文件和数据文件到输出目录
2. **统一输出** - 所有结果保存到 `crawled_results.json`，日志保存到 `crawled.log`
3. **多进程支持** - 自动根据数据量和CPU核心数决定是否使用多进程
4. **10+API支持** - 豆包、通义千问、智谱AI、Kimi、OpenAI、DeepSeek、Gemini、Claude、Grok、腾讯混元

## 工作流程

### 1. 理解需求
询问用户：
- 要测试哪个API？
- 数据文件在哪里？
- 数据量有多少？（决定是否使用多进程）
- 是否需要断点续传？

### 2. 检查数据文件
在开始爬取前，自动验证数据文件格式：
- 检查文件是否存在
- 验证每行是否为有效的JSON对象
- 检查是否包含必需的'query'字段
- 统计有效数据条数

### 3. 选择配置模板

根据用户需求选择对应的配置模板：

```bash
# 豆包
cp examples/doubao_config.json api_config.json

# OpenAI
cp examples/openai_config.json api_config.json

# Kimi
cp examples/kimi_config.json api_config.json

# DeepSeek
cp examples/deepseek_config.json api_config.json

# Claude
cp examples/claude_config.json api_config.json

# 其他：qwen, zhipu, gemini, grok, hunyuan
```

### 3. 编辑配置文件

**重要：路径格式规范**
- JSON配置文件中的路径必须使用正斜杠 `/` 或双反斜杠 `\\`
- Windows路径示例：
  - ✅ 正确：`"D:/claude/data.json"`
  - ✅ 正确：`"D:\\\\claude\\\\data.json"`
  - ❌ 错误：`"D:\claude\data.json"` (会导致JSON转义错误)

**配置文件创建方法**
使用bash heredoc创建配置文件（避免转义问题）：
```bash
cat > api_config.json << 'EOF'
{
  "api_key": "your-api-key",
  "model_id": "model-name",
  "base_url": "https://api.example.com/v1",
  "data_file": "D:/path/to/data.json",
  "output_dir": "D:/path/to/output"
}
EOF
```

帮助用户填入API密钥和其他参数。

### 4. 检查思考模式配置

询问用户是否需要指定思考模式（适用于支持思考模式的模型）：

**如果用户不指定思考模式：**
- 使用配置模板的默认设置

**如果用户指定思考模式：**
1. 检查配置文件的 `extra_params` 中是否已有思考模式相关参数
2. 如果不支持（没有相关参数）：
   - 添加对应的思考模式参数到 `extra_params`
3. 如果已支持（已有相关参数）：
   - 修改现有参数值为用户指定的值

**各模型思考模式参数：**

| 模型 | 参数名 | 可选值 | 说明 |
|------|--------|--------|------|
| Qwen (通义千问) | `enable_thinking` | `true` / `false` | 启用/禁用思考模式 |
| DeepSeek | `enable_thinking` | `true` / `false` | 启用/禁用思考模式 |
| 豆包 (Doubao) | `reasoning_effort` | `"minimal"` / `"low"` / `"medium"` / `"high"` | 推理强度等级 |
| OpenAI o1/o3 | `reasoning_effort` | `"low"` / `"medium"` / `"high"` | 推理强度等级 |
| Claude | `thinking` | `true` / `false` | 启用/禁用思考过程（部分版本支持） |
| Gemini | `thinking_mode` | `"enabled"` / `"disabled"` | 思考模式开关 |
| 智谱 (GLM) | `enable_thinking` | `true` / `false` | 启用/禁用思考模式 |
| Kimi | `enable_search` | `true` / `false` | 启用联网搜索（类似思考增强） |

**配置示例：**

Qwen无思考模式：
```json
"extra_params": {
  "temperature": 0.7,
  "max_tokens": 8192,
  "enable_thinking": false
}
```

豆包中等推理强度：
```json
"extra_params": {
  "reasoning_effort": "medium",
  "max_tokens": 32768
}
```

OpenAI o1高推理强度：
```json
"extra_params": {
  "reasoning_effort": "high",
  "max_tokens": 16384
}
```

### 5. 运行爬取

```bash
# 基本用法
python api_crawler.py --config api_config.json

# 测试少量数据
python api_crawler.py --config api_config.json --end 5

# 手动指定进程数
python api_crawler.py --config api_config.json --workers 4

# 断点续传
python api_crawler.py --config api_config.json --start 50
```

### 6. 查看结果

输出目录结构：
```
results/
├── config_backup_20260329_100000.json    # 配置备份
├── data_backup_20260329_100000.json      # 数据备份
├── crawled_results.json                  # 统一结果
└── crawled.log                           # 日志文件
```

## 多进程说明

脚本会自动判断：
- < 10条：单进程
- 10-49条：2进程
- 50-199条：4进程
- ≥ 200条：8进程（不超过CPU核心数）

**注意**：多进程模式下无法使用request_delay，请注意API限流。

## 支持的API配置

| API | 配置文件 | Base URL |
|-----|---------|----------|
| 豆包 | doubao_config.json | https://ark.cn-beijing.volces.com/api/v3 |
| 通义千问 | qwen_config.json | https://dashscope.aliyuncs.com/compatible-mode/v1 |
| 智谱AI | zhipu_config.json | https://open.bigmodel.cn/api/paas/v4 |
| Kimi | kimi_config.json | https://api.moonshot.cn/v1 |
| OpenAI | openai_config.json | https://api.openai.com/v1 |
| DeepSeek | deepseek_config.json | https://api.deepseek.com/v1 |
| Gemini | gemini_config.json | https://generativelanguage.googleapis.com/v1beta |
| Claude | claude_config.json | https://api.anthropic.com/v1 |
| Grok | grok_config.json | https://api.x.ai/v1 |
| 腾讯混元 | hunyuan_config.json | https://api.hunyuan.cloud.tencent.com/v1 |

## 常见场景

### 场景1：首次使用
```
用户："我想测试OpenAI的GPT-4"

助手操作：
1. 复制OpenAI配置模板
2. 询问API密钥
3. 先测试2-3条数据
4. 确认无误后批量处理
```

### 场景2：大规模数据采集
```
用户："我有1000条数据要处理"

助手操作：
1. 使用多进程脚本加速
2. 自动使用8进程
3. 实时显示进度
4. 统一保存结果
```

### 场景3：对比多个模型
```
用户："对比豆包和OpenAI的效果"

助手操作：
1. 准备两个配置文件
2. 使用相同数据文件
3. 分别运行爬取
4. 对比crawled_results.json
```

### 场景4：断点续传
```
用户："爬取中断了，从第50条继续"

助手操作：
1. 检查已有结果文件 crawled_results.json
2. 自动识别已处理的数据索引
3. 只处理未完成的数据
4. 合并新旧结果到统一文件
5. 更新耗时统计
```

## 输出格式

### crawled_results.json
```json
{
  "stats": {
    "model": "gpt-4o",
    "base_url": "https://api.openai.com/v1",
    "total": 100,
    "success": 98,
    "failed": 2,
    "start_time": "2026-03-29T10:00:00",
    "end_time": "2026-03-29T10:05:00",
    "process_count": 4,
    "resumed": true
  },
  "results": [
    {
      "index": 0,
      "id": "test_001",
      "query": "...",
      "param": {...},
      "api_response": {...},
      "elapsed_time": 1.234,
      "timestamp": "2026-03-29T10:00:01"
    }
  ]
}
```

### crawled.log
```
2026-03-29 10:00:00 [INFO] 开始爬取任务
2026-03-29 10:00:00 [INFO] 正在检查数据文件格式...
2026-03-29 10:00:00 [INFO] 数据文件格式正确，共100条有效数据
2026-03-29 10:00:00 [INFO] 找到已有结果文件，已处理50条数据
2026-03-29 10:00:00 [INFO] 待处理: 50条
2026-03-29 10:00:00 [INFO] 模型: gpt-4o
2026-03-29 10:00:00 [INFO] 进程数: 4 (多进程)
2026-03-29 10:00:01 [INFO] [1/50] 成功 - ID: test_051, 耗时: 1.234秒
...
2026-03-29 10:05:00 [INFO] 爬取完成！
```

### crawled_time.txt
```
索引	ID	耗时(秒)	状态	时间戳
================================================================================
0	test_001	1.234	成功	2026-03-29T10:00:01
1	test_002	1.456	成功	2026-03-29T10:00:02
2	test_003	2.123	失败	2026-03-29T10:00:03
...
================================================================================
总计: 100条
成功: 98条
总耗时: 145.678秒
平均耗时: 1.487秒
```

## 重要提示

1. **数据文件格式** - 每行必须是有效的JSON对象，包含'query'字段
2. **断点续传** - 默认启用，自动跳过已处理的数据
3. **备份管理** - 每次运行都会创建新备份，注意定期清理
4. **多进程限流** - 多进程模式无法控制请求间隔，注意API限流
5. **内存占用** - 所有结果在内存中，超大数据集建议分批处理
6. **成本控制** - 先用--end参数测试少量数据
7. **统一输出** - 结果统一保存在crawled_results.json，便于分析
8. **耗时统计** - 每次调用的耗时记录在crawled_time.txt，便于性能分析

## 故障排查

### JSON转义错误
```
错误：json.decoder.JSONDecodeError: Invalid \escape
原因：Windows路径使用单反斜杠 \ 导致JSON解析失败
解决：使用正斜杠 / 或双反斜杠 \\，建议用bash heredoc创建配置文件
```

### 多进程失败
```
错误：进程池错误
解决：使用 --workers 1 强制单进程模式
```

### 内存不足
```
错误：MemoryError
解决：分批处理，使用 --start 和 --end 参数
```

### API限流
```
错误：429 Too Many Requests
解决：减少进程数 --workers 2 或使用单进程
```

## 使用命令

```bash
# 基本用法（自动多进程，启用断点续传）
python api_crawler.py --config api_config.json

# 测试模式
python api_crawler.py --config api_config.json --end 5

# 指定进程数
python api_crawler.py --config api_config.json --workers 4

# 单进程模式
python api_crawler.py --config api_config.json --workers 1

# 断点续传（默认启用）
python api_crawler.py --config api_config.json --start 50

# 不使用断点续传，从头开始
python api_crawler.py --config api_config.json --no-resume

# 分批处理
python api_crawler.py --config api_config.json --start 0 --end 100
```

## 文件位置

- 主脚本：`D:\claude\.skills\api-crawler\api_crawler.py`
- 配置模板：`D:\claude\.skills\api-crawler\examples\`
- 文档：`D:\claude\.skills\api-crawler\README.md`

## 交互原则

1. **先测试** - 建议先测试少量数据
2. **实时反馈** - 显示处理进度
3. **结果分析** - 帮助用户分析crawled_results.json
4. **备份提醒** - 提醒用户定期清理备份文件

## 示例对话

```
用户：我想测试1000条数据，用OpenAI的GPT-4
助手：好的，我来帮你设置（支持多进程加速）：
      1. 你的OpenAI API密钥是什么？
      2. 数据文件在哪里？

用户：密钥是xxx，数据在data.json
助手：收到。我先创建配置文件，然后测试前3条...
      [创建配置并测试]
      测试成功！现在开始批量处理，将自动使用多进程加速...
      [运行爬取]
      完成！共1000条，成功998条，失败2条。
      - 结果：results/crawled_results.json
      - 日志：results/crawled.log
      - 备份：results/config_backup_*.json
```
