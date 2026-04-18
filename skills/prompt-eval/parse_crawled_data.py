#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用解析爬取结果脚本 - 从三方API爬取结果中提取模型输出

支持两种模式：
- 客观任务：提取预测结果（根据 config 中的 response_parse_rule）
- 主观任务：保留完整模型输出供评价使用

用法:
    python parse_crawled_data.py --input <爬取结果文件> --config <config.json> --output_dir <输出目录>
"""

import json
import re
import os
import sys
import argparse
import logging


def setup_logging(output_dir):
    """配置日志"""
    log_file = os.path.join(output_dir, "eval.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger(__name__)


def get_model_output(record):
    """
    从爬取记录中获取模型输出内容字符串。
    兼容新旧两种 api-crawler 格式。
    """
    if "api_response" in record:
        try:
            api_resp = record["api_response"]
            if "data" in api_resp:
                return api_resp["data"]["choices"][0]["message"]["content"]
            return api_resp["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            pass
    if "answer" in record:
        return record["answer"]
    return None


def get_model_source(record):
    """从爬取记录中获取模型来源名称"""
    if "param" in record and isinstance(record["param"], dict):
        if "model" in record["param"]:
            return record["param"]["model"]
    if "source" in record:
        return record["source"]
    return "unknown"


def tolerant_json_parse(content_str):
    """
    容错解析 JSON 字符串。
    处理: 中文冒号、markdown代码块包裹、前后多余文本等。
    """
    if not content_str:
        return None

    # 直接解析
    try:
        return json.loads(content_str)
    except json.JSONDecodeError:
        pass

    # 替换中文冒号
    fixed = content_str.replace("\uff1a", ":")
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        pass

    # 提取 JSON 对象
    json_match = re.search(r'\{.*\}', fixed, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

    # 去除 markdown 代码块标记
    try:
        cleaned = re.sub(r'```json\s*', '', fixed)
        cleaned = re.sub(r'```\s*$', '', cleaned)
        cleaned = cleaned.strip()
        json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
    except json.JSONDecodeError:
        pass

    return None


def extract_prediction(raw_output, parse_rule):
    """
    根据解析规则从模型原始输出中提取预测结果。

    parse_rule:
      type: full_text | json_field | regex
      field: JSON 字段路径（如 result.answer），仅 json_field 时使用
      pattern: 正则表达式，仅 regex 时使用
    """
    rule_type = parse_rule.get("type", "full_text")

    if rule_type == "full_text":
        return raw_output.strip() if raw_output else None

    elif rule_type == "json_field":
        parsed = tolerant_json_parse(raw_output)
        if parsed is None:
            return None
        field_path = parse_rule.get("field", "")
        # 支持点分路径，如 result.answer
        obj = parsed
        for key in field_path.split("."):
            if isinstance(obj, dict) and key in obj:
                obj = obj[key]
            else:
                return None
        return str(obj) if obj is not None else None

    elif rule_type == "regex":
        pattern = parse_rule.get("pattern", "")
        if not pattern or not raw_output:
            return None
        m = re.search(pattern, raw_output, re.DOTALL)
        return m.group(1) if m and m.lastindex else (m.group(0) if m else None)

    return raw_output


def load_original_data(data_path):
    """加载原始数据文件，返回 id -> record 的映射"""
    data_map = {}
    data_list = []
    with open(data_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                rid = record.get("id", f"row_{len(data_list)}")
                data_map[str(rid)] = record
                data_list.append(record)
            except json.JSONDecodeError:
                pass
    return data_map, data_list


def main():
    parser = argparse.ArgumentParser(description="通用解析爬取结果")
    parser.add_argument("--input", required=True, help="爬取结果文件路径")
    parser.add_argument("--config", required=True, help="config.json 路径")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--data", default=None, help="原始数据文件路径（可选，覆盖config中的路径）")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    logger = setup_logging(args.output_dir)
    logger.info("=" * 60)
    logger.info("开始解析爬取结果")
    logger.info(f"输入文件: {args.input}")
    logger.info(f"配置文件: {args.config}")

    # 读取配置
    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)

    task_type = config.get("task", {}).get("type", "subjective")
    logger.info(f"任务类型: {task_type}")

    # 读取爬取结果
    records = []
    line_errors = []
    with open(args.input, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                line_errors.append(f"第{line_num}行: {e}")

    logger.info(f"读取到 {len(records)} 条记录")
    if line_errors:
        logger.warning(f"有 {len(line_errors)} 行解析失败")

    model_source = get_model_source(records[0]) if records else "unknown"
    logger.info(f"数据来源: {model_source}")

    # 加载原始数据（用于主观任务保留原始字段）
    # 优先使用 --data 参数，其次 config 中的 raw_data / train_file / dev_file
    raw_data_path = args.data
    if not raw_data_path:
        data_config = config.get("data", {})
        raw_data_path = data_config.get("raw_data")
        if not raw_data_path:
            # 尝试合并 train_file 和 dev_file
            train_path = data_config.get("train_file")
            dev_path = data_config.get("dev_file")
            _paths = [p for p in [train_path, dev_path] if p and os.path.exists(p)]
            if _paths:
                raw_data_path = _paths  # 标记为列表，后续处理
    original_map = {}
    if raw_data_path:
        if isinstance(raw_data_path, list):
            for p in raw_data_path:
                m, _ = load_original_data(p)
                original_map.update(m)
        elif os.path.exists(raw_data_path):
            original_map, _ = load_original_data(raw_data_path)

    # 解析规则（客观任务）
    parse_rule = {}
    if task_type == "objective":
        parse_rule = config.get("evaluation", {}).get("objective", {}).get("response_parse_rule", {"type": "full_text"})

    # 解析每条记录
    output_items = []
    parse_errors = []

    for i, record in enumerate(records):
        raw_output = get_model_output(record)
        record_id = str(record.get("id", f"unknown_{i}"))

        if raw_output is None:
            parse_errors.append(f"第{i+1}条(id={record_id}): 无法提取模型输出")

        if task_type == "objective":
            # 客观任务：提取预测结果
            prediction = extract_prediction(raw_output, parse_rule) if raw_output else None
            if prediction is None and raw_output is not None:
                parse_errors.append(f"第{i+1}条(id={record_id}): 预测结果提取失败")

            item = {
                "id": record_id,
                "prediction": prediction,
                "raw_output": raw_output,
            }
        else:
            # 主观任务：保留完整输出 + 原始数据字段
            original = original_map.get(record_id, {})
            item = {
                "id": record_id,
                "model_output": raw_output,
            }
            # 展平原始数据字段到顶层，便于 data-preparer 直接引用
            for k, v in original.items():
                if k != "id" and k not in item:
                    item[k] = v
            item["original_data"] = original
            # 如果模型输出是 JSON，尝试解析后也保留
            if raw_output:
                parsed_output = tolerant_json_parse(raw_output)
                if parsed_output is not None:
                    item["parsed_output"] = parsed_output

        output_items.append(item)

        if (i + 1) % 10 == 0 or (i + 1) == len(records):
            logger.info(f"已解析 {i+1}/{len(records)} 条")

    if parse_errors:
        logger.warning(f"有 {len(parse_errors)} 条解析异常:")
        for err in parse_errors[:10]:
            logger.warning(f"  {err}")

    # 写入输出文件
    if task_type == "objective":
        output_file = os.path.join(args.output_dir, "parsed_predictions.json")
    else:
        output_file = os.path.join(args.output_dir, "eval_input.json")

    with open(output_file, "w", encoding="utf-8") as f:
        for item in output_items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    logger.info(f"输出文件: {output_file}")
    logger.info(f"共 {len(output_items)} 条，解析异常 {len(parse_errors)} 条")
    logger.info("=" * 60)

    print(f"\n解析完成:")
    print(f"  总记录数: {len(records)}")
    print(f"  成功: {len(output_items) - len(parse_errors)}")
    print(f"  异常: {len(parse_errors)}")
    print(f"  输出文件: {output_file}")


if __name__ == "__main__":
    main()
