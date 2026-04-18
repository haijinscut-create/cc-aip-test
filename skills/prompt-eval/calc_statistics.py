#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用效果统计脚本 - 支持客观任务（指标计算）和主观任务（动态维度统计）

客观模式：从预测结果和标签计算 accuracy/F1/correlation/agreement 等指标
主观模式：从评价结果中动态识别维度，统计评分分布和综合得分率

用法:
    # 客观任务
    python calc_statistics.py --mode objective --predictions <parsed_predictions.json> \
        --labels <标签文件或数据文件> --config <config.json> --output_dir <输出目录>

    # 主观任务
    python calc_statistics.py --mode subjective --input <eval_results.json> \
        --output_dir <输出目录> [--source <模型来源>]
"""

import json
import re
import os
import sys
import argparse
from collections import Counter


# ─── 客观任务指标计算 ─────────────────────────────────────────────────────────

def calc_classification_metrics(predictions, labels):
    """计算分类指标: accuracy, precision, recall, F1"""
    assert len(predictions) == len(labels)
    n = len(predictions)
    if n == 0:
        return {}

    correct = sum(1 for p, l in zip(predictions, labels) if str(p).strip() == str(l).strip())
    accuracy = correct / n

    # 收集所有类别
    all_classes = sorted(set(str(l).strip() for l in labels))

    # 每个类别的 TP/FP/FN
    tp = Counter()
    fp = Counter()
    fn = Counter()
    for p, l in zip(predictions, labels):
        p_s, l_s = str(p).strip(), str(l).strip()
        if p_s == l_s:
            tp[l_s] += 1
        else:
            fp[p_s] += 1
            fn[l_s] += 1

    # macro 平均
    precisions, recalls, f1s = [], [], []
    for cls in all_classes:
        p = tp[cls] / (tp[cls] + fp[cls]) if (tp[cls] + fp[cls]) > 0 else 0
        r = tp[cls] / (tp[cls] + fn[cls]) if (tp[cls] + fn[cls]) > 0 else 0
        f = 2 * p * r / (p + r) if (p + r) > 0 else 0
        precisions.append(p)
        recalls.append(r)
        f1s.append(f)

    metrics = {
        "accuracy": accuracy,
        "precision_macro": sum(precisions) / len(precisions) if precisions else 0,
        "recall_macro": sum(recalls) / len(recalls) if recalls else 0,
        "f1_macro": sum(f1s) / len(f1s) if f1s else 0,
    }
    return metrics


def calc_scoring_metrics(predictions, labels, threshold=0.5):
    """计算评分任务指标: Pearson, Spearman, 一致率, MAE"""
    preds_f = []
    labels_f = []
    for p, l in zip(predictions, labels):
        try:
            preds_f.append(float(p))
            labels_f.append(float(l))
        except (ValueError, TypeError):
            continue

    n = len(preds_f)
    if n == 0:
        return {}

    # MAE
    mae = sum(abs(p - l) for p, l in zip(preds_f, labels_f)) / n

    # 一致率（分差 <= threshold）
    agreement = sum(1 for p, l in zip(preds_f, labels_f) if abs(p - l) <= threshold) / n

    # Pearson 相关系数
    mean_p = sum(preds_f) / n
    mean_l = sum(labels_f) / n
    cov = sum((p - mean_p) * (l - mean_l) for p, l in zip(preds_f, labels_f)) / n
    std_p = (sum((p - mean_p) ** 2 for p in preds_f) / n) ** 0.5
    std_l = (sum((l - mean_l) ** 2 for l in labels_f) / n) ** 0.5
    pearson = cov / (std_p * std_l) if std_p > 0 and std_l > 0 else 0

    # Spearman 相关系数（基于排名）
    def rank(arr):
        sorted_idx = sorted(range(len(arr)), key=lambda i: arr[i])
        ranks = [0] * len(arr)
        for r, idx in enumerate(sorted_idx):
            ranks[idx] = r + 1
        return ranks

    rank_p = rank(preds_f)
    rank_l = rank(labels_f)
    d_sq = sum((rp - rl) ** 2 for rp, rl in zip(rank_p, rank_l))
    spearman = 1 - 6 * d_sq / (n * (n ** 2 - 1)) if n > 1 else 0

    return {
        "pearson": pearson,
        "spearman": spearman,
        "agreement_rate": agreement,
        "agreement_threshold": threshold,
        "mae": mae,
    }


def calc_extraction_metrics(predictions, labels):
    """计算抽取任务指标: exact match, token-level F1"""
    n = len(predictions)
    if n == 0:
        return {}

    em_count = 0
    f1_scores = []
    for p, l in zip(predictions, labels):
        p_s = str(p).strip()
        l_s = str(l).strip()
        if p_s == l_s:
            em_count += 1
            f1_scores.append(1.0)
        else:
            p_tokens = set(p_s.lower().split())
            l_tokens = set(l_s.lower().split())
            common = p_tokens & l_tokens
            if len(common) == 0:
                f1_scores.append(0.0)
            else:
                prec = len(common) / len(p_tokens) if p_tokens else 0
                rec = len(common) / len(l_tokens) if l_tokens else 0
                f1_scores.append(2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0)

    return {
        "exact_match": em_count / n,
        "token_f1": sum(f1_scores) / n,
    }


def load_jsonl(path):
    """加载 JSON Lines 文件"""
    items = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    items.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return items


def calc_subjective_statistics(eval_results):
    """
    主观任务统计：动态识别维度，计算评分分布、平均分、得分率。
    返回 (dimensions, dim_stats, composite_score_rate)
    """
    # 动态识别维度
    dimensions = None
    for item in eval_results:
        er = item.get("评价结果", {})
        if isinstance(er, dict):
            dims = [k for k, v in er.items() if isinstance(v, dict) and "得分" in v]
            if dims:
                dimensions = dims
                break

    if not dimensions:
        return None, {}, 0

    dim_stats = {}
    for dim in dimensions:
        scores = []
        for item in eval_results:
            s = item.get("评价结果", {}).get(dim, {}).get("得分")
            if s is not None:
                scores.append(s)

        valid = [s for s in scores if isinstance(s, (int, float)) and s >= 0]
        invalid_count = len(scores) - len(valid)
        counter = Counter(valid)
        total = len(valid)
        max_score = max(valid) if valid else 0
        avg = sum(valid) / total if total > 0 else 0
        score_rate = (avg / max_score * 100) if max_score > 0 else 0

        # 满分率（准确率）= 得到满分的样本比例
        full_score_count = counter.get(max_score, 0) if max_score > 0 else 0
        accuracy = (full_score_count / total * 100) if total > 0 else 0

        dim_stats[dim] = {
            "total": total,
            "invalid": invalid_count,
            "max_score": max_score,
            "avg": avg,
            "score_rate": score_rate,
            "accuracy": accuracy,
            "distribution": {s: counter.get(s, 0) for s in range(max_score, -1, -1)},
        }

    # 综合得分率 = 各维度得分率的平均值
    rates = [ds["score_rate"] for ds in dim_stats.values() if ds["max_score"] > 0]
    composite = sum(rates) / len(rates) if rates else 0

    # 综合准确率 = 各维度准确率的平均值
    accs = [ds["accuracy"] for ds in dim_stats.values() if ds["max_score"] > 0]
    composite_accuracy = sum(accs) / len(accs) if accs else 0

    return dimensions, dim_stats, composite, composite_accuracy


def run_objective(args):
    """客观任务：加载预测+标签，计算指标，生成报告"""
    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)

    predictions_data = load_jsonl(args.predictions)
    preds = [item.get("prediction", "") for item in predictions_data]
    pred_ids = [item.get("id", f"row_{i}") for i, item in enumerate(predictions_data)]

    # 加载标签
    label_field = config.get("evaluation", {}).get("objective", {}).get("label_field") \
                  or config.get("data", {}).get("label_field")
    labels_list = []

    if args.labels:
        label_data = load_jsonl(args.labels)
        if label_field:
            label_map = {str(item.get("id", "")): item.get(label_field, "") for item in label_data}
            labels_list = [label_map.get(str(pid), "") for pid in pred_ids]
        else:
            for item in label_data:
                for k, v in item.items():
                    if k not in ("id", "text", "query", "input", "prompt"):
                        labels_list.append(v)
                        break
    else:
        raw_data_path = config.get("data", {}).get("raw_data", "")
        if raw_data_path and os.path.exists(raw_data_path):
            raw_data = load_jsonl(raw_data_path)
            label_map = {str(item.get("id", "")): item.get(label_field, "") for item in raw_data}
            labels_list = [label_map.get(str(pid), "") for pid in pred_ids]

    if len(labels_list) != len(preds):
        print(f"警告: 预测数({len(preds)})与标签数({len(labels_list)})不一致，取最小值对齐")
        min_len = min(len(preds), len(labels_list))
        preds = preds[:min_len]
        labels_list = labels_list[:min_len]
        pred_ids = pred_ids[:min_len]

    # 根据任务子类型计算指标
    subtype = config.get("evaluation", {}).get("objective", {}).get("task_subtype", "classification")
    threshold = config.get("evaluation", {}).get("objective", {}).get("agreement_threshold", 0.5)

    if subtype == "classification":
        metrics = calc_classification_metrics(preds, labels_list)
    elif subtype == "scoring":
        metrics = calc_scoring_metrics(preds, labels_list, threshold)
    elif subtype == "extraction":
        metrics = calc_extraction_metrics(preds, labels_list)
    else:
        metrics = calc_classification_metrics(preds, labels_list)

    # 获取数据来源
    source = "unknown"
    if predictions_data:
        source = predictions_data[0].get("source", "unknown")

    # 生成 statistics_report.txt
    lines = [
        "=" * 80,
        "Prompt效果评估报告（客观任务）",
        "=" * 80,
        "",
        f"总样本数: {len(preds)}",
        f"数据来源: {source}",
        f"任务类型: {subtype}",
        "",
        "=== 指标统计 ===",
    ]

    primary_score = 0
    if subtype == "classification":
        lines.append(f"Accuracy:   {metrics.get('accuracy', 0):.4f} ({metrics.get('accuracy', 0)*100:.2f}%)")
        lines.append(f"Precision:  {metrics.get('precision_macro', 0):.4f} (macro)")
        lines.append(f"Recall:     {metrics.get('recall_macro', 0):.4f} (macro)")
        lines.append(f"F1:         {metrics.get('f1_macro', 0):.4f} (macro)")
        primary_score = metrics.get("accuracy", 0) * 100
    elif subtype == "scoring":
        lines.append(f"Pearson:    {metrics.get('pearson', 0):.4f}")
        lines.append(f"Spearman:   {metrics.get('spearman', 0):.4f}")
        lines.append(f"一致率:     {metrics.get('agreement_rate', 0):.4f} (阈值={metrics.get('agreement_threshold', 0.5)})")
        lines.append(f"MAE:        {metrics.get('mae', 0):.4f}")
        primary_score = metrics.get("agreement_rate", 0) * 100
    elif subtype == "extraction":
        lines.append(f"Exact Match: {metrics.get('exact_match', 0):.4f} ({metrics.get('exact_match', 0)*100:.2f}%)")
        lines.append(f"Token F1:    {metrics.get('token_f1', 0):.4f} ({metrics.get('token_f1', 0)*100:.2f}%)")
        primary_score = metrics.get("exact_match", 0) * 100
    else:
        for k, v in metrics.items():
            lines.append(f"{k}: {v:.4f}")

    lines.extend(["", "=== 综合得分率 ===", f"综合得分率: {primary_score:.2f}%", "=" * 80])

    report = "\n".join(lines)
    report_path = os.path.join(args.output_dir, "statistics_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)

    # 生成 prediction_details.json
    details = []
    for i, (p, l) in enumerate(zip(preds, labels_list)):
        details.append({
            "id": pred_ids[i],
            "prediction": p,
            "label": l,
            "correct": str(p).strip() == str(l).strip(),
        })
    details_path = os.path.join(args.output_dir, "prediction_details.json")
    with open(details_path, "w", encoding="utf-8") as f:
        for d in details:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    print(f"\n指标报告: {report_path}")
    print(f"预测详情: {details_path}")


def run_subjective(args):
    """主观任务：加载评价结果，统计各维度评分分布，生成报告"""
    eval_results = load_jsonl(args.input)
    if not eval_results:
        print("错误: 评价结果文件为空")
        sys.exit(1)

    source = args.source or "unknown"
    dimensions, dim_stats, composite, composite_accuracy = calc_subjective_statistics(eval_results)

    if not dimensions:
        print("错误: 无法从评价结果中识别评价维度")
        sys.exit(1)

    # 生成 statistics_report.txt
    lines = [
        "=" * 80,
        "Prompt效果评估报告（主观任务）",
        "=" * 80,
        "",
        f"总样本数: {len(eval_results)}",
        f"数据来源: {source}",
        "",
    ]

    for dim in dimensions:
        ds = dim_stats[dim]
        lines.append(f"=== {dim}评分分布 (0-{ds['max_score']}分) ===")
        for score in range(ds["max_score"], -1, -1):
            cnt = ds["distribution"].get(score, 0)
            pct = (cnt / ds["total"] * 100) if ds["total"] > 0 else 0
            lines.append(f"{score}分: {cnt:>4} ({pct:>6.2f}%)")
        if ds["invalid"] > 0:
            lines.append(f"解析失败: {ds['invalid']:>4}")
        lines.append(f"平均分: {ds['avg']:.2f} / {ds['max_score']:.2f}")
        lines.append(f"得分率: {ds['score_rate']:.2f}%")
        lines.append(f"准确率(满分率): {ds['accuracy']:.2f}%")
        lines.append("")

    lines.extend([
        "=== 综合得分率 ===",
        f"综合得分率: {composite:.2f}%",
        f"综合准确率(满分率): {composite_accuracy:.2f}%",
        "=" * 80,
    ])

    report = "\n".join(lines)
    report_path = os.path.join(args.output_dir, "statistics_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    print(f"\n统计报告: {report_path}")


def main():
    parser = argparse.ArgumentParser(description="通用效果统计")
    parser.add_argument("--mode", required=True, choices=["objective", "subjective"], help="任务模式")
    parser.add_argument("--predictions", help="预测结果文件（客观任务）")
    parser.add_argument("--labels", help="标签文件（客观任务）")
    parser.add_argument("--config", help="config.json 路径（客观任务）")
    parser.add_argument("--input", help="评价结果文件（主观任务）")
    parser.add_argument("--source", help="模型来源名称（主观任务）")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    if args.mode == "objective":
        if not args.predictions or not args.config:
            parser.error("客观模式需要 --predictions 和 --config 参数")
        run_objective(args)
    else:
        if not args.input:
            parser.error("主观模式需要 --input 参数")
        run_subjective(args)


if __name__ == "__main__":
    main()

