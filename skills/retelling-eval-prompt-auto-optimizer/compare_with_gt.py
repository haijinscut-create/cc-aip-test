#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对比AI评价结果（eval_results.json）与专家GroundTruth，生成准确率统计和BadCase文件。

用法:
    python compare_with_gt.py \
        --eval_results <eval_results.json路径> \
        --ground_truth <GroundTruth文件路径（CSV或JSON Lines）> \
        --output_dir <输出目录>
"""

import json
import csv
import os
import sys
import argparse
import logging
from collections import defaultdict


DIMENSIONS = [
    ("要点信息诊断评分", 3),   # (字段名, 满分)
    ("语法错误诊断评分", 2),
    ("发音错误诊断评分", 2),
    ("要点等级评分", 1),
]


def setup_logging(output_dir):
    log_file = os.path.join(output_dir, "eval.log")
    logger = logging.getLogger("compare_with_gt")
    logger.setLevel(logging.INFO)

    fh = logging.FileHandler(log_file, encoding="utf-8", mode="a")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(ch)

    return logger


def load_ground_truth(gt_path):
    """
    读取专家GroundTruth文件，返回 {id: {维度: 分数}} 字典。
    支持 CSV 和 JSON Lines 两种格式。
    """
    gt = {}
    ext = os.path.splitext(gt_path)[1].lower()

    if ext == ".csv":
        with open(gt_path, "r", encoding="utf-8") as f:
            # 自动探测分隔符（兼容逗号和tab分隔）
            sample = f.read(4096)
            f.seek(0)
            delimiter = '\t' if '\t' in sample.split('\n')[0] else ','
            reader = csv.DictReader(f, delimiter=delimiter)
            for row in reader:
                record_id = row.get("id", "").strip()
                if not record_id:
                    continue
                scores = {}
                for dim, _ in DIMENSIONS:
                    val = row.get(dim, "").strip()
                    try:
                        scores[dim] = int(val)
                    except (ValueError, AttributeError):
                        scores[dim] = None  # 缺失或无效
                gt[record_id] = scores
    else:
        # JSON Lines
        with open(gt_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                record_id = item.get("id", "").strip()
                if not record_id:
                    continue
                scores = {}
                for dim, _ in DIMENSIONS:
                    val = item.get(dim)
                    if val is not None:
                        try:
                            scores[dim] = int(val)
                        except (ValueError, TypeError):
                            scores[dim] = None
                    else:
                        scores[dim] = None
                gt[record_id] = scores

    return gt


def load_eval_results(eval_results_path):
    """
    读取 eval_results.json，返回列表（顺序保留）。
    """
    results = []
    with open(eval_results_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                results.append(item)
            except json.JSONDecodeError:
                pass
    return results


def extract_ai_score(eval_item, dim):
    """
    从 eval_results.json 的单条记录中提取指定维度的AI得分。
    """
    eval_result = eval_item.get("评价结果", {})
    dim_result = eval_result.get(dim, {})
    if isinstance(dim_result, dict):
        score = dim_result.get("得分")
        if score is not None and score != -1:
            try:
                return int(score)
            except (ValueError, TypeError):
                pass
    return None


def bias_direction(ai_score, gt_score):
    """返回偏差方向描述"""
    if ai_score is None or gt_score is None:
        return "无法判断"
    if ai_score > gt_score:
        return "AI偏高"
    elif ai_score < gt_score:
        return "AI偏低"
    else:
        return "一致"


def main():
    parser = argparse.ArgumentParser(description="对比AI评价结果与专家GroundTruth")
    parser.add_argument("--eval_results", required=True, help="AI评价结果文件路径 (eval_results.json)")
    parser.add_argument("--ground_truth", required=True, help="专家GroundTruth文件路径（CSV或JSON Lines）")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    logger = setup_logging(args.output_dir)

    logger.info("=" * 60)
    logger.info("开始对比AI评价结果与专家GroundTruth")
    logger.info(f"AI评价结果: {args.eval_results}")
    logger.info(f"GroundTruth: {args.ground_truth}")

    # 加载数据
    gt = load_ground_truth(args.ground_truth)
    eval_results = load_eval_results(args.eval_results)
    logger.info(f"读取到 {len(eval_results)} 条AI评价结果，{len(gt)} 条专家GT")

    # 对比统计
    # dim_stats[dim] = {"correct": 0, "total": 0, "higher": 0, "lower": 0,
    #                   "ai_dist": defaultdict(int), "gt_dist": defaultdict(int)}
    dim_stats = {}
    for dim, max_score in DIMENSIONS:
        dim_stats[dim] = {
            "correct": 0,
            "total": 0,
            "higher": 0,
            "lower": 0,
            "ai_dist": defaultdict(int),
            "gt_dist": defaultdict(int),
            "max_score": max_score,
            "confusion": defaultdict(lambda: defaultdict(int)),  # confusion[gt][ai]
        }

    badcases = []
    no_gt_count = 0

    for item in eval_results:
        record_id = item.get("id", "")
        if record_id not in gt:
            no_gt_count += 1
            continue

        gt_scores = gt[record_id]
        ai_eval = item.get("评价结果", {})
        diff_dims = []

        for dim, _ in DIMENSIONS:
            ai_score = extract_ai_score(item, dim)
            gt_score = gt_scores.get(dim)

            if ai_score is None or gt_score is None:
                # 跳过无法比较的
                continue

            dim_stats[dim]["total"] += 1
            dim_stats[dim]["ai_dist"][ai_score] += 1
            dim_stats[dim]["gt_dist"][gt_score] += 1
            dim_stats[dim]["confusion"][gt_score][ai_score] += 1

            if ai_score == gt_score:
                dim_stats[dim]["correct"] += 1
            else:
                if ai_score > gt_score:
                    dim_stats[dim]["higher"] += 1
                else:
                    dim_stats[dim]["lower"] += 1
                diff_dims.append(dim)

        # 有任一维度不一致 → BadCase
        if diff_dims:
            # 构建BadCase记录
            ai_eval_summary = {}
            for dim, _ in DIMENSIONS:
                dim_result = ai_eval.get(dim, {})
                if isinstance(dim_result, dict):
                    ai_eval_summary[dim] = {
                        "得分": dim_result.get("得分"),
                        "理由": dim_result.get("理由", ""),
                    }

            badcase = {
                "id": record_id,
                "当前要点内容": item.get("当前要点内容"),
                "当前要点的学生回答": item.get("当前要点的学生回答"),
                "AI诊断结果": item.get("AI诊断结果"),
                "AI评价结果": ai_eval_summary,
                "专家评分": {dim: gt_scores.get(dim) for dim, _ in DIMENSIONS},
                "分歧维度": diff_dims,
            }
            badcases.append(badcase)

    if no_gt_count > 0:
        logger.warning(f"有 {no_gt_count} 条AI评价结果在GT中找不到对应id，已跳过")

    # 计算综合准确率（各维度准确率的平均值）
    dim_accuracies = []
    for dim, _ in DIMENSIONS:
        s = dim_stats[dim]
        if s["total"] > 0:
            acc = s["correct"] / s["total"] * 100
            dim_accuracies.append(acc)

    overall_accuracy = sum(dim_accuracies) / len(dim_accuracies) if dim_accuracies else 0.0

    # 写 stat_report.txt
    stat_path = os.path.join(args.output_dir, "stat_report.txt")
    with open(stat_path, "w", encoding="utf-8") as f:
        line = "=" * 80
        f.write(line + "\n")
        f.write("评价Prompt准确率统计报告\n")
        f.write(line + "\n\n")

        total_items = sum(s["total"] for s in dim_stats.values()) // len(DIMENSIONS) if DIMENSIONS else 0
        # 用第一个维度的total作为有效对比数近似
        first_dim_total = dim_stats[DIMENSIONS[0][0]]["total"] if DIMENSIONS else 0
        f.write(f"AI评价总条数: {len(eval_results)}\n")
        f.write(f"有效对比条数（GT中有匹配id）: {first_dim_total}\n")
        if no_gt_count:
            f.write(f"未匹配GT的条数: {no_gt_count}\n")
        f.write("\n")

        f.write("=== 各维度准确率（与专家精确匹配）===\n")
        for dim, max_score in DIMENSIONS:
            s = dim_stats[dim]
            total = s["total"]
            if total == 0:
                f.write(f"{dim}（0-{max_score}分）：无有效数据\n\n")
                continue

            acc = s["correct"] / total * 100

            ai_dist_str = "  ".join(
                f"{score}分:{s['ai_dist'][score]}"
                for score in range(max_score + 1)
            )
            gt_dist_str = "  ".join(
                f"{score}分:{s['gt_dist'][score]}"
                for score in range(max_score + 1)
            )

            f.write(f"{dim}（0-{max_score}分）：{s['correct']}/{total} = {acc:.2f}%\n")
            f.write(f"  AI得分分布: {ai_dist_str}\n")
            f.write(f"  GT得分分布: {gt_dist_str}\n")
            f.write(f"  混淆摘要: AI偏高 {s['higher']} 条，AI偏低 {s['lower']} 条\n")

            # 混淆矩阵（行=GT，列=AI）
            scores = list(range(max_score + 1))
            col_w = 6
            header = "  混淆矩阵(行=GT,列=AI): " + "".join(f"AI={sc}".rjust(col_w) for sc in scores)
            f.write(header + "\n")
            for gt_sc in scores:
                row = f"  GT={gt_sc}:".ljust(24) + "".join(
                    str(s['confusion'][gt_sc][ai_sc]).rjust(col_w) for ai_sc in scores
                )
                f.write(row + "\n")
            f.write("\n")

        f.write("=== 综合准确率 ===\n")
        for i, (dim, _) in enumerate(DIMENSIONS):
            s = dim_stats[dim]
            if s["total"] > 0:
                acc = s["correct"] / s["total"] * 100
                f.write(f"  {dim}: {acc:.2f}%\n")
        f.write(f"四维度平均准确率（综合准确率）: {overall_accuracy:.2f}%\n")
        f.write("=" * 80 + "\n")

    logger.info(f"准确率统计报告已保存: {stat_path}")
    logger.info(f"综合准确率: {overall_accuracy:.2f}%")

    # 写 badcases.jsonl
    badcase_path = os.path.join(args.output_dir, "badcases.jsonl")
    with open(badcase_path, "w", encoding="utf-8") as f:
        for bc in badcases:
            f.write(json.dumps(bc, ensure_ascii=False) + "\n")

    logger.info(f"BadCase文件已保存: {badcase_path}（共 {len(badcases)} 条）")

    # 写 scores.csv：每个样本各维度的 AI 得分、GT 得分、是否一致
    scores_path = os.path.join(args.output_dir, "scores.csv")
    dim_names = [dim for dim, _ in DIMENSIONS]
    header = ["id"] + [f"{dim}(AI)" for dim in dim_names] + \
             [f"{dim}(GT)" for dim in dim_names] + \
             [f"{dim}(一致)" for dim in dim_names]
    with open(scores_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for item in eval_results:
            record_id = item.get("id", "")
            gt_scores = gt.get(record_id, {})
            ai_row = [extract_ai_score(item, dim) for dim in dim_names]
            gt_row = [gt_scores.get(dim) for dim in dim_names]
            match_row = [
                ("1" if a == g else "0") if (a is not None and g is not None) else ""
                for a, g in zip(ai_row, gt_row)
            ]
            writer.writerow([record_id] + ai_row + gt_row + match_row)

    logger.info(f"得分明细CSV已保存: {scores_path}")
    logger.info("=" * 60)

    # 控制台摘要
    print(f"\n对比完成:")
    print(f"  有效对比: {first_dim_total} 条")
    print(f"  综合准确率: {overall_accuracy:.2f}%")
    for dim, _ in DIMENSIONS:
        s = dim_stats[dim]
        if s["total"] > 0:
            acc = s["correct"] / s["total"] * 100
            print(f"  {dim}: {acc:.2f}%")
    print(f"  BadCase数量: {len(badcases)} 条")
    print(f"  统计报告: {stat_path}")
    print(f"  BadCase文件: {badcase_path}")
    print(f"  得分明细CSV: {scores_path}")


if __name__ == "__main__":
    main()
