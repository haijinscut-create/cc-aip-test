#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
错误预分析脚本 - 生成精简的 error_summary.json 供 Claude 快速生成 analysis_report.md

按 task_subtype 分支处理：
- classification: 按混淆对 (label→prediction) 归类
- scoring: 按偏差区间归类
- extraction: 按匹配程度归类 (完全匹配/部分匹配/完全不匹配)
- subjective: 按维度和分值分组，提取低分样本

用法:
    # 客观任务
    python error_analyzer.py --mode objective --details <prediction_details.json> \
        --config <config.json> --output_dir <dir>

    # 主观任务
    python error_analyzer.py --mode subjective --input <eval_results.json> --output_dir <dir>
"""

import json
import os
import sys
import argparse
from collections import Counter, defaultdict


def load_jsonl(path):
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


def truncate(text, max_len=150):
    """截断文本，保留字符边界"""
    if not text:
        return ""
    text = str(text)
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def pick_examples(items, n=3):
    """从列表中选取 n 个示例，优先选 raw_output 较长的"""
    sorted_items = sorted(items, key=lambda x: len(str(x.get("raw_output", ""))), reverse=True)
    return sorted_items[:n]


# ─── 客观任务: classification ────────────────────────────────────────────────

def analyze_classification(details, top_n=5, examples_per_type=3, severe_n=5):
    errors = [d for d in details if not d.get("correct", True)]
    total = len(details)
    error_count = len(errors)

    # 按混淆对分组
    confusion = defaultdict(list)
    for e in errors:
        key = f"{e.get('label', '?')} → {e.get('prediction', '?')}"
        confusion[key].append(e)

    # 按数量排序取 top_n
    sorted_types = sorted(confusion.items(), key=lambda x: len(x[1]), reverse=True)[:top_n]
    error_type_distribution = []
    for error_type, items in sorted_types:
        examples = pick_examples(items, examples_per_type)
        error_type_distribution.append({
            "error_type": error_type,
            "count": len(items),
            "percentage": round(len(items) / error_count * 100, 1) if error_count > 0 else 0,
            "examples": [{"id": e["id"], "prediction": e.get("prediction"),
                          "label": e.get("label"),
                          "raw_output_snippet": truncate(e.get("raw_output", ""))} for e in examples],
        })

    # 严重错误：取解析失败的 + 随机错误样本
    parse_failures = [d for d in details if d.get("prediction") is None and d.get("raw_output") is not None]
    severe = pick_examples(errors, severe_n)
    severe_errors = [{"id": e["id"], "prediction": e.get("prediction"), "label": e.get("label"),
                      "raw_output_snippet": truncate(e.get("raw_output", ""), 200)} for e in severe]

    return {
        "task_subtype": "classification",
        "total_samples": total, "error_count": error_count,
        "error_rate": round(error_count / total, 4) if total > 0 else 0,
        "error_type_distribution": error_type_distribution,
        "severe_errors": severe_errors,
        "parse_failure_count": len(parse_failures),
        "parse_failure_examples": [{"id": p["id"],
                                     "raw_output_snippet": truncate(p.get("raw_output", ""))} for p in parse_failures[:3]],
    }


# ─── 客观任务: scoring ───────────────────────────────────────────────────────

def analyze_scoring(details, config, top_n=5, examples_per_type=3, severe_n=5):
    threshold = config.get("evaluation", {}).get("objective", {}).get("agreement_threshold", 0.5)
    total = len(details)

    # 计算偏差
    deviations = []
    for d in details:
        try:
            pred_f = float(d.get("prediction", 0))
            label_f = float(d.get("label", 0))
            dev = abs(pred_f - label_f)
            d["_deviation"] = dev
            deviations.append(d)
        except (ValueError, TypeError):
            d["_deviation"] = -1
            deviations.append(d)

    # 按偏差区间分组
    buckets = defaultdict(list)
    for d in deviations:
        dev = d["_deviation"]
        if dev < 0:
            buckets["解析失败"].append(d)
        elif dev <= threshold:
            continue  # 一致的不算错误
        elif dev <= threshold * 2:
            buckets[f"偏差{threshold:.1f}-{threshold*2:.1f}"].append(d)
        elif dev <= threshold * 4:
            buckets[f"偏差{threshold*2:.1f}-{threshold*4:.1f}"].append(d)
        else:
            buckets[f"偏差>{threshold*4:.1f}"].append(d)

    error_count = sum(len(v) for v in buckets.values())
    sorted_buckets = sorted(buckets.items(), key=lambda x: len(x[1]), reverse=True)[:top_n]
    error_type_distribution = []
    for bucket_name, items in sorted_buckets:
        examples = pick_examples(items, examples_per_type)
        error_type_distribution.append({
            "error_type": bucket_name, "count": len(items),
            "percentage": round(len(items) / error_count * 100, 1) if error_count > 0 else 0,
            "examples": [{"id": e["id"], "prediction": e.get("prediction"), "label": e.get("label"),
                          "deviation": round(e["_deviation"], 2),
                          "raw_output_snippet": truncate(e.get("raw_output", ""))} for e in examples],
        })

    # 严重错误：偏差最大的
    sorted_by_dev = sorted([d for d in deviations if d["_deviation"] > 0],
                           key=lambda x: x["_deviation"], reverse=True)[:severe_n]
    severe_errors = [{"id": e["id"], "prediction": e.get("prediction"), "label": e.get("label"),
                      "deviation": round(e["_deviation"], 2),
                      "raw_output_snippet": truncate(e.get("raw_output", ""), 200)} for e in sorted_by_dev]

    return {
        "task_subtype": "scoring", "total_samples": total, "error_count": error_count,
        "error_rate": round(error_count / total, 4) if total > 0 else 0,
        "agreement_threshold": threshold,
        "error_type_distribution": error_type_distribution,
        "severe_errors": severe_errors,
    }


# ─── 客观任务: extraction ────────────────────────────────────────────────────

def analyze_extraction(details, top_n=5, examples_per_type=3, severe_n=5):
    total = len(details)

    # 按匹配程度分组
    groups = defaultdict(list)
    for d in details:
        p_s = str(d.get("prediction", "")).strip()
        l_s = str(d.get("label", "")).strip()
        if p_s == l_s:
            continue  # 正确的跳过
        p_tokens = set(p_s.lower().split())
        l_tokens = set(l_s.lower().split())
        common = p_tokens & l_tokens
        if not common:
            groups["完全不匹配"].append(d)
        elif len(common) < len(l_tokens):
            groups["部分匹配(信息缺失)"].append(d)
        else:
            groups["多余提取"].append(d)

    error_count = sum(len(v) for v in groups.values())
    sorted_groups = sorted(groups.items(), key=lambda x: len(x[1]), reverse=True)[:top_n]
    error_type_distribution = []
    for group_name, items in sorted_groups:
        examples = pick_examples(items, examples_per_type)
        error_type_distribution.append({
            "error_type": group_name, "count": len(items),
            "percentage": round(len(items) / error_count * 100, 1) if error_count > 0 else 0,
            "examples": [{"id": e["id"], "prediction": truncate(e.get("prediction", ""), 100),
                          "label": truncate(e.get("label", ""), 100),
                          "raw_output_snippet": truncate(e.get("raw_output", ""))} for e in examples],
        })

    # 严重错误：完全不匹配的
    severe_pool = groups.get("完全不匹配", [])
    if len(severe_pool) < severe_n:
        severe_pool = [d for d in details if not d.get("correct", True)]
    severe = pick_examples(severe_pool, severe_n)
    severe_errors = [{"id": e["id"], "prediction": truncate(e.get("prediction", ""), 120),
                      "label": truncate(e.get("label", ""), 120),
                      "raw_output_snippet": truncate(e.get("raw_output", ""), 200)} for e in severe]

    return {
        "task_subtype": "extraction", "total_samples": total, "error_count": error_count,
        "error_rate": round(error_count / total, 4) if total > 0 else 0,
        "error_type_distribution": error_type_distribution,
        "severe_errors": severe_errors,
    }


# ─── 主观任务 ────────────────────────────────────────────────────────────────

def analyze_subjective(eval_results, severe_n=5, examples_per_score=2):
    total = len(eval_results)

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
        return {"error": "无法识别评价维度", "total_samples": total}

    # 每个维度的低分分析
    dimension_summaries = {}
    for dim in dimensions:
        all_scores = []
        for item in eval_results:
            s = item.get("评价结果", {}).get(dim, {}).get("得分")
            if isinstance(s, (int, float)) and s >= 0:
                all_scores.append(s)
        max_score = max(all_scores) if all_scores else 0
        if max_score == 0:
            continue

        # 按分值分组，只保留非满分的
        score_groups = defaultdict(list)
        for item in eval_results:
            er = item.get("评价结果", {}).get(dim, {})
            s = er.get("得分")
            if isinstance(s, (int, float)) and 0 <= s < max_score:
                score_groups[int(s)].append({
                    "id": item.get("id", ""),
                    "score": s,
                    "reason": er.get("理由", ""),
                    "model_output": item.get("model_output", ""),
                })

        low_score_count = sum(len(v) for v in score_groups.values())
        # 按分值从低到高，每个分值取几个示例
        score_details = []
        for score_val in sorted(score_groups.keys()):
            items = score_groups[score_val]
            examples = items[:examples_per_score]
            score_details.append({
                "score": score_val, "count": len(items),
                "examples": [{"id": e["id"], "reason": truncate(e["reason"], 200),
                              "model_output_snippet": truncate(e["model_output"])} for e in examples],
            })

        dimension_summaries[dim] = {
            "max_score": max_score, "low_score_count": low_score_count,
            "score_details": score_details,
        }

    # 多维度同时低分的严重样本
    multi_failures = []
    for item in eval_results:
        er = item.get("评价结果", {})
        low_dims = 0
        scores_map = {}
        reasons_map = {}
        for dim in dimensions:
            dim_result = er.get(dim, {})
            s = dim_result.get("得分")
            max_s = dimension_summaries.get(dim, {}).get("max_score", 1)
            if isinstance(s, (int, float)) and s < max_s * 0.5:
                low_dims += 1
            if isinstance(s, (int, float)):
                scores_map[dim] = s
                reasons_map[dim] = dim_result.get("理由", "")
        if low_dims >= 2:
            multi_failures.append({
                "id": item.get("id", ""), "scores": scores_map,
                "reasons": {d: truncate(r, 100) for d, r in reasons_map.items()},
                "model_output_snippet": truncate(item.get("model_output", ""), 200),
            })

    multi_failures.sort(key=lambda x: sum(x["scores"].values()))
    multi_failures = multi_failures[:severe_n]

    return {
        "total_samples": total, "dimensions": dimensions,
        "dimension_summaries": dimension_summaries,
        "multi_dimension_failures": multi_failures,
    }


# ─── 客观任务入口 ────────────────────────────────────────────────────────────

def run_objective(args):
    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)
    details = load_jsonl(args.details)
    if not details:
        print("错误: prediction_details.json 为空")
        sys.exit(1)

    subtype = config.get("evaluation", {}).get("objective", {}).get("task_subtype", "classification")
    print(f"任务子类型: {subtype}, 样本数: {len(details)}")

    if subtype == "classification":
        summary = analyze_classification(details)
    elif subtype == "scoring":
        summary = analyze_scoring(details, config)
    elif subtype == "extraction":
        summary = analyze_extraction(details)
    else:
        summary = analyze_classification(details)

    output_path = os.path.join(args.output_dir, "error_summary.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"错误分析完成: {output_path}")
    print(f"  错误数: {summary.get('error_count', 0)}/{summary.get('total_samples', 0)}")
    print(f"  错误类型数: {len(summary.get('error_type_distribution', []))}")


def run_subjective_mode(args):
    eval_results = load_jsonl(args.input)
    if not eval_results:
        print("错误: eval_results.json 为空")
        sys.exit(1)

    print(f"样本数: {len(eval_results)}")
    summary = analyze_subjective(eval_results)

    output_path = os.path.join(args.output_dir, "error_summary.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"错误分析完成: {output_path}")
    dims = summary.get("dimensions", [])
    for dim in dims:
        ds = summary.get("dimension_summaries", {}).get(dim, {})
        print(f"  {dim}: 低分样本 {ds.get('low_score_count', 0)} 条")


def main():
    parser = argparse.ArgumentParser(description="错误预分析 - 生成 error_summary.json")
    parser.add_argument("--mode", required=True, choices=["objective", "subjective"])
    parser.add_argument("--details", help="prediction_details.json 路径（客观任务）")
    parser.add_argument("--config", help="config.json 路径（客观任务）")
    parser.add_argument("--input", help="eval_results.json 路径（主观任务）")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    if args.mode == "objective":
        if not args.details or not args.config:
            parser.error("客观模式需要 --details 和 --config 参数")
        run_objective(args)
    else:
        if not args.input:
            parser.error("主观模式需要 --input 参数")
        run_subjective_mode(args)


if __name__ == "__main__":
    main()
