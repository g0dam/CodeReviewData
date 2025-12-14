#!/usr/bin/env python3
"""
从 typical_prs.json 读取 PR 链接，使用 GitHub API 获取 PR 评论和对应的 diff
"""

import json
import re
import time
import requests
from pathlib import Path
from tqdm import tqdm

OUTPUT_JSON = Path(__file__).parent / "pr_comments.json"

# GitHub API 配置
GITHUB_API_BASE = "https://api.github.com"
# 如果需要认证，可以设置 GITHUB_TOKEN 环境变量
GITHUB_TOKEN = None  # 可以设置为环境变量或直接设置

# AI 工具标识（GitHub 上的 bot 名称）
AI_TOOL_BOTS = {
    "greptile": ["greptile", "greptile-bot", "greptile[bot]"],
    "copilot": ["github-actions", "copilot", "github-actions[bot]"],
    "coderabbit": ["coderabbitai", "coderabbit", "coderabbitai[bot]"],
    "cursor": ["cursor", "cursor-bot"],
    "graphite": ["graphite", "graphite-bot"],
}


def get_github_headers():
    """获取 GitHub API 请求头"""
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "PR-Comment-Fetcher"
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    return headers


def extract_repo_and_pr_number(pr_url):
    """从 PR URL 提取仓库名和 PR 编号"""
    # https://github.com/ai-code-review-evaluation/sentry-copilot/pull/1
    match = re.search(r'github\.com/([^/]+/[^/]+)/pull/(\d+)', pr_url)
    if match:
        repo = match.group(1)
        pr_number = match.group(2)
        return repo, pr_number
    return None, None


def fetch_pr_commits(repo, pr_number):
    """获取 PR 的所有 commits
    
    返回格式：
    {
        "head_commit": "abc123...",  # 最新的 commit SHA
        "all_commits": ["abc123...", "def456...", ...]  # 所有 commits 的 SHA 列表
    }
    """
    # 获取 PR 的所有 commits
    commits_url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}/commits"
    try:
        response = requests.get(commits_url, headers=get_github_headers())
        if response.status_code == 200:
            commits_data = response.json()
            # 提取所有 commit SHA
            all_commits = [commit.get("sha") for commit in commits_data if commit.get("sha")]
            # head commit 是列表中的最后一个（最新的）
            head_commit = all_commits[-1] if all_commits else None
            return {
                "head_commit": head_commit,
                "all_commits": all_commits
            }
        else:
            # 如果获取 commits 列表失败，尝试从 PR 详情获取 head commit
            pr_url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}"
            try:
                response = requests.get(pr_url, headers=get_github_headers())
                if response.status_code == 200:
                    pr_data = response.json()
                    head_sha = pr_data.get("head", {}).get("sha")
                    return {
                        "head_commit": head_sha,
                        "all_commits": [head_sha] if head_sha else []
                    }
            except:
                pass
            return {
                "head_commit": None,
                "all_commits": []
            }
    except Exception as e:
        tqdm.write(f"    获取 commits 失败: {e}")
        return {
            "head_commit": None,
            "all_commits": []
        }


