# API Crawler v2.0 更新总结

## ✅ 已完成的改进

### 1. 自动备份功能
- ✅ 爬取前自动备份配置文件到输出目录
- ✅ 爬取前自动备份数据文件到输出目录
- ✅ 备份文件带时间戳：`config_backup_20260329_100000.json`

### 2. 统一输出格式
- ✅ 所有结果保存到 `crawled_results.json`（包含stats和results）
- ✅ 日志保存到 `crawled.log`（文件+控制台双输出）
- ✅ 不再生成单独的结果文件

### 3. 多进程支持
- ✅ 自动根据数据量判断进程数
- ✅ 支持手动指定进程数（--workers参数）
- ✅ 智能判断：<10条单进程，10-49条2进程，50-199条4进程，≥200条8进程

### 4. 扩充API模板
- ✅ Kimi (moonshot-v1-8k)
- ✅ OpenAI (gpt-4o)
- ✅ DeepSeek (deepseek-chat)
- ✅ Gemini (gemini-pro)
- ✅ Claude (claude-3-5-sonnet)
- ✅ Grok (grok-beta)
- ✅ 腾讯混元 (hunyuan-lite)
- ✅ 原有：豆包、通义千问、智谱AI

## 📁 新增文件

```
D:\claude\.skills\api-crawler\
├── api_crawler_v2.py              # v2.0核心脚本
├── run_crawler_v2.bat             # v2.0启动脚本
├── README_v2.md                   # v2.0文档
├── skill_v2.md                    # v2.0 Skill定义
└── examples/
    ├── kimi_config.json           # Kimi配置
    ├── openai_config.json         # OpenAI配置
    ├── deepseek_config.json       # DeepSeek配置
    ├── gemini_config.json         # Gemini配置
    ├── claude_config.json         # Claude配置
    ├── grok_config.json           # Grok配置
    └── hunyuan_config.json        # 腾讯混元配置
```

## 🚀 使用方法

### 基本用法
```bash
python api_crawler_v2.py --config api_config.json
```

### 测试模式
```bash
python api_crawler_v2.py --config api_config.json --end 5
```

### 指定进程数
```bash
python api_crawler_v2.py --config api_config.json --workers 4
```

### Windows快捷方式
```bash
run_crawler_v2.bat api_config.json 0 100 4
```

## 📊 输出示例

### crawled_results.json
```json
{
  "stats": {
    "model": "gpt-4o",
    "total": 100,
    "success": 98,
    "failed": 2,
    "process_count": 4
  },
  "results": [...]
}
```

### crawled.log
```
2026-03-29 10:00:00 [INFO] 开始爬取任务
2026-03-29 10:00:00 [INFO] 配置文件已备份
2026-03-29 10:00:00 [INFO] 数据文件已备份
2026-03-29 10:00:00 [INFO] 进程数: 4 (多进程)
2026-03-29 10:00:01 [INFO] [1/100] 成功
```

## 🆚 v1 vs v2 对比

| 特性 | v1 | v2 |
|-----|----|----|
| 输出格式 | 每条单独文件 | 统一JSON |
| 日志 | 控制台 | 文件+控制台 |
| 备份 | ❌ | ✅ 自动备份 |
| 多进程 | ❌ | ✅ 自动/手动 |
| API模板 | 3个 | 10个 |
| 进程控制 | - | 智能判断 |

## ⚠️ 注意事项

1. **多进程限流** - 多进程模式无法使用request_delay
2. **内存占用** - 所有结果在内存中，超大数据集建议分批
3. **备份清理** - 定期清理旧备份文件
4. **成本控制** - 先测试少量数据

## 📝 下一步

v2.0已完成所有需求，可以开始使用！

建议测试流程：
1. 选择API配置模板
2. 填入API密钥
3. 测试前5条数据
4. 确认无误后批量处理
