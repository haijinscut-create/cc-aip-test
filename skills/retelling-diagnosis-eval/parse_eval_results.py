#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
解析三方API评价结果爬取文件，结合 eval_input.json 生成最终评价结果 eval_results.json

用法:
    python parse_eval_results.py --crawled <评价爬取结果文件> --eval_input <待评价数据文件> --output_dir <输出目录>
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

    # 文件处理器（追加模式）
    fh = logging.FileHandler(log_file, encoding="utf-8", mode="a")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)

    # 控制台处理器
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(ch)

    return logger


def get_eval_content(record):
    """
    从评价爬取记录中获取评价结果内容字符串。
    兼容新旧两种 api-crawler 格式。
    """
    # 尝试新版格式
    if "api_response" in record:
        try:
            api_resp = record["api_response"]
            if "data" in api_resp:
                return api_resp["data"]["choices"][0]["message"]["content"]
            return api_resp["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            pass

    # 尝试旧版格式
    if "answer" in record:
        return record["answer"]

    return None


def parse_eval_json(content_str):
    """
    解析评价结果JSON字符串，支持容错处理。
    """
    if not content_str:
        return None

    # 尝试直接解析
    try:
        result = json.loads(content_str)
        return result
    except json.JSONDecodeError:
        pass

    # 容错: 替换中文冒号
    fixed = content_str.replace("：", ":")
    try:
        result = json.loads(fixed)
        return result
    except json.JSONDecodeError:
        pass

    # 容错: 提取JSON部分
    json_match = re.search(r'\{.*\}', fixed, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group())
            return result
        except json.JSONDecodeError:
            pass

    # 容错: 去除 markdown 代码块标记
    try:
        cleaned = re.sub(r'```json\s*', '', fixed)
        cleaned = re.sub(r'```\s*$', '', cleaned)
        cleaned = cleaned.strip()
        json_match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            return result
    except json.JSONDecodeError:
        pass

    return None


def validate_eval_result(eval_result):
    """
    验证评价结果格式是否正确，尝试修复常见问题。
    返回 (是否有效, 修复后的结果)
    """
    if not isinstance(eval_result, dict):
        return False, None

    required_keys = ["要点信息诊断评分", "语法错误诊断评分", "发音错误诊断评分", "要点等级评分"]
    result = {}

    for key in required_keys:
        if key in eval_result:
            val = eval_result[key]
            if isinstance(val, dict) and "得分" in val:
                # 确保得分是数字
                score = val["得分"]
                if isinstance(score, str):
                    try:
                        score = int(re.search(r'\d+', score).group())
                    except (AttributeError, ValueError):
                        score = 0
                result[key] = {
                    "得分": score,
                    "理由": val.get("理由", ""),
                }
            else:
                return False, None
        else:
            return False, None

    return True, result


def main():
    parser = argparse.ArgumentParser(description="解析三方API评价结果爬取文件")
    parser.add_argument("--crawled", required=True, help="评价爬取结果文件路径")
    parser.add_argument("--eval_input", required=True, help="待评价数据文件路径 (eval_input.json)")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    # 配置日志
    logger = setup_logging(args.output_dir)
    logger.info("=" * 60)
    logger.info("开始解析评价结果")
    logger.info(f"评价爬取结果: {args.crawled}")
    logger.info(f"待评价数据: {args.eval_input}")

    # 读取 eval_input.json (建立 id+要点索引 -> 原始数据的映射)
    eval_input_map = {}
    eval_input_list = []
    with open(args.eval_input, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            eval_input_list.append(item)
            key = f"{item['id']}_{item.get('当前要点索引', '')}"
            eval_input_map[key] = item

    logger.info(f"读取到 {len(eval_input_list)} 条待评价数据")

    # 读取评价爬取结果
    crawled_records = []
    with open(args.crawled, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                crawled_records.append(record)
            except json.JSONDecodeError:
                pass

    logger.info(f"读取到 {len(crawled_records)} 条评价爬取结果")

    # 检查数量是否匹配
    if len(crawled_records) != len(eval_input_list):
        logger.warning(
            f"数据数量不匹配: 待评价 {len(eval_input_list)} 条, 爬取结果 {len(crawled_records)} 条"
        )

    # 解析评价结果
    eval_results = []
    parse_errors = []
    format_errors = []

    for i, record in enumerate(crawled_records):
        # 获取对应的原始输入数据
        if i < len(eval_input_list):
            original = eval_input_list[i]
        else:
            record_id = record.get("id", "")
            original = None
            for item in eval_input_list:
                if item["id"] == record_id:
                    original = item
                    break
            if original is None:
                original = {
                    "id": record.get("id", f"unknown_{i}"),
                    "当前要点索引": None,
                    "当前要点内容": None,
                    "当前要点的学生回答": None,
                    "AI诊断结果": None,
                }

        # 诊断结果解析失败的记录直接短路，给 score=0
        if original.get("diag_parse_failed"):
            eval_parsed = {
                "要点信息诊断评分": {"得分": 0, "理由": "AI诊断结果输出格式不符合要求，无法解析为有效JSON"},
                "语法错误诊断评分": {"得分": 0, "理由": "AI诊断结果输出格式不符合要求，无法解析为有效JSON"},
                "发音错误诊断评分": {"得分": 0, "理由": "AI诊断结果输出格式不符合要求，无法解析为有效JSON"},
                "要点等级评分":     {"得分": 0, "理由": "AI诊断结果输出格式不符合要求，无法解析为有效JSON"},
            }
        else:
            # 获取评价内容
            eval_content = get_eval_content(record)
            eval_parsed = parse_eval_json(eval_content)

            if eval_parsed is None:
                parse_errors.append(
                    f"第{i+1}条(id={record.get('id', 'unknown')}): 评价结果JSON解析失败"
                )
                eval_parsed = {
                    "要点信息诊断评分": {"得分": -1, "理由": "[解析失败]"},
                    "语法错误诊断评分": {"得分": -1, "理由": "[解析失败]"},
                    "发音错误诊断评分": {"得分": -1, "理由": "[解析失败]"},
                    "要点等级评分":     {"得分": -1, "理由": "[解析失败]"},
                }
            else:
                # 验证并修复格式
                is_valid, fixed = validate_eval_result(eval_parsed)
                if is_valid:
                    eval_parsed = fixed
                else:
                    format_errors.append(
                        f"第{i+1}条(id={record.get('id', 'unknown')}): 评价结果格式不符合预期"
                    )
                    eval_parsed = {
                        "要点信息诊断评分": {"得分": -1, "理由": "[格式错误]"},
                        "语法错误诊断评分": {"得分": -1, "理由": "[格式错误]"},
                        "发音错误诊断评分": {"得分": -1, "理由": "[格式错误]"},
                        "要点等级评分":     {"得分": -1, "理由": "[格式错误]"},
                    }

        # 构建最终评价结果
        eval_item = {
            "id": original["id"],
            "当前要点索引": original.get("当前要点索引"),
            "当前要点内容": original.get("当前要点内容"),
            "当前要点的学生回答": original.get("当前要点的学生回答"),
            "AI诊断结果": original.get("AI诊断结果"),
            "评价结果": eval_parsed,
        }
        eval_results.append(eval_item)

        # 进度记录
        if (i + 1) % 10 == 0 or (i + 1) == len(crawled_records):
            logger.info(f"已解析 {i+1}/{len(crawled_records)} 条")

    # 统计
    if parse_errors:
        logger.warning(f"有 {len(parse_errors)} 条评价结果解析失败:")
        for err in parse_errors[:10]:
            logger.warning(f"  {err}")

    if format_errors:
        logger.warning(f"有 {len(format_errors)} 条评价结果格式异常:")
        for err in format_errors[:10]:
            logger.warning(f"  {err}")

    # 写入输出文件
    output_file = os.path.join(args.output_dir, "eval_results.json")
    with open(output_file, "w", encoding="utf-8") as f:
        for item in eval_results:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    logger.info(f"成功生成评价结果文件: {output_file}")
    logger.info(f"共 {len(eval_results)} 条评价结果")

    # 写入 eval_scores.csv：每个样本各维度的评价得分
    scores_path = os.path.join(args.output_dir, "eval_scores.csv")
    dim_names = ["要点信息诊断评分", "语法错误诊断评分", "发音错误诊断评分", "要点等级评分"]
    with open(scores_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id"] + dim_names)
        for item in eval_results:
            row = [item["id"]]
            for dim in dim_names:
                dim_result = item.get("评价结果", {}).get(dim, {})
                score = dim_result.get("得分") if isinstance(dim_result, dict) else None
                row.append(score)
            writer.writerow(row)

    logger.info(f"评价得分CSV已保存: {scores_path}")

    # 统计并输出各维度评分分布
    dim_config = [
        ("要点信息诊断评分", 3),
        ("语法错误诊断评分", 2),
        ("发音错误诊断评分", 2),
        ("要点等级评分", 1),
    ]
    dist_lines = []
    dist_lines.append("=" * 60)
    dist_lines.append("各维度评价评分分布")
    dist_lines.append("=" * 60)
    dist_lines.append("")
    for dim, max_score in dim_config:
        all_scores = []
        for item in eval_results:
            dim_result = item.get("评价结果", {}).get(dim, {})
            score = dim_result.get("得分") if isinstance(dim_result, dict) else None
            if score is not None:
                all_scores.append(score)
        valid = [s for s in all_scores if s >= 0]
        invalid = len(all_scores) - len(valid)
        counter = Counter(valid)
        valid_total = len(valid)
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

    # 保存到文件
    dist_path = os.path.join(args.output_dir, "eval_score_distribution.txt")
    with open(dist_path, "w", encoding="utf-8") as f:
        f.write(dist_content)

    # 打印到控制台
    print(dist_content)
    logger.info(f"评分分布报告已保存: {dist_path}")
    logger.info("=" * 60)

    # 输出统计摘要
    total = len(eval_results)
    failed = len(parse_errors) + len(format_errors)
    print(f"\n解析完成:")
    print(f"  总记录数: {total}")
    print(f"  成功解析: {total - failed}")
    print(f"  解析失败: {len(parse_errors)}")
    print(f"  格式异常: {len(format_errors)}")
    print(f"  输出文件: {output_file}")
    print(f"  评价得分CSV: {scores_path}")


if __name__ == "__main__":
    main()
