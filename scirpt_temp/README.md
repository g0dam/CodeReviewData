# Greptile Benchmarks 数据抓取工具

本目录包含用于从 [Greptile Benchmarks](https://www.greptile.com/benchmarks) 页面抓取和解析 AI 代码审查工具评估数据的脚本和数据集。

## 目录结构

```
gt/
├── README.md                 # 本文件
├── scrape_benchmarks.py      # 数据抓取和解析脚本
├── fetch_pr_comments.py      # 从GitHub API获取PR评论和commit信息
├── requirements.txt          # Python 依赖包
├── typical_prs.json         # PR链接数据集（从greptile_benchmarks.json转换）
├── pr_comments.json         # PR评论和commit数据（从GitHub API获取）
├── greptile_benchmarks.json  # 抓取的数据集（JSON格式）
└── html_pages/              # 保存的网页HTML文件
    ├── sentry.html
    ├── cal.com.html
    ├── discourse.html
    ├── grafana.html
    └── keycloak.html
```

## 功能说明

### 主要功能

#### scrape_benchmarks.py

1. **网页数据抓取**：使用 Playwright 自动化浏览器，访问 Greptile Benchmarks 页面，等待动态内容加载完成后保存每个仓库的 HTML 页面。

2. **数据解析**：使用 BeautifulSoup 解析保存的 HTML 文件，提取：
   - PR 描述和问题描述
   - 每个工具的 PR 链接
   - 是否成功捕获到 bug（通过检查 SVG 图标判断）

3. **数据完整性检查**：自动检测数据是否完整（每个工具应有 10 条记录），不完整时自动重新解析。

#### fetch_pr_comments.py

1. **PR评论获取**：从 GitHub API 获取每个 PR 的评论信息，包括：
   - Review comments（行内评论）
   - Review summaries（PR总结评论）
   - Issue comments（PR讨论评论）

2. **Commit信息获取**：获取 PR 的所有 commits 信息：
   - Head commit（最新commit SHA）
   - All commits（所有commits的SHA列表）
   - Commit count（commits数量）

3. **AI工具评论过滤**：只保留指定 AI 工具的评论（通过 bot 用户名识别）

4. **断点续传**：支持中断后继续处理，自动跳过已处理的 PR

5. **增量保存**：每处理完一个 PR 立即保存，避免数据丢失

6. **API速率限制处理**：自动处理 GitHub API 速率限制，增加请求间隔避免触发限制

### 工作流程

脚本采用两步式设计，避免重复请求网页：

1. **第一步：保存 HTML**（仅在 HTML 文件不存在时执行）
   - 访问 https://www.greptile.com/benchmarks
   - 依次点击每个仓库标签（Sentry, Cal.com, Discourse, Grafana, Keycloak）
   - 等待表格动态加载完成（检测 GitHub 链接出现）
   - 保存 HTML 到 `html_pages/` 目录

2. **第二步：解析 HTML**
   - 读取保存的 HTML 文件
   - 解析 div 模拟的表格结构
   - 提取数据并更新 JSON 文件

## 数据集说明

### 数据来源

数据来自 Greptile 官方发布的 AI 代码审查工具评估报告，评估了 5 个工具在 5 个开源仓库中的表现。

### 数据集结构

- **仓库数量**：5 个
  - Sentry (Python)
  - Cal.com (TypeScript)
  - Discourse (Ruby)
  - Grafana (Go)
  - Keycloak (Java)

- **评估工具**：5 个
  - Greptile
  - Copilot (GitHub Copilot)
  - CodeRabbit
  - Cursor
  - Graphite

- **每个仓库的测试用例**：10 个真实的 bug-fix PR

### JSON 数据结构

#### greptile_benchmarks.json / typical_prs.json

```json
{
  "仓库名": {
    "PR描述_问题描述": {
      "prlink": "GitHub PR链接",
      "selected_tool": "工具名",
      "rightorfalse": true/false  // true表示工具成功捕获到bug
    }
  }
}
```

#### pr_comments.json

```json
{
  "仓库名": {
    "PR描述_问题描述": {
      "prlink": "GitHub PR链接",
      "selected_tool": "工具名",
      "rightorfalse": true/false,
      "head_commit": "最新commit SHA",
      "all_commits": ["commit1", "commit2", ...],  // 所有commits的SHA列表
      "commit_count": 2,  // commits数量
      "comments": [
        {
          "comment": "评论内容",
          "file_path": "文件路径",
          "line_number": 123,  // 行号（如果是行内评论）
          "diff": "diff内容",
          "author": "bot用户名",
          "comment_type": "review_comment" | "review" | "issue_comment"
        }
      ],
      "comment_count": 4  // 评论数量
    }
  }
}
```

### 数据统计

- **总仓库数**：5
- **总工具数**：5
- **每个仓库的测试用例数**：10
- **总数据条目**：5 × 5 × 10 = 250 条

## 使用方法

### 环境准备

1. 安装 Python 依赖：
```bash
pip install -r requirements.txt
```

2. 安装 Playwright 浏览器驱动：
```bash
playwright install chromium
```

### 运行脚本

#### 1. 抓取基准数据

```bash
python scrape_benchmarks.py
```

脚本会自动：
- 检查 HTML 文件是否存在，不存在则抓取
- 检查 JSON 数据是否完整，不完整则重新解析
- 更新 `greptile_benchmarks.json` 文件

#### 2. 获取PR评论数据

```bash
python fetch_pr_comments.py
```

脚本会：
- 从 `typical_prs.json` 读取 PR 链接
- 使用 GitHub API 获取每个 PR 的评论和 commit 信息
- 自动跳过已处理的 PR（断点续传）
- 每处理完一个 PR 立即保存到 `pr_comments.json`
- 显示处理进度和统计信息

**注意事项**：
- 未认证用户：GitHub API 限制为 60 请求/小时，脚本会自动增加请求间隔（5秒）
- 建议设置 `GITHUB_TOKEN` 环境变量以提高速率限制（5000 请求/小时）
- 脚本支持中断后继续，已处理的数据不会丢失

**设置 GitHub Token**（可选）：
```bash
export GITHUB_TOKEN=your_github_token
python fetch_pr_comments.py
```

### 强制重新抓取

如果需要强制重新抓取 HTML（例如网页更新了），删除 `html_pages/` 目录下的 HTML 文件即可：

```bash
rm html_pages/*.html
python scrape_benchmarks.py
```

## 数据字段说明

- **prlink**：指向 GitHub PR 的链接，可以查看具体的代码审查结果
- **rightorfalse**：
  - `true`：工具成功捕获到该 bug（在 PR 中明确指出了问题代码并解释了影响）
  - `false`：工具未捕获到该 bug

## 注意事项

### scrape_benchmarks.py

1. **网页结构变化**：如果 Greptile 网站更新了页面结构，可能需要更新解析逻辑。

2. **动态内容**：脚本会等待动态内容加载完成后再保存 HTML，确保数据完整。

3. **数据完整性**：脚本会自动检查每个工具是否有 10 条数据，不完整时会重新解析。

4. **网络请求**：首次运行需要访问网页，后续运行会直接使用保存的 HTML 文件，避免重复请求。

### fetch_pr_comments.py

1. **API速率限制**：
   - 未认证用户：60 请求/小时，脚本会自动增加请求间隔（5秒）
   - 认证用户：5000 请求/小时，建议设置 `GITHUB_TOKEN` 环境变量
   - 如果触发速率限制，脚本会自动等待并重试

2. **断点续传**：
   - 脚本支持中断后继续处理
   - 已处理的 PR 会自动跳过（通过 `repo + prlink` 组合判断）
   - 每处理完一个 PR 立即保存，避免数据丢失

3. **数据匹配**：
   - 使用 `repo + prlink` 作为唯一标识，而不是 `case_key`（commit message组合）
   - 这样可以确保即使 `case_key` 在不同运行间有变化，也能正确识别已处理的 PR

4. **处理时间**：
   - 每个 PR 需要约 10 秒（包括 API 请求和延迟）
   - 50 个 PR 大约需要 8-10 分钟（未认证）或更短（认证用户）

## 依赖包

### scrape_benchmarks.py
- `playwright`：用于自动化浏览器操作
- `beautifulsoup4`：用于解析 HTML

### fetch_pr_comments.py
- `requests`：用于调用 GitHub API
- `tqdm`：用于显示进度条

## 更新历史

### scrape_benchmarks.py
- 初始版本：支持 5 个仓库的数据抓取和解析
- 修复：改进数据行查找逻辑，确保能正确解析所有 10 条数据

### fetch_pr_comments.py
- 初始版本：支持从 GitHub API 获取 PR 评论和 commit 信息
- 功能增强：
  - 支持获取所有 commits（不仅仅是 head commit）
  - 实现断点续传功能，支持中断后继续处理
  - 实现增量保存，每处理完一个 PR 立即保存
  - 增加请求间隔（5秒），避免触发 API 速率限制
  - 修复进度条统计逻辑，确保显示正确的处理进度

## 参考链接

- [Greptile Benchmarks 页面](https://www.greptile.com/benchmarks)
- [评估数据集仓库](https://github.com/ai-code-review-evaluation)
