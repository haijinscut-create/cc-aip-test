#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
解析三方API诊断结果爬取文件，生成待评价数据文件 eval_input.json

用法:
    python parse_crawled_data.py --input <爬取结果文件> --output_dir <输出目录>
"""

import json
import re
import os
import sys
import argparse
import logging
from datetime import datetime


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


def parse_answer_content(raw_content):
    """
    从爬取结果中提取AI诊断结果内容字符串。
    支持两种格式:
    1. 新版 api-crawler: api_response.choices[0].message.content
    2. 旧版 api-crawler: answer 字段
    """
    if isinstance(raw_content, dict):
        # 新版格式: api_response 结构 (可能有 data 层)
        try:
            if "data" in raw_content:
                return raw_content["data"]["choices"][0]["message"]["content"]
            return raw_content["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return None
    elif isinstance(raw_content, str):
        return raw_content
    return None


def parse_diagnosis_json(content_str):
    """
    解析AI诊断结果JSON字符串，支持容错处理。
    处理: 中文冒号、缺少引号、格式不规范等问题。
    """
    if not content_str:
        return None

    # 尝试直接解析
    try:
        result = json.loads(content_str)
        return result
    except json.JSONDecodeError:
        pass

    # 容错: 替换中文冒号为英文冒号
    fixed = content_str.replace("：", ":")
    try:
        result = json.loads(fixed)
        return result
    except json.JSONDecodeError:
        pass

    # 容错: 提取JSON部分 (可能有前后多余文本)
    json_match = re.search(r'\{.*\}', fixed, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group())
            return result
        except json.JSONDecodeError:
            pass

    # 容错: 尝试修复常见问题
    try:
        # 去除可能的 markdown 代码块标记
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


def extract_point_info_from_query(query):
    """
    从 query 字段中解析出要点内容、学生回答等信息。
    基于 prompt_template.md 格式。
    """
    result = {
        "当前要点索引": None,
        "当前要点内容": None,
        "当前要点的学生回答": None,
        "全部要点": None,
        "学生回答识别结果": None,
    }

    if not query:
        return result

    # 提取全部要点 (在 "- **全部要点**: " 后面)
    points_match = re.search(r'- \*\*全部要点\*\*:\s*(.+?)(?:\n- \*\*学生回答识别结果\*\*:)', query, re.DOTALL)
    if points_match:
        result["全部要点"] = points_match.group(1).strip()

    # 提取学生回答识别结果 (在 "- **学生回答识别结果**: " 后面)
    student_answer_match = re.search(r'- \*\*学生回答识别结果\*\*:\s*(.+?)(?:\n- \*\*当前要点索引\*\*:)', query, re.DOTALL)
    if student_answer_match:
        result["学生回答识别结果"] = student_answer_match.group(1).strip()

    # 提取当前要点索引 (在 "- **当前要点索引**: " 后面)
    point_index_match = re.search(r'- \*\*当前要点索引\*\*:\s*(\d+)', query)
    if point_index_match:
        result["当前要点索引"] = int(point_index_match.group(1))

    # 提取当前要点内容 (在 "- **当前要点内容**: " 后面)
    point_content_match = re.search(r'- \*\*当前要点内容\*\*:\s*(.+?)(?:\n- \*\*当前要点的学生回答\*\*:)', query, re.DOTALL)
    if point_content_match:
        result["当前要点内容"] = point_content_match.group(1).strip()

    # 提取当前要点的学生回答 (在 "- **当前要点的学生回答**: " 后面)
    student_reply_match = re.search(r'- \*\*当前要点的学生回答\*\*:\s*(.+?)(?:\n##|\n$)', query, re.DOTALL)
    if student_reply_match:
        result["当前要点的学生回答"] = student_reply_match.group(1).strip()

    return result


def parse_grade(grade_str):
    """
    解析要点等级字符串为数字。
    支持: "4分", "4", "0分" 等格式。
    """
    if grade_str is None:
        return None
    grade_str = str(grade_str).strip()
    # 提取数字部分
    num_match = re.search(r'(\d+)', grade_str)
    if num_match:
        return int(num_match.group(1))
    return None


def get_answer_content(record):
    """
    从爬取记录中获取AI诊断结果内容字符串。
    兼容新旧两种 api-crawler 格式。
    """
    # 尝试新版格式
    if "api_response" in record:
        content = parse_answer_content(record["api_response"])
        if content:
            return content

    # 尝试旧版格式
    if "answer" in record:
        return record["answer"]

    return None


def get_model_source(record):
    """
    从爬取记录中获取模型来源。
    兼容新旧两种 api-crawler 格式。
    """
    # 尝试新版格式
    if "param" in record and isinstance(record["param"], dict):
        if "model" in record["param"]:
            return record["param"]["model"]

    # 尝试旧版格式
    if "source" in record:
        return record["source"]

    return "unknown"


def main():
    parser = argparse.ArgumentParser(description="解析三方API诊断结果爬取文件")
    parser.add_argument("--input", required=True, help="爬取结果文件路径")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    # 创建输出目录
    os.makedirs(args.output_dir, exist_ok=True)

    # 配置日志
    logger = setup_logging(args.output_dir)
    logger.info("=" * 60)
    logger.info("开始解析诊断结果爬取文件")
    logger.info(f"输入文件: {args.input}")
    logger.info(f"输出目录: {args.output_dir}")

    # 读取爬取结果
    records = []
    parse_errors = []
    with open(args.input, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                records.append(record)
            except json.JSONDecodeError as e:
                parse_errors.append(f"第{line_num}行JSON解析失败: {e}")

    logger.info(f"读取到 {len(records)} 条记录")
    if parse_errors:
        logger.warning(f"有 {len(parse_errors)} 条记录JSON解析失败")
        for err in parse_errors[:5]:
            logger.warning(f"  {err}")

    # 获取模型来源
    model_source = get_model_source(records[0]) if records else "unknown"
    logger.info(f"数据来源: {model_source}")

    # 解析每条记录
    eval_inputs = []
    diagnosis_parse_errors = []

    for i, record in enumerate(records):
        # 获取AI诊断结果
        answer_content = get_answer_content(record)
        diagnosis = parse_diagnosis_json(answer_content)

        if diagnosis is None:
            diagnosis_parse_errors.append(
                f"第{i+1}条(id={record.get('id', 'unknown')}): 诊断结果JSON解析失败"
            )
            diagnosis = {
                "要点信息诊断": "[解析失败]",
                "语法错误诊断": ["[解析失败]"],
                "发音错误诊断": "[解析失败]",
                "要点等级": "[解析失败]",
            }
            diag_parse_failed = True
        else:
            diag_parse_failed = False

        # 从query中提取信息
        query = record.get("query", "")
        point_info = extract_point_info_from_query(query)

        # 构建评价输入数据
        eval_item = {
            "id": record.get("id", f"unknown_{i}"),
            "当前要点索引": point_info["当前要点索引"],
            "当前要点内容": point_info["当前要点内容"],
            "当前要点的学生回答": point_info["当前要点的学生回答"],
            "AI诊断结果": diagnosis,
            "全部要点": point_info["全部要点"],
            "学生回答识别结果": point_info["学生回答识别结果"],
        }
        if diag_parse_failed:
            eval_item["diag_parse_failed"] = True
        eval_inputs.append(eval_item)

        # 进度记录
        if (i + 1) % 10 == 0 or (i + 1) == len(records):
            logger.info(f"已解析 {i+1}/{len(records)} 条")

    # 统计解析失败
    if diagnosis_parse_errors:
        logger.warning(f"有 {len(diagnosis_parse_errors)} 条诊断结果解析失败:")
        for err in diagnosis_parse_errors[:10]:
            logger.warning(f"  {err}")

    # 写入输出文件
    output_file = os.path.join(args.output_dir, "eval_input.json")
    with open(output_file, "w", encoding="utf-8") as f:
        for item in eval_inputs:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    logger.info(f"成功生成评价输入文件: {output_file}")
    logger.info(f"共 {len(eval_inputs)} 条待评价数据")
    logger.info("=" * 60)

    # 输出统计摘要
    print(f"\n解析完成:")
    print(f"  总记录数: {len(records)}")
    print(f"  成功解析: {len(eval_inputs) - len(diagnosis_parse_errors)}")
    print(f"  解析失败: {len(diagnosis_parse_errors)}")
    print(f"  输出文件: {output_file}")


if __name__ == "__main__":
    main()
