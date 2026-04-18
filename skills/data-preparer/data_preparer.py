#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据准备工具 - 将数据文件与Prompt模版结合生成标准爬取数据
"""

import json
import re
import argparse
import os
from typing import Dict, List, Optional, Tuple
from pathlib import Path


class FileTypeDetector:
    """文件类型检测器"""

    @staticmethod
    def detect_file_type(file_path: str) -> str:
        """
        检测文件类型
        返回: 'template', 'raw_data', 'crawled_results', 'unknown'
        """
        if not os.path.exists(file_path):
            return 'unknown'

        ext = Path(file_path).suffix.lower()

        # Markdown文件通常是模版
        if ext == '.md':
            return 'template'

        # JSON文件需要进一步判断
        if ext in ['.json', '.jsonl']:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    first_line = f.readline().strip()

                    if first_line:
                        data = json.loads(first_line)

                        # 爬取结果文件特征
                        if isinstance(data, dict) and 'results' in data and 'stats' in data:
                            return 'crawled_results'

                        # 原始数据文件
                        if isinstance(data, dict):
                            return 'raw_data'

            except json.JSONDecodeError:
                pass

        return 'unknown'


class PromptTemplate:
    """Prompt模版处理器"""

    def __init__(self, template_path: str):
        self.template_path = template_path
        self.template_content = self._load_template()
        self.variables = self._extract_variables()

    def _load_template(self) -> str:
        """加载模版内容"""
        with open(self.template_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _extract_variables(self) -> List[str]:
        """提取模版中的变量名（仅匹配单行、不含引号和换行的合法变量名）"""
        pattern = r'\{([^}\n"\']+)\}'
        return list(set(re.findall(pattern, self.template_content)))

    def fill(self, data: Dict[str, str], item_id: str = '') -> Tuple[str, List[str]]:
        """填充模版变量，返回(填充结果, 未匹配��变量列表)"""
        result = self.template_content
        for key, value in data.items():
            placeholder = f'{{{key}}}'
            result = result.replace(placeholder, str(value))

        # 检查是否有未被填充的变量，替换为空并记录
        unfilled = []
        for var in self.variables:
            placeholder = f'{{{var}}}'
            if placeholder in result:
                unfilled.append(var)
                result = result.replace(placeholder, '空')

        return result, unfilled


class DataPreparer:
    """数据准备器"""

    def __init__(self, template_path: str, output_path: str):
        self.template = PromptTemplate(template_path)
        self.output_path = output_path
        self.results = []

    def load_raw_data(self, data_path: str) -> List[Dict]:
        """加载原始数据文件"""
        data = []
        with open(data_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    data.append(json.loads(line))
        return data

    def load_crawled_results(self, crawled_path: str) -> List[Dict]:
        """加载爬取结果文件"""
        with open(crawled_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        results = []
        for item in data.get('results', []):
            content = ''
            try:
                # 提取 message.content - 支持两种路径
                api_resp = item.get('api_response', {})
                if 'data' in api_resp:
                    # 新格式: api_response.data.choices[0].message.content
                    content = api_resp['data']['choices'][0]['message']['content']
                else:
                    # 旧格式: api_response.choices[0].message.content
                    content = api_resp['choices'][0]['message']['content']
            except (KeyError, IndexError, TypeError):
                content = '[提取失败]'

            results.append({
                'index': item.get('index', 0),
                'id': item.get('id', ''),
                'crawled_content': content
            })
        return results

    def _warn_unfilled(self, unfilled: List[str], item_id: str, idx: int) -> None:
        """对未匹配的变量发出告警（只在首次出现时告警）"""
        if unfilled:
            if not hasattr(self, '_warned_vars'):
                self._warned_vars = set()
            new_vars = [v for v in unfilled if v not in self._warned_vars]
            if new_vars:
                self._warned_vars.update(new_vars)
                print(f'[警告] 第{idx+1}条(ID: {item_id}): 模版变量 {new_vars} 在数据中无对应字段，已替换为空')

    def prepare_data_only(self, raw_data: List[Dict]) -> None:
        """仅使用原始数据"""
        for idx, item in enumerate(raw_data):
            item_id = item.get('id', f'{idx:04d}')
            filled_prompt, unfilled = self.template.fill(item, item_id)
            self._warn_unfilled(unfilled, item_id, idx)
            # 保留原始数据的所有字段，并添加query
            result = item.copy()
            result['query'] = filled_prompt
            self.results.append(result)

    def prepare_crawled_only(self, crawled_data: List[Dict]) -> None:
        """仅使用爬取结果"""
        for idx, item in enumerate(crawled_data):
            item_id = item.get('id', f"{item['index']:04d}")
            filled_prompt, unfilled = self.template.fill({'爬取结果': item['crawled_content']}, item_id)
            self._warn_unfilled(unfilled, item_id, idx)
            self.results.append({
                'id': item_id,
                'query': filled_prompt
            })

    def prepare_combined(self, raw_data: List[Dict], crawled_data: List[Dict]) -> None:
        """组合原始数据和爬取结果"""
        for idx, (raw_item, crawled_item) in enumerate(zip(raw_data, crawled_data)):
            # 合并数据
            combined = raw_item.copy()
            combined['爬取结果'] = crawled_item['crawled_content']

            item_id = raw_item.get('id', f'{idx:04d}')
            filled_prompt, unfilled = self.template.fill(combined, item_id)
            self._warn_unfilled(unfilled, item_id, idx)
            self.results.append({
                'id': item_id,
                'query': filled_prompt
            })

    def save(self) -> None:
        """保存结果"""
        with open(self.output_path, 'w', encoding='utf-8') as f:
            for item in self.results:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')

        print(f'[完成] 生成 {len(self.results)} 条数据 -> {self.output_path}')


def main():
    parser = argparse.ArgumentParser(description='数据准备工具')
    parser.add_argument('--template', type=str, help='Prompt模版文件路径')
    parser.add_argument('--data', type=str, help='原始数据文件路径')
    parser.add_argument('--crawled', type=str, help='爬取结果文件路径')
    parser.add_argument('--files', nargs='+', help='自动识别的文件列表')
    parser.add_argument('--output', type=str, required=True, help='输出文件路径')

    args = parser.parse_args()

    # 自动识别模式
    if args.files:
        template_file = None
        data_file = None
        crawled_file = None

        for file_path in args.files:
            file_type = FileTypeDetector.detect_file_type(file_path)
            print(f'[识别] {file_path} -> {file_type}')

            if file_type == 'template':
                template_file = file_path
            elif file_type == 'raw_data':
                data_file = file_path
            elif file_type == 'crawled_results':
                crawled_file = file_path

        args.template = template_file
        args.data = data_file
        args.crawled = crawled_file

    # 验证必需文件
    if not args.template:
        print('[错误] 必须提供Prompt模版文件')
        return

    if not args.data and not args.crawled:
        print('[错误] 必须提供至少一个数据文件（原始数据或爬取结果）')
        return

    # 创建数据准备器
    preparer = DataPreparer(args.template, args.output)

    # 加载数据
    raw_data = None
    crawled_data = None

    if args.data:
        raw_data = preparer.load_raw_data(args.data)
        print(f'[加载] 原始数据: {len(raw_data)} 条')

    if args.crawled:
        crawled_data = preparer.load_crawled_results(args.crawled)
        print(f'[加载] 爬取结果: {len(crawled_data)} 条')

    # 处理数据
    if raw_data and crawled_data:
        print('[处理] 组合模式: 原始数据 + 爬取结果')
        preparer.prepare_combined(raw_data, crawled_data)
    elif raw_data:
        print('[处理] 原始数据模式')
        preparer.prepare_data_only(raw_data)
    elif crawled_data:
        print('[处理] 爬取结果模式')
        preparer.prepare_crawled_only(crawled_data)

    # 保存结果
    preparer.save()


if __name__ == '__main__':
    main()
