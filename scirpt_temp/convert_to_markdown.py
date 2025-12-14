#!/usr/bin/env python3
"""
将 pr_comments.json 转换为 Markdown 格式的漏洞报告技术文档
"""

import json
from pathlib import Path


def convert_to_markdown(input_json_path, output_md_path):
    """将 pr_comments.json 转换为 Markdown 文档"""
    
    # 读取 JSON 文件
    with open(input_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    # 生成 Markdown 内容
    md_lines = []
    
    # 遍历所有仓库
    for repo_name, cases in data.items():
        # 遍历每个 case
        for index, (case_key, case_data) in enumerate(cases.items(), 1):
            prlink = case_data.get("prlink", "")
            selected_tool = case_data.get("selected_tool", "")
            comments = case_data.get("comments", [])
            
            # 添加 PR 信息标题
            md_lines.append(f"# {repo_name}{index}")
            md_lines.append(case_key)
            md_lines.append("")
            
            # 如果没有评论，添加提示
            if not comments:
                md_lines.append("*该 PR 没有评论*")
                md_lines.append("")
                md_lines.append("---")
                md_lines.append("")
                continue
            
            # 遍历每个评论
            for idx, comment_data in enumerate(comments, 1):
                comment = comment_data.get("comment", "")
                diff = comment_data.get("diff", "")
                
                # 添加评论标题
                md_lines.append(f"## cmt{idx}")
                md_lines.append("")
                
                # 添加 diff（如果有）
                if diff:
                    md_lines.append("```diff")
                    md_lines.append(diff)
                    md_lines.append("```")
                    md_lines.append("")
                
                # 添加评论内容
                if comment:
                    md_lines.append(comment)
                    md_lines.append("")
            
            # 添加分隔线
            md_lines.append("---")
            md_lines.append("")
    
    # 写入 Markdown 文件
    with open(output_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    
    print(f"✓ 转换完成！")
    print(f"  输入文件: {input_json_path}")
    print(f"  输出文件: {output_md_path}")
    print(f"  总 PR 数: {sum(len(cases) for cases in data.values())}")


if __name__ == "__main__":
    # 设置文件路径
    script_dir = Path(__file__).parent
    input_json = script_dir / "pr_comments.json"
    output_md = script_dir / "vulnerability_report.md"
    
    # 检查输入文件是否存在
    if not input_json.exists():
        print(f"错误: 找不到输入文件 {input_json}")
        exit(1)
    
    # 执行转换
    convert_to_markdown(input_json, output_md)

