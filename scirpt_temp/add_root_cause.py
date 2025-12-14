#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
脚本功能：将缺陷类型.json中的根因和分类信息补充到vulnerability_report.md文件中
"""

import json
import re
from pathlib import Path

def load_defect_types(json_path):
    """加载缺陷类型JSON文件"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def process_markdown(md_path, defect_types, output_path=None):
    """处理markdown文件，在标题下添加根因和分类信息"""
    if output_path is None:
        output_path = md_path
    
    # 读取markdown文件
    with open(md_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # 匹配标题的正则表达式，如 # sentry1, # cal.com1 等
    title_pattern = re.compile(r'^#\s+([a-z.]+)(\d+)$')
    
    new_lines = []
    i = 0
    
    while i < len(lines):
        line = lines[i]
        new_lines.append(line)
        
        # 检查是否是标题行
        match = title_pattern.match(line.strip())
        if match:
            prefix = match.group(1)  # 如 sentry, cal.com, discourse 等
            number = match.group(2)  # 如 1, 2, 3 等
            
            # 构建缺陷ID，注意cal.com需要特殊处理
            defect_id = f"{prefix}{number}"
            
            # 查找对应的缺陷信息
            if defect_id in defect_types:
                defect_info = defect_types[defect_id]
                root_cause = defect_info.get('root_cause', '')
                category = defect_info.get('category', '')
                
                # 在标题下一行插入根因和分类信息
                # 格式：**根因：** xxx\n**分类：** xxx\n
                if root_cause or category:
                    new_lines.append('\n')
                    if root_cause:
                        new_lines.append(f"**根因：** {root_cause}\n")
                    if category:
                        new_lines.append(f"**分类：** {category}\n")
                    new_lines.append('\n')
        
        i += 1
    
    # 写入输出文件
    with open(output_path, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    
    print(f"处理完成！已保存到: {output_path}")

def main():
    import sys
    
    # 文件路径
    base_dir = Path(__file__).parent
    json_path = base_dir / '缺陷类型.json'
    
    # 支持命令行参数指定markdown文件
    if len(sys.argv) > 1:
        md_path = Path(sys.argv[1])
        if not md_path.is_absolute():
            md_path = base_dir / md_path
    else:
        # 默认处理 vulnerability_report.md
        md_path = base_dir / 'vulnerability_report.md'
    
    # 检查文件是否存在
    if not json_path.exists():
        print(f"错误：找不到文件 {json_path}")
        return
    
    if not md_path.exists():
        print(f"错误：找不到文件 {md_path}")
        return
    
    # 加载缺陷类型数据
    print("正在加载缺陷类型数据...")
    defect_types = load_defect_types(json_path)
    print(f"已加载 {len(defect_types)} 个缺陷类型")
    
    # 处理markdown文件
    print(f"正在处理markdown文件: {md_path}")
    process_markdown(md_path, defect_types)
    
    print("完成！")

if __name__ == '__main__':
    main()



