#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用解析评价结果脚本 - 从评价模型的API响应中解析评价结果

动态识别评价维度（不预设维度名称），验证得分+理由结构。
仅用于主观任务路径。

用法:
    python parse_eval_results.py --crawled <评价爬取结果文件> --eval_input <eval_input.json> --output_dir <输出目录>
"""

import json
import re
import os
import sys
import csv
import argparse
import logging
from collections import Counter


def setup_logging(output_dir):
    """配置日志（追加模式）"""
    log_file = os.path.join(output_dir, "eval.log")
    logger = logging.getLogger("parse_eval_results")
    logger.setLevel(logging.INFO)

    fh = logging.FileHandler(log_file, encoding="utf-8", mode="a")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(ch)

    return logger


def get_eval_content(record):
    """从评价爬取记录中获取评价结果内容字符串"""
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


def tolerant_json_parse(content_str):
    """容错解析 JSON 字符串"""
    if not content_str:
        return None

    try:
        return json.loads(content_str)
    except json.JSONDecodeError:
        pass

    fixed = content_str.replace("\uff1a", ":")
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        pass

    json_match = re.search(r'\{.*\}', fixed, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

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


def discover_dimensions(eval_result):
    """
    从一条评价结果中动态发现评价维度。
    支持两种格式：
    1. 嵌套格式: {"维度A": {"得分": x, "理由": "..."}}
    2. 扁平格式: {"维度A评分": x, "维度A评价理由": "..."} 或 {"维度A评分": x, "维度A评分理由": "..."}
    返回: (dims, format_type)
      - dims: 维度名称列表
      - format_type: "nested" 或 "flat"
    """
    if not isinstance(eval_result, dict):
        return [], None

    # 尝试嵌套格式
    nested_dims = []
    for key, val in eval_result.items():
        if isinstance(val, dict) and "得分" in val:
            nested_dims.append(key)
    if nested_dims:
        return nested_dims, "nested"

    # 尝试扁平格式: 查找 "XXX评分" 模式的键
    flat_dims = []
    keys = list(eval_result.keys())
    for key in keys:
        if key.endswith("评分") and not key.endswith("评价理由") and not key.endswith("评分理由"):
            dim_name = key[:-2]  # 去掉"评分"
            # 检查是否有对应的理由字段
            reason_key = None
            for suffix in ["评价理由", "评分理由"]:
                candidate = dim_name + suffix
                if candidate in eval_result:
                    reason_key = candidate
                    break
            flat_dims.append((dim_name, key, reason_key))
    if flat_dims:
        return flat_dims, "flat"

    return [], None


def normalize_score(score_val):
    """将得分值统一为数字，解析失败返回 -1"""
    if isinstance(score_val, (int, float)):
        return int(score_val)
    if isinstance(score_val, str):
        try:
            return int(re.search(r'-?\d+', score_val).group())
        except (AttributeError, ValueError):
            pass
    return -1


def validate_and_fix(eval_result, dimensions):
    """验证评价结果格式，尝试修复得分类型"""
    if not isinstance(eval_result, dict):
        return False, None
    fixed = {}
    for dim in dimensions:
        val = eval_result.get(dim)
        if isinstance(val, dict) and "得分" in val:
            fixed[dim] = {
                "得分": normalize_score(val["得分"]),
                "理由": val.get("理由", ""),
            }
        else:
            return False, None
    return True, fixed


def main():
    parser = argparse.ArgumentParser(description="通用解析评价结果")
    parser.add_argument("--crawled", required=True, help="评价爬取结果文件路径")
    parser.add_argument("--eval_input", required=True, help="待评价数据文件路径")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    logger = setup_logging(args.output_dir)
    logger.info("=" * 60)
    logger.info("开始解析评价结果")

    # 读取 eval_input
    eval_input_list = []
    with open(args.eval_input, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    eval_input_list.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    logger.info(f"读取到 {len(eval_input_list)} 条待评价数据")

    # 读取评价爬取结果
    crawled_records = []
    with open(args.crawled, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    crawled_records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    logger.info(f"读取到 {len(crawled_records)} 条评价爬取结果")

    if len(crawled_records) != len(eval_input_list):
        logger.warning(f"数量不匹配: 待评价 {len(eval_input_list)}, 爬取结果 {len(crawled_records)}")

    # 发现维度（从前几条成功解析的结果中识别）
    dimensions = None
    format_type = None
    for record in crawled_records[:20]:
        content = get_eval_content(record)
        parsed = tolerant_json_parse(content)
        if parsed:
            dims, fmt = discover_dimensions(parsed)
            if dims:
                dimensions = dims
                format_type = fmt
                break

    if dimensions is None:
        logger.error("无法从评价结果中识别评价维度")
        sys.exit(1)

    if format_type == "flat":
        dim_display = [d[0] for d in dimensions]
        logger.info(f"识别到评价维度(扁平格式): {dim_display}")
    else:
        logger.info(f"识别到评价维度(嵌套格式): {dimensions}")

    # 统一维度名称列表（用于输出）
    if format_type == "flat":
        dim_names = [d[0] for d in dimensions]  # 维度显示名
    else:
        dim_names = dimensions

    # 解析所有结果
    eval_results = []
    parse_errors = []
    format_errors = []

    for i, record in enumerate(crawled_records):
        original = eval_input_list[i] if i < len(eval_input_list) else {"id": record.get("id", f"unknown_{i}")}

        content = get_eval_content(record)
        parsed = tolerant_json_parse(content)

        if parsed is None:
            parse_errors.append(f"第{i+1}条(id={record.get('id', '')}): JSON解析失败")
            eval_parsed = {dim: {"得分": -1, "理由": "[解析失败]"} for dim in dim_names}
        else:
            if format_type == "flat":
                # 扁平格式转嵌套
                eval_parsed = {}
                all_ok = True
                for dim_name, score_key, reason_key in dimensions:
                    score_val = parsed.get(score_key)
                    reason_val = parsed.get(reason_key, "") if reason_key else ""
                    if score_val is not None:
                        eval_parsed[dim_name] = {
                            "得分": normalize_score(score_val),
                            "理由": reason_val,
                        }
                    else:
                        all_ok = False
                if not all_ok:
                    format_errors.append(f"第{i+1}条(id={record.get('id', '')}): 部分维度缺失")
                    for dim_name, _, _ in dimensions:
                        if dim_name not in eval_parsed:
                            eval_parsed[dim_name] = {"得分": -1, "理由": "[格式错误]"}
            else:
                # 嵌套格式
                is_valid, fixed = validate_and_fix(parsed, dimensions)
                if is_valid:
                    eval_parsed = fixed
                else:
                    format_errors.append(f"第{i+1}条(id={record.get('id', '')}): 格式不符合预期")
                    eval_parsed = {dim: {"得分": -1, "理由": "[格式错误]"} for dim in dim_names}

        eval_item = dict(original)
        eval_item["评价结果"] = eval_parsed
        eval_results.append(eval_item)

        if (i + 1) % 10 == 0 or (i + 1) == len(crawled_records):
            logger.info(f"已解析 {i+1}/{len(crawled_records)} 条")

    if parse_errors:
        logger.warning(f"{len(parse_errors)} 条解析失败")
    if format_errors:
        logger.warning(f"{len(format_errors)} 条格式异常")

    # 写入 eval_results.json
    output_file = os.path.join(args.output_dir, "eval_results.json")
    with open(output_file, "w", encoding="utf-8") as f:
        for item in eval_results:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    logger.info(f"评价结果: {output_file}")

    # 写入 eval_scores.csv
    scores_path = os.path.join(args.output_dir, "eval_scores.csv")
    with open(scores_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id"] + dim_names)
        for item in eval_results:
            row = [item.get("id", "")]
            for dim in dim_names:
                score = item.get("评价结果", {}).get(dim, {}).get("得分", "")
                row.append(score)
            writer.writerow(row)
    logger.info(f"评价得分CSV: {scores_path}")

    # 评分分布统计
    dist_lines = ["=" * 60, "各维度评价评分分布", "=" * 60, ""]
    for dim in dim_names:
        all_scores = []
        for item in eval_results:
            s = item.get("评价结果", {}).get(dim, {}).get("得分")
            if s is not None:
                all_scores.append(s)
        valid = [s for s in all_scores if s >= 0]
        invalid = len(all_scores) - len(valid)
        counter = Counter(valid)
        valid_total = len(valid)
        max_score = max(valid) if valid else 0

        dist_lines.append(f"--- {dim} (0-{max_score}分) ---")
        for s in range(max_score, -1, -1):
            cnt = counter.get(s, 0)
            pct = (cnt / valid_total * 100) if valid_total > 0 else 0
            dist_lines.append(f"  {s}分: {cnt:>4} ({pct:>6.2f}%)")
        if invalid > 0:
            dist_lines.append(f"  解析失败: {invalid:>4}")
        avg = sum(valid) / valid_total if valid_total > 0 else 0
        dist_lines.append(f"  平均分: {avg:.2f} / {max_score:.2f}")
        dist_lines.append("")

    dist_content = "\n".join(dist_lines)
    dist_path = os.path.join(args.output_dir, "eval_score_distribution.txt")
    with open(dist_path, "w", encoding="utf-8") as f:
        f.write(dist_content)
    print(dist_content)
    logger.info(f"评分分布: {dist_path}")
    logger.info("=" * 60)

    print(f"\n解析完成: 总{len(eval_results)}条, 解析失败{len(parse_errors)}, 格式异常{len(format_errors)}")


if __name__ == "__main__":
    main()