def fetch_pr_comments_api(repo, pr_number, selected_tool):
    """使用 GitHub API 获取 PR 评论"""
    comments = []
    
    # 获取 PR 评论
    comments_url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}/comments"
    
    try:
        response = requests.get(comments_url, headers=get_github_headers())
        if response.status_code == 200:
            review_comments = response.json()
        elif response.status_code == 404:
            # PR 不存在或无权访问，静默返回
            return comments
        elif response.status_code == 403:
            # API 速率限制
            rate_limit_msg = response.headers.get("X-RateLimit-Remaining", "unknown")
            if rate_limit_msg == "0":
                reset_time = response.headers.get("X-RateLimit-Reset", "0")
                wait_time = max(0, int(reset_time) - int(time.time())) + 10
                tqdm.write(f"    API 速率限制，等待 {wait_time} 秒...")
                time.sleep(wait_time)
            return comments
        else:
            # 其他错误，静默处理
            return comments
    except Exception as e:
        print(f"    请求失败: {e}")
        return comments
    
    # 获取 PR review 评论
    reviews_url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}/reviews"
    try:
        response = requests.get(reviews_url, headers=get_github_headers())
        if response.status_code == 200:
            reviews = response.json()
        else:
            reviews = []
    except:
        reviews = []
    
    # 获取 issue 评论（PR 评论）
    issue_comments_url = f"{GITHUB_API_BASE}/repos/{repo}/issues/{pr_number}/comments"
    try:
        response = requests.get(issue_comments_url, headers=get_github_headers())
        if response.status_code == 200:
            issue_comments = response.json()
        else:
            issue_comments = []
    except:
        issue_comments = []
    
    # 获取文件变更（diff）
    files_url = f"{GITHUB_API_BASE}/repos/{repo}/pulls/{pr_number}/files"
    try:
        response = requests.get(files_url, headers=get_github_headers())
        if response.status_code == 200:
            files = response.json()
        else:
            files = []
    except:
        files = []
    
    # 构建文件 diff 映射
    file_diffs = {}
    for file_info in files:
        file_path = file_info.get("filename", "")
        patch = file_info.get("patch", "")
        if file_path and patch:
            file_diffs[file_path] = patch
    
    # 识别 AI 工具的标识
    bot_identifiers = AI_TOOL_BOTS.get(selected_tool, [selected_tool])
    
    # 处理行内评论（review comments）
    for comment in review_comments:
        user = comment.get("user", {})
        login = user.get("login", "").lower()
        
        # 检查是否是目标 AI 工具
        is_ai_tool = False
        for bot_id in bot_identifiers:
            if bot_id.lower() in login:
                is_ai_tool = True
                break
        
        if is_ai_tool:
            file_path = comment.get("path", "")
            line = comment.get("line")
            diff_hunk = comment.get("diff_hunk", "")
            body = comment.get("body", "")
            
            comments.append({
                "comment": body,
                "file_path": file_path,
                "line_number": line,
                "diff": diff_hunk,
                "author": login,
                "comment_type": "review_comment"
            })
    
    # 处理 review 评论
    for review in reviews:
        user = review.get("user", {})
        login = user.get("login", "").lower()
        
        is_ai_tool = False
        for bot_id in bot_identifiers:
            if bot_id.lower() in login:
                is_ai_tool = True
                break
        
        if is_ai_tool:
            body = review.get("body", "")
            if body:
                # 尝试关联文件 diff
                diff_content = None
                # 从 review body 中提取文件路径
                file_match = re.search(r'`([^`]+\.(py|js|ts|java|go|rb|rs|tsx|jsx))`', body)
                if file_match:
                    file_path = file_match.group(1)
                    if file_path in file_diffs:
                        diff_content = file_diffs[file_path]
                
                comments.append({
                    "comment": body,
                    "file_path": file_match.group(1) if file_match else None,
                    "line_number": None,
                    "diff": diff_content,
                    "author": login,
                    "comment_type": "review"
                })
    
    # 处理 issue 评论
    for comment in issue_comments:
        user = comment.get("user", {})
        login = user.get("login", "").lower()
        
        is_ai_tool = False
        for bot_id in bot_identifiers:
            if bot_id.lower() in login:
                is_ai_tool = True
                break
        
        if is_ai_tool:
            body = comment.get("body", "")
            if body:
                # 尝试关联文件 diff
                diff_content = None
                file_match = re.search(r'`([^`]+\.(py|js|ts|java|go|rb|rs|tsx|jsx))`', body)
                if file_match:
                    file_path = file_match.group(1)
                    if file_path in file_diffs:
                        diff_content = file_diffs[file_path]
                
                comments.append({
                    "comment": body,
                    "file_path": file_match.group(1) if file_match else None,
                    "line_number": None,
                    "diff": diff_content,
                    "author": login,
                    "comment_type": "issue_comment"
                })
    
    return comments


def save_results(results):
    """保存结果到 JSON 文件"""
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)


