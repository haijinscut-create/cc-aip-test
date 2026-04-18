#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
评价流水线 - 合并 parse_crawled_data + calc_statistics 为一次调用

客观任务：从爬取结果一步到位生成 parsed_predictions.json + prediction_details.json + statistics_report.txt
主观任务：从 eval_results.json 生成 statistics_report.txt（parse_eval_results.py 仍需单独运行）

用法:
    # 客观任务
    python eval_pipeline.py --input <crawled_results> --config <config.json> --output_dir <dir>

    # 主观任务
    python eval_pipeline.py --mode subjective --input <eval_results.json> --output_dir <dir> [--source <name>]
"""

import json
import re
import os
import sys
import argparse
import logging
from collections import Counter


# ─── 通用工具函数 ────────────────────────────────────────────────────────────

def setup_logging(output_dir):
    log_file = os.path.join(output_dir, "eval.log")
    logger = logging.getLogger("eval_pipeline")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(log_file, encoding="utf-8", mode="a")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
        ch = logging.StreamHandler(sys.stdout)
        ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(ch)
    return logger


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


def get_model_output(record):
    """从爬取记录中获取模型输出"""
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
    if "param" in record and isinstance(record["param"], dict):
        if "model" in record["param"]:
            return record["param"]["model"]
    if "source" in record:
        return record["source"]
    return "unknown"


def tolerant_json_parse(content_str):
    """容错解析 JSON"""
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


def extract_prediction(raw_output, parse_rule):
    """根据解析规则提取预测结果"""
    rule_type = parse_rule.get("type", "full_text")
    if rule_type == "full_text":
        return raw_output.strip() if raw_output else None
    elif rule_type == "json_field":
        parsed = tolerant_json_parse(raw_output)
        if parsed is None:
            return None
        field_path = parse_rule.get("field", "")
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


# ─── 客观任务指标计算 ────────────────────────────────────────────────────────

def calc_classification_metrics(predictions, labels):
    assert len(predictions) == len(labels)
    n = len(predictions)
    if n == 0:
        return {}
    correct = sum(1 for p, l in zip(predictions, labels) if str(p).strip() == str(l).strip())
    accuracy = correct / n
    all_classes = sorted(set(str(l).strip() for l in labels))
    tp, fp, fn = Counter(), Counter(), Counter()
    for p, l in zip(predictions, labels):
        p_s, l_s = str(p).strip(), str(l).strip()
        if p_s == l_s:
            tp[l_s] += 1
        else:
            fp[p_s] += 1
            fn[l_s] += 1
    precisions, recalls, f1s = [], [], []
    for cls in all_classes:
        pr = tp[cls] / (tp[cls] + fp[cls]) if (tp[cls] + fp[cls]) > 0 else 0
        rc = tp[cls] / (tp[cls] + fn[cls]) if (tp[cls] + fn[cls]) > 0 else 0
        f1 = 2 * pr * rc / (pr + rc) if (pr + rc) > 0 else 0
        precisions.append(pr); recalls.append(rc); f1s.append(f1)
    return {
        "accuracy": accuracy,
        "precision_macro": sum(precisions) / len(precisions) if precisions else 0,
        "recall_macro": sum(recalls) / len(recalls) if recalls else 0,
        "f1_macro": sum(f1s) / len(f1s) if f1s else 0,
    }


def calc_scoring_metrics(predictions, labels, threshold=0.5):
    preds_f, labels_f = [], []
    for p, l in zip(predictions, labels):
        try:
            preds_f.append(float(p)); labels_f.append(float(l))
        except (ValueError, TypeError):
            continue
    n = len(preds_f)
    if n == 0:
        return {}
    mae = sum(abs(p - l) for p, l in zip(preds_f, labels_f)) / n
    agreement = sum(1 for p, l in zip(preds_f, labels_f) if abs(p - l) <= threshold) / n
    mean_p, mean_l = sum(preds_f) / n, sum(labels_f) / n
    cov = sum((p - mean_p) * (l - mean_l) for p, l in zip(preds_f, labels_f)) / n
    std_p = (sum((p - mean_p) ** 2 for p in preds_f) / n) ** 0.5
    std_l = (sum((l - mean_l) ** 2 for l in labels_f) / n) ** 0.5
    pearson = cov / (std_p * std_l) if std_p > 0 and std_l > 0 else 0
    def rank(arr):
        sorted_idx = sorted(range(len(arr)), key=lambda i: arr[i])
        ranks = [0] * len(arr)
        for r, idx in enumerate(sorted_idx):
            ranks[idx] = r + 1
        return ranks
    rank_p, rank_l = rank(preds_f), rank(labels_f)
    d_sq = sum((rp - rl) ** 2 for rp, rl in zip(rank_p, rank_l))
    spearman = 1 - 6 * d_sq / (n * (n ** 2 - 1)) if n > 1 else 0
    return {"pearson": pearson, "spearman": spearman, "agreement_rate": agreement,
            "agreement_threshold": threshold, "mae": mae}


def calc_extraction_metrics(predictions, labels):
    n = len(predictions)
    if n == 0:
        return {}
    em_count = 0
    f1_scores = []
    for p, l in zip(predictions, labels):
        p_s, l_s = str(p).strip(), str(l).strip()
        if p_s == l_s:
            em_count += 1; f1_scores.append(1.0)
        else:
            p_tokens, l_tokens = set(p_s.lower().split()), set(l_s.lower().split())
            common = p_tokens & l_tokens
            if not common:
                f1_scores.append(0.0)
            else:
                prec = len(common) / len(p_tokens) if p_tokens else 0
                rec = len(common) / len(l_tokens) if l_tokens else 0
                f1_scores.append(2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0)
    return {"exact_match": em_count / n, "token_f1": sum(f1_scores) / n}


def calc_subjective_statistics(eval_results):
    dimensions = None
    for item in eval_results:
        er = item.get("评价结果", {})
        if isinstance(er, dict):
            dims = [k for k, v in er.items() if isinstance(v, dict) and "得分" in v]
            if dims:
                dimensions = dims
                break
    if not dimensions:
        return None, {}, 0, 0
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
        full_score_count = counter.get(max_score, 0) if max_score > 0 else 0
        accuracy = (full_score_count / total * 100) if total > 0 else 0
        dim_stats[dim] = {
            "total": total, "invalid": invalid_count, "max_score": max_score,
            "avg": avg, "score_rate": score_rate, "accuracy": accuracy,
            "distribution": {s: counter.get(s, 0) for s in range(max_score, -1, -1)},
        }
    rates = [ds["score_rate"] for ds in dim_stats.values() if ds["max_score"] > 0]
    composite = sum(rates) / len(rates) if rates else 0
    accs = [ds["accuracy"] for ds in dim_stats.values() if ds["max_score"] > 0]
    composite_accuracy = sum(accs) / len(accs) if accs else 0
    return dimensions, dim_stats, composite, composite_accuracy


# ─── 客观任务流水线 ──────────────────────────────────────────────────────────

def run_objective(args, logger):
    """客观任务流水线：parse + calc 一步完成"""
    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)

    task_type = config.get("task", {}).get("type", "objective")
    parse_rule = config.get("evaluation", {}).get("objective", {}).get("response_parse_rule", {"type": "full_text"})
    subtype = config.get("evaluation", {}).get("objective", {}).get("task_subtype", "classification")
    threshold = config.get("evaluation", {}).get("objective", {}).get("agreement_threshold", 0.5)
    label_field = config.get("evaluation", {}).get("objective", {}).get("label_field") \
                  or config.get("data", {}).get("label_field")

    # ── 阶段1: 解析爬取结果 ──
    logger.info("阶段1: 解析爬取结果")
    records = []
    with open(args.input, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    logger.info(f"读取到 {len(records)} 条爬取记录")

    model_source = get_model_source(records[0]) if records else "unknown"
    parsed_items = []
    parse_errors = []
    for i, record in enumerate(records):
        raw_output = get_model_output(record)
        record_id = str(record.get("id", f"unknown_{i}"))
        prediction = None
        if raw_output is not None:
            prediction = extract_prediction(raw_output, parse_rule)
            if prediction is None:
                parse_errors.append(record_id)
        else:
            parse_errors.append(record_id)
        parsed_items.append({
            "id": record_id, "prediction": prediction, "raw_output": raw_output,
        })

    # 写 parsed_predictions.json
    pred_path = os.path.join(args.output_dir, "parsed_predictions.json")
    with open(pred_path, "w", encoding="utf-8") as f:
        for item in parsed_items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    logger.info(f"解析完成: {len(parsed_items)}条, 异常{len(parse_errors)}条 -> {pred_path}")

    # ── 阶段2: 加载标签 + 计算指标 ──
    logger.info("阶段2: 加载标签并计算指标")
    preds = [item["prediction"] or "" for item in parsed_items]
    pred_ids = [item["id"] for item in parsed_items]
    raw_outputs = [item["raw_output"] for item in parsed_items]

    # 加载标签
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
        logger.warning(f"预测数({len(preds)})与标签数({len(labels_list)})不一致，取最小值对齐")
        min_len = min(len(preds), len(labels_list))
        preds = preds[:min_len]; labels_list = labels_list[:min_len]
        pred_ids = pred_ids[:min_len]; raw_outputs = raw_outputs[:min_len]

    # 计算指标
    if subtype == "classification":
        metrics = calc_classification_metrics(preds, labels_list)
    elif subtype == "scoring":
        metrics = calc_scoring_metrics(preds, labels_list, threshold)
    elif subtype == "extraction":
        metrics = calc_extraction_metrics(preds, labels_list)
    else:
        metrics = calc_classification_metrics(preds, labels_list)

    # 生成 statistics_report.txt
    lines = ["=" * 80, "Prompt效果评估报告（客观任务）", "=" * 80, "",
             f"总样本数: {len(preds)}", f"数据来源: {model_source}", f"任务类型: {subtype}", "",
             "=== 指标统计 ==="]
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

    # 生成 prediction_details.json（含 raw_output）
    details = []
    for i, (p, l) in enumerate(zip(preds, labels_list)):
        details.append({
            "id": pred_ids[i], "prediction": p, "label": l,
            "correct": str(p).strip() == str(l).strip(),
            "raw_output": raw_outputs[i],
        })
    details_path = os.path.join(args.output_dir, "prediction_details.json")
    with open(details_path, "w", encoding="utf-8") as f:
        for d in details:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    logger.info(f"指标报告: {report_path}")
    logger.info(f"预测详情: {details_path}")
    print(f"\n流水线完成: {report_path}, {details_path}")


# ─── 主观任务流水线 ──────────────────────────────────────────────────────────

def run_subjective(args, logger):
    """主观任务流水线：从 eval_results.json 生成 statistics_report.txt"""
    eval_results = load_jsonl(args.input)
    if not eval_results:
        logger.error("评价结果文件为空")
        sys.exit(1)

    source = args.source or "unknown"
    dimensions, dim_stats, composite, composite_accuracy = calc_subjective_statistics(eval_results)
    if not dimensions:
        logger.error("无法从评价结果中识别评价维度")
        sys.exit(1)

    lines = ["=" * 80, "Prompt效果评估报告（主观任务）", "=" * 80, "",
             f"总样本数: {len(eval_results)}", f"数据来源: {source}", ""]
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
    lines.extend(["=== 综合得分率 ===", f"综合得分率: {composite:.2f}%",
                   f"综合准确率(满分率): {composite_accuracy:.2f}%", "=" * 80])
    report = "\n".join(lines)
    report_path = os.path.join(args.output_dir, "statistics_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    logger.info(f"统计报告: {report_path}")


# ─── 入口 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="评价流水线 - 合并 parse + calc")
    parser.add_argument("--mode", default="objective", choices=["objective", "subjective"])
    parser.add_argument("--input", required=True, help="爬取结果文件(客观) 或 eval_results.json(主观)")
    parser.add_argument("--config", help="config.json 路径（客观任务必需）")
    parser.add_argument("--labels", help="标签文件（客观任务，可选）")
    parser.add_argument("--source", help="模型来源名称（主观任务）")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    logger = setup_logging(args.output_dir)
    logger.info("=" * 60)
    logger.info(f"评价流水线启动 - 模式: {args.mode}")

    if args.mode == "objective":
        if not args.config:
            parser.error("客观模式需要 --config 参数")
        run_objective(args, logger)
    else:
        run_subjective(args, logger)

    logger.info("评价流水线完成")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
