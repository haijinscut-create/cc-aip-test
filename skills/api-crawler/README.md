# 第三方API模型效果爬取工具

通用的第三方API批量调用工具，支持多进程、统一输出、自动备份、断点续传、耗时统计。

## 核心特性

1. **数据文件验证** - 爬取前自动检查数据文件格式（每行一个JSON对象）
2. **自动备份** - 爬取前自动备份配置文件和数据文件到输出目录
3. **统一输出** - 结果保存到 `crawled_results.json`，日志保存到 `crawled.log`
4. **断点续传** - 自动检测已处理数据，只处理未完成部分，合并新旧结果
5. **耗时统计** - 记录每次API调用耗时到 `crawled_time.txt`
6. **多进程支持** - 自动根据数据量和CPU核心数决定是否使用多进程
7. **10+API模板** - 豆包、通义千问、智谱AI、Kimi、OpenAI、DeepSeek、Gemini、Claude、Grok、腾讯混元

## 安装依赖

```bash
pip install requests
```

## 快速开始

### 1. 选择配置模板

```bash
cp examples/doubao_config.json api_config.json
# 或 openai_config.json / kimi_config.json / deepseek_config.json 等
```

### 2. 编辑配置文件

```json
{
  "api_key": "your_actual_api_key",
  "model_id": "model-name",
  "base_url": "https://api.example.com/v1",
  "data_file": "data.json",
  "output_dir": "results"
}
```

### 3. 准备数据文件

每行一个JSON对象，必须包含 `query` 字段：

**纯文本数据**：
```json
{"id": "test_001", "query": "你的问题1", "param": {"temperature": 0.7}}
{"id": "test_002", "query": "你的问题2"}
```

**多模态数据（文本+图片）**：
```json
{"id": "test_001", "query": "请批改这篇作文", "image_url": "https://example.com/image1.jpg"}
{"id": "test_002", "query": "分析这张图片", "image_url": "data:image/jpeg;base64,/9j/4AAQ..."}
```

支持的图片格式：
- HTTP/HTTPS URL
- Base64编码的Data URL

### 4. 运行爬取

```bash
# 基本用法（自动多进程，启用断点续传）
python api_crawler.py --config api_config.json

# 测试前5条
python api_crawler.py --config api_config.json --end 5

# 指定进程数
python api_crawler.py --config api_config.json --workers 4

# 不使用断点续传，从头开始
python api_crawler.py --config api_config.json --no-resume
```

## 输出结构

```
results/
├── api_config.json                       # 配置文件备份
├── data.json                             # 数据文件备份
├── crawled_results.json                  # 统一结果文件（JSON Lines格式）
├── crawled.log                           # 日志文件
└── crawled_time.txt                      # 耗时统计
```

### crawled_results.json（JSON Lines格式）

每行一条结果：

```json
{"index": 0, "id": "test_001", "query": "...", "param": {...}, "api_response": {...}, "elapsed_time": 1.234, "timestamp": "2026-03-29T10:00:01"}
{"index": 1, "id": "test_002", "query": "...", "param": {...}, "api_response": {...}, "elapsed_time": 1.456, "timestamp": "2026-03-29T10:00:02"}
```

### crawled_time.txt

```
索引	ID	耗时(秒)	状态	时间戳
================================================================================
0	test_001	1.234	成功	2026-03-29T10:00:01
1	test_002	1.456	成功	2026-03-29T10:00:02
2	test_003	2.123	失败	2026-03-29T10:00:03
================================================================================
总计: 3条
成功: 2条
总耗时: 2.690秒
平均耗时: 1.345秒
```

## 断点续传

默认启用断点续传。当爬取中断后再次运行时：

1. 自动检测 `crawled_results.json` 中已处理的数据（读取每行的index字段）
2. 跳过已处理的索引
3. 只处理未完成的数据
4. 追加新结果到文件末尾

```bash
# 中断后继续（自动断点续传）
python api_crawler.py --config api_config.json

# 强制从头开始
python api_crawler.py --config api_config.json --no-resume
```

## 多进程说明

脚本会自动判断：
- < 10条：单进程
- 10-49条：6进程
- 50-199条：8进程
- ≥ 200条：8进程（不超过CPU核心数）
- 如果带思考的话尽可能的增加进程，但不超过CPU核心数

手动指定：

```bash
python api_crawler.py --workers 4
```

## 支持的API

| API | 配置文件 | 模型示例 |
|-----|---------|---------|
| 豆包 | doubao_config.json | doubao-pro-32k |
| 通义千问 | qwen_config.json | qwen-max |
| 智谱AI | zhipu_config.json | glm-4 |
| Kimi | kimi_config.json | moonshot-v1-8k |
| OpenAI | openai_config.json | gpt-4o |
| DeepSeek | deepseek_config.json | deepseek-chat |
| Gemini | gemini_config.json | gemini-pro |
| Claude | claude_config.json | claude-3-5-sonnet |
| Grok | grok_config.json | grok-beta |
| 腾讯混元 | hunyuan_config.json | hunyuan-lite |

## 参数说明

```bash
python api_crawler.py [选项]

选项:
  --config FILE    配置文件路径 (默认: api_config.json)
  --start N        起始索引 (默认: 0)
  --end N          结束索引 (默认: 全部)
  --workers N      进程数 (默认: 自动)
  --no-resume      不使用断点续传，从头开始
```

## 注意事项

1. **数据格式** - 数据文件每行必须是有效的JSON对象，包含 `query` 字段
2. **断点续传** - 默认启用，使用 --no-resume 可关闭
3. **备份文件** - 每次运行都会创建新备份，注意清理
4. **多进程限流** - 多进程模式无法使用request_delay，注意API限流
5. **内存占用** - 所有结果在内存中，超大数据集建议分批处理
6. **成本控制** - 先用 --end 参数测试少量数据

## 许可证

MIT License