def load_existing_results():
    """加载已存在的结果（用于断点续传）"""
    if OUTPUT_JSON.exists():
        try:
            with open(OUTPUT_JSON, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            tqdm.write(f"  警告：无法读取已存在的结果文件: {e}")
            return {}
    return {}


def find_case_by_prlink(results, repo_name, prlink):
    """根据 repo_name 和 prlink 查找已处理的 case"""
    if repo_name not in results:
        return None
    
    # 在 results[repo_name] 中查找 prlink 匹配的 case
    for case_key, case_data in results[repo_name].items():
        if case_data.get("prlink") == prlink:
            return case_key, case_data
    return None


def is_case_processed(results, repo_name, prlink):
    """检查某个 case（通过 prlink）是否已经处理过"""
    found = find_case_by_prlink(results, repo_name, prlink)
    if found:
        case_key, case_data = found
        # 检查是否有必要字段（comments 字段存在即认为已处理）
        if "comments" in case_data:
            return True
    return False


def process_all_prs():
    """处理所有 PR，支持断点续传和增量保存"""
    # 读取 typical_prs.json
    typical_prs_path = Path(__file__).parent / "typical_prs.json"
    with open(typical_prs_path, "r", encoding="utf-8") as f:
        typical_prs = json.load(f)
    
    # 加载已存在的结果（断点续传）
    results = load_existing_results()
    
    # 统计总任务数和已完成任务数
    total_tasks = sum(len(cases) for cases in typical_prs.values())
    
    # 统计已完成任务数：只统计实际存在于results中且有comments字段的case
    # 确保统计逻辑正确：遍历typical_prs，检查每个case是否在results中已处理
    completed_tasks = 0
    for repo_name, cases in typical_prs.items():
        for case_data in cases.values():
            prlink = case_data["prlink"]
            # 检查该case是否已处理
            found = find_case_by_prlink(results, repo_name, prlink)
            if found:
                case_key, existing_case_data = found
                # 只有存在comments字段才认为已处理
                if "comments" in existing_case_data:
                    completed_tasks += 1
    
    # 调试信息：打印统计结果
    tqdm.write(f"\n统计信息: 总任务数={total_tasks}, 已完成={completed_tasks}, 待处理={total_tasks - completed_tasks}\n")
    
    # 创建进度条
    pbar = tqdm(total=total_tasks, initial=completed_tasks, desc="处理 PR", unit="PR")
    
    # 遍历所有仓库和 case
    for repo_name, cases in typical_prs.items():
        # 确保仓库在 results 中存在
        if repo_name not in results:
            results[repo_name] = {}
        
        for case_key, case_data in cases.items():
            pr_url = case_data["prlink"]
            selected_tool = case_data["selected_tool"]
            
            # 检查是否已经处理过（通过 prlink 查找）
            found = find_case_by_prlink(results, repo_name, pr_url)
            if found:
                existing_case_key, existing_case_data = found
                # 如果已处理过（有 comments 字段），跳过
                # 注意：不需要更新进度条，因为已完成的任务已经在初始值中计算了
                if "comments" in existing_case_data:
                    continue
                # 如果存在但未完成，使用已存在的 case_key（保持一致性）
                case_key = existing_case_key
            
            # 更新进度条描述
            pbar.set_description(f"处理 {repo_name[:10]}...")
            
            # 提取仓库名和 PR 编号
            repo, pr_number = extract_repo_and_pr_number(pr_url)
            if not repo:
                pbar.write(f"  ✗ {repo_name} - {case_key[:50]}... 无法解析 PR URL")
                pbar.update(1)
                continue
            
            # 获取 PR 的所有 commits
            commits_info = fetch_pr_commits(repo, pr_number)
            
            # 添加延迟避免速率限制（未认证用户：60请求/小时）
            # 增加到 5 秒，减少 API 速率限制的风险
            time.sleep(5)
            
            # 使用 GitHub API 获取评论
            comments = fetch_pr_comments_api(repo, pr_number, selected_tool)
            
            # 添加延迟避免速率限制
            time.sleep(5)
            
            # 保存结果
            results[repo_name][case_key] = {
                "prlink": pr_url,
                "selected_tool": selected_tool,
                "rightorfalse": case_data["rightorfalse"],
                "head_commit": commits_info["head_commit"],  # 最新的 commit SHA
                "all_commits": commits_info["all_commits"],  # 所有 commits 的列表
                "commit_count": len(commits_info["all_commits"]),  # commits 数量
                "comments": comments,
                "comment_count": len(comments)
            }
            
            # 立即保存到文件（增量保存）
            save_results(results)
            
            # 更新进度条
            pbar.set_postfix({
                "repo": repo_name[:8],
                "comments": len(comments)
            })
            pbar.update(1)
    
    pbar.close()
    
    print(f"\n✓ 数据已保存到: {OUTPUT_JSON}\n")
    
    # 打印统计
    total_cases = 0
    total_comments = 0
    print("=" * 60)
    print("统计信息")
    print("=" * 60)
    for repo_name, cases in results.items():
        repo_cases = len(cases)
        repo_comments = sum(case.get("comment_count", 0) for case in cases.values())
        total_cases += repo_cases
        total_comments += repo_comments
        print(f"{repo_name:15} {repo_cases:3} cases, {repo_comments:4} comments")
    
    print("-" * 60)
    print(f"{'总计':15} {total_cases:3} cases, {total_comments:4} comments")
    print("=" * 60)


if __name__ == "__main__":
    process_all_prs()
