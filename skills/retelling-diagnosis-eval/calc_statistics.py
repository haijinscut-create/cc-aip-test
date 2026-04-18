#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统计四维度评分分布及混淆矩阵，生成效果统计报告 statistics_report.txt

用法:
    python calc_statistics.py --input <eval_results.json> --output_dir <输出目录> [--source <模型来源>]
"""

import json
import os
import re
import sys
import argparse
from collections import Counter, defaultdict


# ─── 解析辅助函数 ────────────────────────────────────────────────────────────

def parse_ai_diagnosis(record):
    """从 eval_results 记录中提取 AI诊断结果 dict（兼容 dict 和 JSON 字符串两种存储格式）"""
    diag = record.get("AI诊断结果")
    if isinstance(diag, dict):
        return diag
    if isinstance(diag, str):
        try:
            return json.loads(diag)
        except (json.JSONDecodeError, TypeError):
            pass
    return {}


def parse_ai_grade(diag: dict):
    """从 AI诊断结果 中提取要点等级整数（0-4），解析失败返回 None"""
    grade_str = str(diag.get("要点等级", ""))
    if not grade_str or "[" in grade_str:
        return None
    m = re.search(r"\d+", grade_str)
    return int(m.group()) if m else None


def count_ai_grammar_errors(diag: dict):
    """返回 AI诊断的语法错误条数（列表长度）；空列表或"无错误"描述返回 0"""
    errors = diag.get("语法错误诊断", [])
    if isinstance(errors, list):
        no_error_keywords = ["无语法错误", "没有语法错误", "语法结构准确",
                             "语法正确", "无错误", "暂无语法"]
        real = [
            e for e in errors
            if isinstance(e, str)
            and "[" not in e                                     # 过滤 [解析失败]
            and not any(kw in e for kw in no_error_keywords)    # 过滤"无错误"描述
        ]
        return len(real)
    return 0


def ai_has_pronunciation_error(diag: dict):
    """
    判断 AI 是否报告了发音错误。
    返回 True（有错误）/ False（无错误）/ None（无法判断）
    """
    text = str(diag.get("发音错误诊断", ""))
    if not text or "[" in text:
        return None
    uncertain_keywords = ["无法判断", "无法确定", "不确定"]
    for kw in uncertain_keywords:
        if kw in text:
            return None
    no_error_keywords = ["整体发音准确", "未发现发音错误", "无发音错误",
                         "发音正确", "未检测到", "无明显发音"]
    for kw in no_error_keywords:
        if kw in text:
            return False
    return True


def classify_info_diagnosis(diag: dict):
    """
    判断 AI 要点信息诊断是否发现了问题。
    返回 "有问题"（AI发现遗漏/错误）/ "无问题"（AI认为信息完整）/ "未知"（无法判断）
    """
    text = str(diag.get("要点信息诊断", ""))
    if not text or "[" in text:
        return "未知"
    problem_keywords = ["遗漏", "未提及", "缺少", "缺失", "不准确",
                        "错误", "偏差", "不相关", "无法判断"]
    for kw in problem_keywords:
        if kw in text:
            return "有问题"
    return "无问题"


# ─── 格式化工具 ───────────────────────────────────────────────────────────────

def fmt_row(cells, widths):
    return "  " + "  ".join(str(c).rjust(w) for c, w in zip(cells, widths))


def build_matrix_lines(row_labels, col_labels, matrix, row_title="", totals=True):
    """通用矩阵格式化，返回字符串列表"""
    # 计算列宽
    col_w = [max(len(str(cl)), 4) for cl in col_labels]
    row_label_w = max(len(str(rl)) for rl in row_labels + [row_title])

    # 增加"总计"和"准确率"列（若 col_labels 只有 0/1 两列则加准确率）
    show_accuracy = (list(col_labels) == [0, 1])
    extra_cols = ["总计", "准确率"] if show_accuracy else ["总计"]
    extra_w = [4, 6] if show_accuracy else [4]

    all_col_labels = list(col_labels) + extra_cols
    all_col_w = col_w + extra_w

    lines = []
    # 表头
    header_cells = [row_title] + all_col_labels
    header_widths = [row_label_w] + all_col_w
    lines.append(fmt_row(header_cells, header_widths))
    lines.append("  " + "-" * (sum(header_widths) + 2 * len(header_widths)))

    row_totals = []
    for rl in row_labels:
        row = [matrix[rl].get(cl, 0) for cl in col_labels]
        total = sum(row)
        row_totals.append(total)
        extra_vals = [total]
        if show_accuracy:
            correct = matrix[rl].get(1, 0)
            acc = f"{correct/total*100:.0f}%" if total > 0 else "-"
            extra_vals.append(acc)
        cells = [str(rl) + ("分" if isinstance(rl, int) else "")] + row + extra_vals
        lines.append(fmt_row(cells, header_widths))

    if totals:
        lines.append("  " + "-" * (sum(header_widths) + 2 * len(header_widths)))
        col_totals = [sum(matrix[rl].get(cl, 0) for rl in row_labels) for cl in col_labels]
        grand_total = sum(col_totals)
        extra_vals = [grand_total]
        if show_accuracy:
            correct_total = sum(matrix[rl].get(1, 0) for rl in row_labels)
            acc = f"{correct_total/grand_total*100:.0f}%" if grand_total > 0 else "-"
            extra_vals.append(acc)
        cells = ["总计"] + col_totals + extra_vals
        lines.append(fmt_row(cells, header_widths))

    return lines


def main():
    parser = argparse.ArgumentParser(description="统计四维度评分分布及混淆矩阵")
    parser.add_argument("--input",      required=True, help="评价结果文件路径 (eval_results.json)")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--source",     default="unknown", help="数据来源/模型名称")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # 读取评价结果
    records = []
    with open(args.input, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                pass

    total = len(records)
    if total == 0:
        print("没有有效的评价结果数据")
        return

    # ─── 维度配置 ──────────────────────────────────────────────────────────────
    dimensions = [
        ("要点信息诊断", 3, "要点信息诊断评分"),
        ("语法错误诊断", 2, "语法错误诊断评分"),
        ("发音错误诊断", 2, "发音错误诊断评分"),
        ("要点等级",     1, "要点等级评分"),
    ]

    # ─── 收集各维度得分 ────────────────────────────────────────────────────────
    dim_scores = {}
    for dim_name, max_score, key_name in dimensions:
        scores = []
        for record in records:
            eval_result = record.get("评价结果", {})
            dim_eval = eval_result.get(key_name, {})
            score = dim_eval.get("得分", -1)
            if isinstance(score, str):
                try:
                    score = int(re.search(r"-?\d+", score).group())
                except (AttributeError, ValueError):
                    score = -1
            scores.append(score)
        dim_scores[dim_name] = {"scores": scores, "max_score": max_score}

    # ─── 收集混淆矩阵数据 ──────────────────────────────────────────────────────
    # 1. 要点信息诊断：AI是否发现问题(有/无/未知) × 评价得分(0/1/2/3)
    info_matrix    = defaultdict(lambda: defaultdict(int))
    # 2. 要点等级：AI预测等级(0-4) × 评价得分(0/1)
    grade_matrix   = defaultdict(lambda: defaultdict(int))
    # 3. 语法错误：AI报告错误数(0/1/2+) × 评价得分(0/1/2)
    grammar_matrix = defaultdict(lambda: defaultdict(int))
    # 4. 发音错误：AI是否报告错误(有/无/未知) × 评价得分(0/1/2)
    pron_matrix    = defaultdict(lambda: defaultdict(int))

    for record in records:
        eval_result = record.get("评价结果", {})
        diag = parse_ai_diagnosis(record)

        # 要点信息诊断
        info_label = classify_info_diagnosis(diag)
        info_score = eval_result.get("要点信息诊断评分", {}).get("得分", -1)
        if info_score >= 0:
            info_matrix[info_label][info_score] += 1

        # 要点等级
        ai_grade = parse_ai_grade(diag)
        grade_score = eval_result.get("要点等级评分", {}).get("得分", -1)
        if ai_grade is not None and grade_score >= 0:
            grade_matrix[ai_grade][grade_score] += 1

        # 语法错误
        err_count = count_ai_grammar_errors(diag)
        err_bucket = err_count if err_count <= 1 else "2+"
        grammar_score = eval_result.get("语法错误诊断评分", {}).get("得分", -1)
        if grammar_score >= 0:
            grammar_matrix[err_bucket][grammar_score] += 1

        # 发音错误
        has_pron = ai_has_pronunciation_error(diag)
        pron_label = "有错误" if has_pron else ("无错误" if has_pron is False else "未知")
        pron_score = eval_result.get("发音错误诊断评分", {}).get("得分", -1)
        if pron_score >= 0:
            pron_matrix[pron_label][pron_score] += 1

    # ─── 生成报告 ──────────────────────────────────────────────────────────────
    lines = []
    lines.append("=" * 80)
    lines.append("英语口语复述题要点诊断效果评估报告")
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"总样本数: {total}")
    lines.append(f"数据来源: {args.source}")
    lines.append("")

    # 可接受率阈值定义：维度名 -> 最低可接受分数
    acceptable_thresholds = {
        "要点信息诊断": 2,   # >=2分为可接受
        "语法错误诊断": 1,   # >=1分为可接受
        "发音错误诊断": 1,   # >=1分为可接受
    }

    total_weighted_score = 0
    total_weighted_max   = 0

    for dim_name, max_score, _ in dimensions:
        info   = dim_scores[dim_name]
        scores = info["scores"]

        valid_scores  = [s for s in scores if s >= 0]
        invalid_count = len(scores) - len(valid_scores)
        counter       = Counter(valid_scores)
        valid_total   = len(valid_scores)

        lines.append(f"=== {dim_name}评分分布 (0-{max_score}分) ===")
        for score in range(max_score, -1, -1):
            count = counter.get(score, 0)
            pct   = (count / valid_total * 100) if valid_total > 0 else 0
            lines.append(f"{score}分: {count:>4} ({pct:>6.2f}%)")
        if invalid_count > 0:
            lines.append(f"解析失败: {invalid_count:>4}")
        avg = sum(valid_scores) / valid_total if valid_total > 0 else 0
        lines.append(f"平均分: {avg:.2f} / {max_score:.2f}")

        # 可接受率
        if dim_name in acceptable_thresholds and valid_total > 0:
            threshold = acceptable_thresholds[dim_name]
            acceptable_count = sum(1 for s in valid_scores if s >= threshold)
            acceptable_rate = acceptable_count / valid_total * 100
            lines.append(f"可接受率(>={threshold}分): {acceptable_count}/{valid_total} = {acceptable_rate:.2f}%")

        lines.append("")

        total_weighted_score += sum(valid_scores)
        total_weighted_max   += max_score * valid_total

    # 综合得分率
    overall_rate = (total_weighted_score / total_weighted_max * 100) if total_weighted_max > 0 else 0
    lines.append("=== 综合得分率 ===")
    lines.append(f"加权平均得分率: {overall_rate:.2f}%")
    lines.append("")

    # ─── 混淆矩阵区 ──────────────────────────────────────────────────────────
    lines.append("=" * 80)
    lines.append("混淆矩阵 / 交叉分析")
    lines.append("=" * 80)
    lines.append("")

    # 1. 要点信息诊断：AI是否发现问题 × 评价得分
    lines.append("─── 要点信息诊断：AI判断 × 评价得分 ───")
    lines.append("  行: AI诊断是否发现信息遗漏/错误")
    lines.append("  列: 评价得分（0=完全错漏 / 1=基本错漏 / 2=基本正确 / 3=完全正确）")
    if info_matrix:
        row_labels = [k for k in ["无问题", "有问题", "未知"] if k in info_matrix]
        matrix_lines = build_matrix_lines(
            row_labels, [0, 1, 2, 3], info_matrix, row_title="AI判断", totals=True
        )
        lines.extend(matrix_lines)
    else:
        lines.append("  （无可用数据）")
    lines.append("")

    # 2. 要点等级：AI预测 × 评价正确性
    lines.append("─── 要点等级：AI预测等级 × 评价正确性 ───")
    lines.append("  行: AI诊断输出的要点等级（0-4分）")
    lines.append("  列: 评价得分（0=错误, 1=正确）")
    if grade_matrix:
        row_labels = sorted(grade_matrix.keys())
        matrix_lines = build_matrix_lines(
            row_labels, [0, 1], grade_matrix, row_title="AI等级"
        )
        lines.extend(matrix_lines)
    else:
        lines.append("  （无可用数据）")
    lines.append("")

    # 3. 语法错误：AI检出数 × 评价得分
    lines.append("─── 语法错误诊断：AI检出错误数 × 评价得分 ───")
    lines.append("  行: AI诊断报告的语法错误条数（0 / 1 / 2+）")
    lines.append("  列: 评价得分（0=全错漏 / 1=部分正确 / 2=完全正确）")
    if grammar_matrix:
        row_labels = [k for k in [0, 1, "2+"] if k in grammar_matrix]
        matrix_lines = build_matrix_lines(
            row_labels, [0, 1, 2], grammar_matrix, row_title="AI错误数", totals=True
        )
        lines.extend(matrix_lines)
    else:
        lines.append("  （无可用数据）")
    lines.append("")

    # 4. 发音错误：AI是否报告错误 × 评价得分
    lines.append("─── 发音错误诊断：AI是否报告错误 × 评价得分 ───")
    lines.append("  行: AI诊断是否报告发音错误")
    lines.append("  列: 评价得分（0=全错漏 / 1=部分正确 / 2=完全正确）")
    if pron_matrix:
        row_labels = [k for k in ["无错误", "有错误", "未知"] if k in pron_matrix]
        matrix_lines = build_matrix_lines(
            row_labels, [0, 1, 2], pron_matrix, row_title="AI判断", totals=True
        )
        lines.extend(matrix_lines)
    else:
        lines.append("  （无可用数据）")
    lines.append("")
    lines.append("=" * 80)

    # 写入文件并打印
    report_content = "\n".join(lines)
    output_file = os.path.join(args.output_dir, "statistics_report.txt")
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(report_content)

    print(report_content)
    print(f"\n报告已保存到: {output_file}")


if __name__ == "__main__":
    main()
