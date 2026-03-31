#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客观任务效果指标统计工具
支持单标签/多标签、混淆矩阵、BadCase提取
"""

import json
import csv
import os
import argparse
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from pathlib import Path


def parse_crawled_results(crawled_path: str) -> List[Dict]:
    """解析爬取结果文件，提取预测内容"""
    with open(crawled_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    results = []
    for item in data.get('results', []):
        content = ''
        try:
            content = item['api_response']['data']['choices'][0]['message']['content']
        except (KeyError, IndexError, TypeError):
            try:
                content = item['api_response']['choices'][0]['message']['content']
            except (KeyError, IndexError, TypeError):
                content = ''

        # 尝试解析为JSON（多标签）
        prediction = None
        if content:
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    prediction = parsed
            except (json.JSONDecodeError, TypeError):
                pass

            if prediction is None:
                prediction = content.strip()

        results.append({
            'index': item.get('index', len(results)),
            'id': item.get('id', ''),
            'query': item.get('query', ''),
            'prediction': prediction
        })

    # PLACEHOLDER_EVAL_ANALYZER_CONTINUE
    return results


def parse_ground_truth(gt_path: str) -> Tuple[List[Dict], List[str]]:
    """
    解析GroundTruth文件，返回(数据列表, 标签维度列表)
    单标签时维度列表为 ['label']
    """
    ext = Path(gt_path).suffix.lower()
    data = []
    dimensions = []

    if ext == '.csv':
        with open(gt_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            # 排除id列，剩余为标签维度
            dimensions = [col for col in fieldnames if col.lower() != 'id']
            for row in reader:
                item = {}
                if 'id' in row:
                    item['id'] = row['id']
                for dim in dimensions:
                    item[dim] = row[dim].strip() if row[dim] else ''
                data.append(item)
    else:
        # JSON Lines格式
        with open(gt_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    item = json.loads(line)
                    data.append(item)

        if data:
            dimensions = [k for k in data[0].keys() if k.lower() != 'id']

    print(f'[加载] GroundTruth: {len(data)} 条, 维度: {dimensions}')
    return data, dimensions


def is_single_label(dimensions: List[str]) -> bool:
    """判断是否为单标签"""
    return len(dimensions) == 1 and dimensions[0].lower() == 'label'


def merge_predictions(predictions: List[Dict], ground_truth: List[Dict],
                      dimensions: List[str], output_dir: str, single: bool):
    """合并预测结果和标签，保存到CSV"""
    if single:
        output_path = os.path.join(output_dir, 'predict.csv')
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['id', 'query', 'label', 'predict'])
            for pred, gt in zip(predictions, ground_truth):
                label = gt.get('label', gt.get(dimensions[0], ''))
                predict = pred['prediction'] if isinstance(pred['prediction'], str) else str(pred['prediction'])
                writer.writerow([pred['id'], pred['query'], label, predict])
        print(f'[保存] 预测结果: {output_path}')
    else:
        for dim in dimensions:
            output_path = os.path.join(output_dir, f'predict_{dim}.csv')
            with open(output_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['id', 'query', 'label', 'predict'])
                for pred, gt in zip(predictions, ground_truth):
                    label = gt.get(dim, '')
                    predict = ''
                    if isinstance(pred['prediction'], dict):
                        predict = pred['prediction'].get(dim, '')
                    else:
                        predict = str(pred['prediction'])
                    writer.writerow([pred['id'], pred['query'], label, predict])
            print(f'[保存] 预测结果({dim}): {output_path}')


# PLACEHOLDER_STATS_FUNCTIONS


def compute_stats(labels: List[str], predicts: List[str]) -> Dict:
    """计算准确率、混淆矩阵、各类别指标"""
    total = len(labels)
    correct = sum(1 for l, p in zip(labels, predicts) if l == p)
    accuracy = correct / total if total > 0 else 0

    # 收集所有类别
    all_classes = sorted(set(labels) | set(predicts))

    # 混淆矩阵
    matrix = defaultdict(lambda: defaultdict(int))
    for l, p in zip(labels, predicts):
        matrix[p][l] += 1

    # 各类别指标
    class_stats = {}
    for cls in all_classes:
        tp = matrix[cls][cls]
        fp = sum(matrix[cls][l] for l in all_classes if l != cls)
        fn = sum(matrix[p][cls] for p in all_classes if p != cls)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

        class_stats[cls] = {
            'precision': precision,
            'recall': recall,
            'f1': f1,
            'support': sum(1 for l in labels if l == cls)
        }

    return {
        'total': total,
        'correct': correct,
        'accuracy': accuracy,
        'all_classes': all_classes,
        'matrix': matrix,
        'class_stats': class_stats
    }


def save_stat_file(stats: Dict, output_path: str, dim_name: str = ''):
    """保存统计结果到文件"""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('=== 评估报告 ===\n')
        if dim_name:
            f.write(f'维度: {dim_name}\n')
        f.write(f'总数: {stats["total"]}\n')
        f.write(f'正确: {stats["correct"]}\n')
        f.write(f'准确率: {stats["accuracy"]*100:.2f}%\n\n')

        # 混淆矩阵
        all_classes = stats['all_classes']
        matrix = stats['matrix']

        f.write('=== 混淆矩阵 ===\n')
        # 表头
        header = '预测\\标签\t' + '\t'.join(all_classes)
        f.write(header + '\n')
        f.write('-' * (len(header) * 2) + '\n')
        # 数据行
        for pred_cls in all_classes:
            row = [pred_cls]
            for true_cls in all_classes:
                row.append(str(matrix[pred_cls][true_cls]))
            f.write('\t'.join(row) + '\n')

        # 各类别指标
        f.write('\n=== 各类别指标 ===\n')
        for cls in all_classes:
            s = stats['class_stats'][cls]
            f.write(f'{cls}: 精确率={s["precision"]*100:.2f}% '
                    f'召回率={s["recall"]*100:.2f}% '
                    f'F1={s["f1"]*100:.2f}% '
                    f'样本数={s["support"]}\n')

    print(f'[保存] 统计结果: {output_path}')


# PLACEHOLDER_BADCASE_MAIN


def extract_badcases(predictions: List[Dict], ground_truth: List[Dict],
                     dimensions: List[str], output_dir: str, single: bool):
    """提取预测错误的BadCase"""
    if single:
        output_path = os.path.join(output_dir, 'badcase.csv')
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['id', 'query', 'label', 'predict'])
            count = 0
            for pred, gt in zip(predictions, ground_truth):
                label = gt.get('label', gt.get(dimensions[0], ''))
                predict = pred['prediction'] if isinstance(pred['prediction'], str) else str(pred['prediction'])
                if label != predict:
                    writer.writerow([pred['id'], pred['query'], label, predict])
                    count += 1
        print(f'[保存] BadCase: {output_path} ({count}条)')
    else:
        for dim in dimensions:
            output_path = os.path.join(output_dir, f'badcase_{dim}.csv')
            with open(output_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['id', 'query', 'label', 'predict'])
                count = 0
                for pred, gt in zip(predictions, ground_truth):
                    label = gt.get(dim, '')
                    predict = ''
                    if isinstance(pred['prediction'], dict):
                        predict = pred['prediction'].get(dim, '')
                    else:
                        predict = str(pred['prediction'])
                    if label != predict:
                        writer.writerow([pred['id'], pred['query'], label, predict])
                        count += 1
            print(f'[保存] BadCase({dim}): {output_path} ({count}条)')


def run_evaluation(predictions: List[Dict], ground_truth: List[Dict],
                   dimensions: List[str], output_dir: str, single: bool):
    """执行评估：统计指标"""
    if single:
        labels = [gt.get('label', gt.get(dimensions[0], '')) for gt in ground_truth]
        predicts = [p['prediction'] if isinstance(p['prediction'], str) else str(p['prediction'])
                    for p in predictions]
        stats = compute_stats(labels, predicts)
        save_stat_file(stats, os.path.join(output_dir, 'stat.txt'))
    else:
        for dim in dimensions:
            labels = [gt.get(dim, '') for gt in ground_truth]
            predicts = []
            for p in predictions:
                if isinstance(p['prediction'], dict):
                    predicts.append(p['prediction'].get(dim, ''))
                else:
                    predicts.append(str(p['prediction']))
            stats = compute_stats(labels, predicts)
            save_stat_file(stats, os.path.join(output_dir, f'stat_{dim}.txt'), dim)


def main():
    parser = argparse.ArgumentParser(description='客观任务效果指标统计工具')
    parser.add_argument('--crawled', type=str, required=True, help='爬取结果文件路径')
    parser.add_argument('--ground-truth', type=str, required=True, help='GroundTruth文件路径')
    parser.add_argument('--output', type=str, default='eval_results', help='输出目录')

    args = parser.parse_args()

    # 创建输出目录
    os.makedirs(args.output, exist_ok=True)

    # 解析数据
    print('[开始] 解析爬取结果...')
    predictions = parse_crawled_results(args.crawled)
    print(f'[加载] 爬取结果: {len(predictions)} 条')

    print('[开始] 解析GroundTruth...')
    ground_truth, dimensions = parse_ground_truth(args.ground_truth)

    # 数据对齐检查
    if len(predictions) != len(ground_truth):
        print(f'[警告] 数据量不一致: 爬取结果 {len(predictions)} 条, GroundTruth {len(ground_truth)} 条')
        min_len = min(len(predictions), len(ground_truth))
        predictions = predictions[:min_len]
        ground_truth = ground_truth[:min_len]
        print(f'[处理] 截取前 {min_len} 条进行评估')

    single = is_single_label(dimensions)
    label_type = '单标签' if single else f'多标签({len(dimensions)}个维度: {", ".join(dimensions)})'
    print(f'[识别] 标签类型: {label_type}')

    # 合并预测结果
    print('[处理] 合并预测结果...')
    merge_predictions(predictions, ground_truth, dimensions, args.output, single)

    # 统计指标
    print('[处理] 统计评估指标...')
    run_evaluation(predictions, ground_truth, dimensions, args.output, single)

    # 提取BadCase
    print('[处理] 提取BadCase...')
    extract_badcases(predictions, ground_truth, dimensions, args.output, single)

    print('[完成] 评估完成！')
    print(f'[提示] 请使用AI助手分析BadCase并生成报告')


if __name__ == '__main__':
    main()
