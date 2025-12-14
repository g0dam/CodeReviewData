#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统计排查计划JSON文件中的缺陷类型和工具使用情况
"""

import json
from collections import Counter
from pathlib import Path


def analyze_plan_json(json_file_path):
    """
    分析排查计划JSON文件，统计缺陷类型和工具使用次数
    
    Args:
        json_file_path: JSON文件路径
        
    Returns:
        tuple: (category_counts, toolname_counts)
    """
    # 读取JSON文件
    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # 统计缺陷类型
    category_counter = Counter()
    
    # 统计工具使用次数
    toolname_counter = Counter()
    
    # 遍历所有条目
    for item_key, item_data in data.items():
        # 统计缺陷类型
        if 'category' in item_data:
            category = item_data['category']
            category_counter[category] += 1
        
        # 统计工具使用次数
        if 'plan' in item_data:
            plan = item_data['plan']
            # 遍历plan中的所有步骤（Step1, Step2, ...）
            for step_key, step_data in plan.items():
                if isinstance(step_data, dict) and 'toolname' in step_data:
                    toolname = step_data['toolname']
                    toolname_counter[toolname] += 1
    
    return category_counter, toolname_counter


def print_statistics(category_counts, toolname_counts):
    """
    打印统计结果
    
    Args:
        category_counts: 缺陷类型计数器
        toolname_counts: 工具使用次数计数器
    """
    print("=" * 60)
    print("缺陷类型统计")
    print("=" * 60)
    print(f"{'缺陷类型':<20} {'数量':<10} {'占比':<10}")
    print("-" * 60)
    
    total_categories = sum(category_counts.values())
    for category, count in category_counts.most_common():
        percentage = (count / total_categories * 100) if total_categories > 0 else 0
        print(f"{category:<20} {count:<10} {percentage:>6.2f}%")
    
    print(f"\n总计: {total_categories} 个缺陷")
    
    print("\n" + "=" * 60)
    print("工具使用次数统计")
    print("=" * 60)
    print(f"{'工具名称':<30} {'使用次数':<10} {'占比':<10}")
    print("-" * 60)
    
    total_tools = sum(toolname_counts.values())
    for toolname, count in toolname_counts.most_common():
        percentage = (count / total_tools * 100) if total_tools > 0 else 0
        print(f"{toolname:<30} {count:<10} {percentage:>6.2f}%")
    
    print(f"\n总计: {total_tools} 次工具使用")


def main():
    """主函数"""
    # 默认JSON文件路径
    json_file = Path(__file__).parent / "排查计划.json"
    
    # 如果文件不存在，尝试使用绝对路径
    if not json_file.exists():
        json_file = Path("/Users/wangyue/Code/codereview/gt/排查计划.json")
    
    if not json_file.exists():
        print(f"错误: 找不到文件 {json_file}")
        return
    
    print(f"正在分析文件: {json_file}\n")
    
    # 分析JSON文件
    category_counts, toolname_counts = analyze_plan_json(json_file)
    
    # 打印统计结果
    print_statistics(category_counts, toolname_counts)
    
    # 可选：保存结果到JSON文件
    output_file = json_file.parent / "统计结果.json"
    result = {
        "缺陷类型统计": dict(category_counts),
        "工具使用次数统计": dict(toolname_counts),
        "总计": {
            "缺陷数量": sum(category_counts.values()),
            "工具使用总次数": sum(toolname_counts.values())
        }
    }
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"\n统计结果已保存到: {output_file}")


if __name__ == "__main__":
    main()
