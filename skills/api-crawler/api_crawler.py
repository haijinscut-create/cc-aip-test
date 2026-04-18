#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用第三方API模型效果爬取工具
支持多进程、统一输出、配置备份、断点续传、耗时统计
"""

import requests
import json
import time
import os
import shutil
import logging
from datetime import datetime
from typing import Dict, Optional, List, Set
from multiprocessing import Pool, cpu_count


def setup_logging(output_dir: str) -> logging.Logger:
    """设置日志"""
    log_file = os.path.join(output_dir, 'crawled.log')
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger(__name__)


def validate_data_file(data_file: str, logger: logging.Logger) -> bool:
    """验证数据文件格式"""
    logger.info("正在检查数据文件格式...")

    if not os.path.exists(data_file):
        logger.error(f"数据文件不存在: {data_file}")
        return False

    try:
        with open(data_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        if not lines:
            logger.error("数据文件为空")
            return False

        valid_count = 0
        for idx, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue

            try:
                item = json.loads(line)
                if not isinstance(item, dict):
                    logger.error(f"第{idx}行不是JSON对象")
                    return False

                if 'query' not in item:
                    logger.warning(f"第{idx}行缺少'query'字段")

                valid_count += 1
            except json.JSONDecodeError as e:
                logger.error(f"第{idx}行JSON格式错误: {e}")
                return False

        logger.info(f"数据文件格式正确，共{valid_count}条有效数据")
        return True

    except Exception as e:
        logger.error(f"检查数据文件时出错: {e}")
        return False


def is_response_valid(api_resp: dict) -> bool:
    """判断API响应是否有效（HTTP成功且模型返回了实际内容）"""
    if not isinstance(api_resp, dict) or not api_resp.get('success', False):
        return False
    # 检查模型是否返回了实际内容（处理中转API返回空content的情况）
    data = api_resp.get('data', {})
    choices = data.get('choices', [])
    if not choices:
        return False
    message = choices[0].get('message', {})
    content = message.get('content')
    if not content:
        return False
    return True


def load_existing_results(output_dir: str, logger: logging.Logger) -> Set[int]:
    """加载已有结果，返回已成功处理的索引集合（失败的会被重新爬取）"""
    result_file = os.path.join(output_dir, 'crawled_results.json')

    if not os.path.exists(result_file):
        logger.info("未找到已有结果文件，将从头开始")
        return set()

    try:
        processed_indices = set()
        failed_count = 0
        empty_content_count = 0
        with open(result_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    item = json.loads(line)
                    if 'index' in item:
                        api_resp = item.get('api_response', {})
                        if is_response_valid(api_resp):
                            processed_indices.add(item['index'])
                        else:
                            failed_count += 1
                            # 区分HTTP失败和空content
                            if isinstance(api_resp, dict) and api_resp.get('success', False):
                                empty_content_count += 1
        msg = f"找到已有结果文件，已成功{len(processed_indices)}条，失败{failed_count}条（将重新爬取）"
        if empty_content_count > 0:
            msg += f"，其中{empty_content_count}条为空响应（模型未返回内容）"
        logger.info(msg)
        return processed_indices

    except Exception as e:
        logger.warning(f"读取已有结果文件失败: {e}，将从头开始")
        return set()


def rewrite_results_skip_failed(output_dir: str, logger: logging.Logger) -> int:
    """重写结果文件，剔除失败的条目，返回剔除数量"""
    result_file = os.path.join(output_dir, 'crawled_results.json')

    if not os.path.exists(result_file):
        return 0

    try:
        kept_lines = []
        removed = 0
        with open(result_file, 'r', encoding='utf-8') as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                item = json.loads(stripped)
                api_resp = item.get('api_response', {})
                if is_response_valid(api_resp):
                    kept_lines.append(stripped)
                else:
                    removed += 1

        if removed > 0:
            with open(result_file, 'w', encoding='utf-8') as f:
                for line in kept_lines:
                    f.write(line + '\n')
            logger.info(f"已从结果文件中剔除{removed}条失败记录，准备重新爬取")
        return removed
    except Exception as e:
        logger.warning(f"重写结果文件失败: {e}")
        return 0


def backup_files(config_file: str, data_file: str, output_dir: str, logger: logging.Logger):
    """备份配置文件和数据文件到输出目录"""
    os.makedirs(output_dir, exist_ok=True)

    config_backup = os.path.join(output_dir, 'api_config.json')
    try:
        # 如果源文件和目标文件是同一个文件，跳过备份
        if os.path.abspath(config_file) == os.path.abspath(config_backup):
            logger.info(f"配置文件与备份路径相同，跳过备份")
        else:
            shutil.copy2(config_file, config_backup)
            logger.info(f"配置文件已备份到: {config_backup}")
    except PermissionError:
        logger.warning(f"配置文件备份失败（文件被占用），跳过备份")

    data_backup = os.path.join(output_dir, 'data.json')
    try:
        if os.path.abspath(data_file) == os.path.abspath(data_backup):
            logger.info(f"数据文件与备份路径相同，跳过备份")
        else:
            shutil.copy2(data_file, data_backup)
            logger.info(f"数据文件已备份到: {data_backup}")
    except PermissionError:
        logger.warning(f"数据文件备份失败（文件被占用），跳过备份")


def load_config(config_file: str = "api_config.json") -> Dict:
    """加载配置文件"""
    if not os.path.exists(config_file):
        raise FileNotFoundError(f"配置文件不存在: {config_file}")

    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)

    required_fields = ['api_key', 'model_id', 'base_url', 'data_file', 'output_dir']
    for field in required_fields:
        if field not in config:
            raise ValueError(f"配置文件缺少必填字段: {field}")

    return config


class APIClient:
    """通用API客户端"""

    def __init__(self, api_key: str, model_id: str, base_url: str, timeout: int = 120):
        self.api_key = api_key
        self.model_id = model_id
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }

    def call_api(self, query: str, image_url: Optional[str] = None, extra_params: Optional[Dict] = None) -> tuple:
        """调用API接口，返回(结果, 耗时)"""
        url = f"{self.base_url}/chat/completions"

        # 构建content：支持纯文本或多模态（文本+图片）
        if image_url:
            content = [
                {"type": "text", "text": query},
                {"type": "image_url", "image_url": {"url": image_url}}
            ]
        else:
            content = query

        payload = {
            "model": self.model_id,
            "messages": [{"role": "user", "content": content}]
        }

        if extra_params:
            payload.update(extra_params)

        start_time = time.time()
        try:
            response = requests.post(url, headers=self.headers, json=payload, timeout=self.timeout)
            elapsed_time = time.time() - start_time
            response.raise_for_status()
            return {
                "success": True,
                "data": response.json(),
                "status_code": response.status_code
            }, elapsed_time
        except requests.exceptions.RequestException as e:
            elapsed_time = time.time() - start_time
            error_detail = str(e)
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_detail = e.response.json()
                except:
                    error_detail = e.response.text

            return {
                "success": False,
                "error": error_detail,
                "status_code": getattr(e.response, 'status_code', None) if hasattr(e, 'response') else None
            }, elapsed_time


def process_single_item(args):
    """处理单条数据（用于多进程）"""
    idx, line, api_key, model_id, base_url, timeout, extra_params = args

    try:
        item = json.loads(line.strip())
        item_id = item.get("id", f"unknown_{idx}")
        query = item.get("query", "")
        image_url = item.get("image_url")
        item_params = item.get("param", {})

        merged_params = {}
        if extra_params:
            merged_params.update(extra_params)
        if item_params:
            merged_params.update(item_params)

        client = APIClient(api_key, model_id, base_url, timeout)
        result, elapsed_time = client.call_api(query, image_url, merged_params)

        result_data = {
            "index": idx,
            "id": item_id,
            "query": query,
            "param": merged_params,
            "api_response": result,
            "elapsed_time": round(elapsed_time, 3),
            "timestamp": datetime.now().isoformat()
        }

        if image_url:
            result_data["image_url"] = image_url

        for key, value in item.items():
            if key not in ['id', 'query', 'param']:
                result_data[key] = value

        return {"success": is_response_valid(result), "data": result_data, "index": idx, "id": item_id, "elapsed_time": elapsed_time}
    except Exception as e:
        return {"success": False, "error": str(e), "index": idx, "elapsed_time": 0}


def determine_process_count(total_items: int, max_workers: int = None) -> int:
    """自动确定进程数"""
    if max_workers:
        return max_workers

    cpu_cores = cpu_count()

    if total_items < 10:
        return 1
    elif total_items < 50:
        return min(2, cpu_cores)
    elif total_items < 200:
        return min(4, cpu_cores)
    else:
        return min(8, cpu_cores)


def save_time_stats(output_dir: str, time_records: List[Dict]):
    """保存耗时统计"""
    time_file = os.path.join(output_dir, 'crawled_time.txt')

    with open(time_file, 'w', encoding='utf-8') as f:
        f.write("索引\tID\t耗时(秒)\t状态\t时间戳\n")
        f.write("="*80 + "\n")

        total_time = 0
        success_count = 0

        for record in time_records:
            f.write(f"{record['index']}\t{record['id']}\t{record['elapsed_time']:.3f}\t")
            f.write(f"{'成功' if record['success'] else '失败'}\t{record['timestamp']}\n")

            if record['success']:
                total_time += record['elapsed_time']
                success_count += 1

        f.write("="*80 + "\n")
        f.write(f"总计: {len(time_records)}条\n")
        f.write(f"成功: {success_count}条\n")
        f.write(f"总耗时: {total_time:.3f}秒\n")
        if success_count > 0:
            f.write(f"平均耗时: {total_time/success_count:.3f}秒\n")


def process_data_file(
    config: Dict,
    start_index: int = 0,
    end_index: Optional[int] = None,
    max_workers: Optional[int] = None,
    resume: bool = True
) -> Dict:
    """批量处理数据文件"""

    output_dir = config['output_dir']
    os.makedirs(output_dir, exist_ok=True)

    logger = setup_logging(output_dir)
    logger.info("="*60)
    logger.info("开始爬取任务")
    logger.info(f"模型: {config['model_id']}")
    logger.info(f"API: {config['base_url']}")
    logger.info("="*60)

    # 验证数据文件格式
    if not validate_data_file(config['data_file'], logger):
        raise ValueError("数据文件格式验证失败")

    # 备份配置和数据文件
    backup_files(config.get('config_file', 'api_config.json'), config['data_file'], output_dir, logger)

    # 加载已有结果（断点续传，只跳过成功的，失败的重新爬取）
    processed_indices = set()
    if resume:
        processed_indices = load_existing_results(output_dir, logger)
        # 剔除失败条目，避免重跑时产生重复
        if processed_indices:
            rewrite_results_skip_failed(output_dir, logger)

    # 读取数据
    with open(config['data_file'], 'r', encoding='utf-8') as f:
        data_lines = f.readlines()

    total_lines = len(data_lines)
    if end_index is None:
        end_index = total_lines
    end_index = min(end_index, total_lines)

    # 过滤已处理的数据
    indices_to_process = [idx for idx in range(start_index, end_index) if idx not in processed_indices]
    items_to_process = len(indices_to_process)

    if items_to_process == 0:
        logger.info("所有数据已处理完成，无需继续")
        return {"total": 0, "success": 0, "failed": 0}

    logger.info(f"数据总量: {total_lines}")
    logger.info(f"处理范围: {start_index+1} 到 {end_index}")
    logger.info(f"已处理: {len(processed_indices)}条")
    logger.info(f"待处理: {items_to_process}条")

    process_count = determine_process_count(items_to_process, max_workers)
    use_multiprocess = process_count > 1

    logger.info(f"进程数: {process_count} ({'多进程' if use_multiprocess else '单进程'})")

    stats = {
        "model": config['model_id'],
        "base_url": config['base_url'],
        "total": items_to_process,
        "success": 0,
        "failed": 0,
        "start_time": datetime.now().isoformat(),
        "process_count": process_count,
        "resumed": resume and len(processed_indices) > 0
    }

    time_records = []
    output_file = os.path.join(output_dir, 'crawled_results.json')

    # 断点续传时以追加模式写入，否则清空重写
    write_mode = 'a' if processed_indices else 'w'

    if use_multiprocess:
        logger.info("使用多进程模式")
        args_list = [
            (idx, data_lines[idx], config['api_key'], config['model_id'],
             config['base_url'], config.get('timeout', 120), config.get('extra_params'))
            for idx in indices_to_process
            if data_lines[idx].strip()
        ]

        with open(output_file, write_mode, encoding='utf-8') as out_f:
            with Pool(processes=process_count) as pool:
                for result in pool.imap_unordered(process_single_item, args_list):
                    if result['success']:
                        stats['success'] += 1
                        out_f.write(json.dumps(result['data'], ensure_ascii=False) + '\n')
                        out_f.flush()
                        time_records.append({
                            'index': result['index'],
                            'id': result['id'],
                            'elapsed_time': result['elapsed_time'],
                            'success': True,
                            'timestamp': datetime.now().isoformat()
                        })
                        logger.info(f"[{stats['success']+stats['failed']}/{items_to_process}] 成功 - ID: {result['id']}, 耗时: {result['elapsed_time']:.3f}秒")
                    else:
                        stats['failed'] += 1
                        item_id = result.get('id', f"unknown_{result['index']}")
                        # API失败时也写入结果文件（与单进程行为一致）
                        if 'data' in result:
                            out_f.write(json.dumps(result['data'], ensure_ascii=False) + '\n')
                            out_f.flush()
                        time_records.append({
                            'index': result['index'],
                            'id': item_id,
                            'elapsed_time': result['elapsed_time'],
                            'success': False,
                            'timestamp': datetime.now().isoformat()
                        })
                        logger.error(f"[{stats['success']+stats['failed']}/{items_to_process}] 失败 - ID: {item_id}, 索引: {result['index']}")
    else:
        logger.info("使用单进程模式")
        client = APIClient(config['api_key'], config['model_id'], config['base_url'], config.get('timeout', 120))
        delay = config.get('request_delay', 1.0)

        with open(output_file, write_mode, encoding='utf-8') as out_f:
            for idx in indices_to_process:
                line = data_lines[idx].strip()
                if not line:
                    continue

                try:
                    item = json.loads(line)
                    item_id = item.get("id", f"unknown_{idx}")
                    query = item.get("query", "")
                    image_url = item.get("image_url")
                    item_params = item.get("param", {})

                    merged_params = {}
                    if config.get('extra_params'):
                        merged_params.update(config['extra_params'])
                    if item_params:
                        merged_params.update(item_params)

                    result, elapsed_time = client.call_api(query, image_url, merged_params)

                    result_data = {
                        "index": idx,
                        "id": item_id,
                        "query": query,
                        "param": merged_params,
                        "api_response": result,
                        "elapsed_time": round(elapsed_time, 3),
                        "timestamp": datetime.now().isoformat()
                    }

                    if image_url:
                        result_data["image_url"] = image_url

                    for key, value in item.items():
                        if key not in ['id', 'query', 'param']:
                            result_data[key] = value

                    if is_response_valid(result):
                        stats["success"] += 1
                        time_records.append({
                            'index': idx,
                            'id': item_id,
                            'elapsed_time': elapsed_time,
                            'success': True,
                            'timestamp': datetime.now().isoformat()
                        })
                        logger.info(f"[{stats['success']+stats['failed']}/{items_to_process}] 成功 - ID: {item_id}, 耗时: {elapsed_time:.3f}秒")
                    else:
                        stats["failed"] += 1
                        time_records.append({
                            'index': idx,
                            'id': item_id,
                            'elapsed_time': elapsed_time,
                            'success': False,
                            'timestamp': datetime.now().isoformat()
                        })
                        logger.error(f"[{stats['success']+stats['failed']}/{items_to_process}] 失败 - ID: {item_id}")

                    # 无论成功失败都逐行写入
                    out_f.write(json.dumps(result_data, ensure_ascii=False) + '\n')
                    out_f.flush()

                    if idx < indices_to_process[-1]:
                        time.sleep(delay)

                except Exception as e:
                    stats["failed"] += 1
                    logger.error(f"处理错误 (索引 {idx}): {e}")

    # 保存耗时统计
    save_time_stats(output_dir, time_records)

    # stats记录到日志
    stats["end_time"] = datetime.now().isoformat()
    logger.info("="*60)
    logger.info("爬取完成！")
    logger.info(f"模型: {stats['model']}")
    logger.info(f"总计: {stats['total']} 条")
    logger.info(f"成功: {stats['success']} 条")
    logger.info(f"失败: {stats['failed']} 条")
    logger.info(f"开始时间: {stats['start_time']}")
    logger.info(f"结束时间: {stats['end_time']}")
    logger.info(f"进程数: {stats['process_count']}")
    logger.info(f"断点续传: {stats['resumed']}")
    logger.info(f"结果已保存到: {output_file}")
    logger.info(f"耗时统计已保存到: {os.path.join(output_dir, 'crawled_time.txt')}")
    logger.info("="*60)

    return stats


def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description='通用第三方API模型效果爬取工具')
    parser.add_argument('--config', default='api_config.json', help='配置文件路径')
    parser.add_argument('--start', type=int, default=0, help='起始索引')
    parser.add_argument('--end', type=int, default=None, help='结束索引')
    parser.add_argument('--workers', type=int, default=None, help='进程数（默认自动）')
    parser.add_argument('--no-resume', action='store_true', help='不使用断点续传，从头开始')

    args = parser.parse_args()

    config = load_config(args.config)
    config['config_file'] = args.config

    process_data_file(
        config=config,
        start_index=args.start,
        end_index=args.end,
        max_workers=args.workers,
        resume=not args.no_resume
    )


if __name__ == "__main__":
    main()
