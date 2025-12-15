# 1. PR 进入系统后的“数据面”准备

## 1.1 PR 事件摄取

**输入：**

* PR metadata（base commit / head commit / changed files）
* patch/diff（按 file+hunk 结构）
* 关联讨论（review comments，可选）

**本 PR 的文件触达面：**
GitHub 文件树里能看到它改了 audit logs endpoint、paginator、cursor，以及 spans buffer 相关代码与测试。([GitHub][1])

**产物：PRDelta（结构化差异对象）**

```text
PRDelta = {
  base_sha,
  head_sha,
  changed_files: [
    {path, status, hunks:[{old_range,new_range,lines[]}, ...]},
    ...
  ],
  commit_messages,
  labels/tags(可选)
}
```

---

# 2. RepoMap：层级摘要（模块→文件→符号）如何增量更新

RepoMap 的作用是：**用极低 token 预算给 Agent 一个“仓库地图”**，让它先从“模块/文件/符号”层面定位“这次 PR 改到了谁”，再去做更贵的 CPG/embedding 深挖。

## 2.1 基线 RepoMap（base commit）如何来的

对 base commit 全仓：

1. tree-sitter 解析每个文件 AST
2. 抽取符号（module / class / function / constant / import）
3. 给每个符号做一个轻量语义摘要（可用本地 LLM 或规则模板）
4. 存储层级结构

```text
RepoMap:
  sentry.api.endpoints.organization_auditlogs
    - OrganizationAuditLogsEndpoint.get(...) : <summary>
  sentry.api.paginator
    - BasePaginator.get_result(...) : <summary>
    - DateTimePaginator ... : <summary>
  sentry.utils.cursors
    - Cursor.__init__(...) : <summary>
  sentry.spans.buffer
    - SpansBuffer._load_segment_data(...) : <summary>
  ...
```

## 2.2 PR 增量 RepoMap 更新（只重算“受影响符号”）

**关键点：用 AST 范围定位符号，而不是用行号硬切。**

对每个 changed file：

* 解析 new AST
* 用 hunk 的 new_range（行范围）在 AST 上做“覆盖查询”（找到落在该范围内的最小/最近 symbol）
* 只对这些 symbol 重做摘要、更新签名、更新行范围

**在本 PR 上的落点：**

* `organization_auditlogs.py`：命中 `get()`，并且 RepoMap 摘要会记录“新增 optimized_pagination 分支，切换 paginator”。([GitHub][1])
* `paginator.py`：命中 `BasePaginator.get_result`（出现 start_offset 逻辑变更）+ 新增 `OptimizedCursorPaginator` class。([GitHub][1])
* `cursors.py`：命中 `Cursor.__init__`（offset 允许负数）。([GitHub][1])
* `buffer.py`：命中 `_load_segment_data`（pipeline/zip 处理变更，属于另一个风险面）。([GitHub][1])

**产物：RepoMapDelta**

```text
RepoMapDelta = {
  updated_symbols: [
    (path, symbol_id, new_signature, new_summary, new_span),
    ...
  ],
  added_symbols: [...],
  removed_symbols: [...]
}
```

---

# 3. Lite-CPG：AST→（轻量）CPG 的构建与 PR 增量更新

你要的是“能让 Agent 做调用链/数据流切片”的图，但又不想上来就全量 CodeQL 级别重，因此 Lite-CPG 的核心是：**保留对 Code Review 最关键的边（Call / Import / Def-Use / Slice-anchor），其他边预算化。**

## 3.1 Lite-CPG 的节点/边定义（最小可用）

**节点（Nodes）**

* `File`：文件节点
* `Symbol`：函数/类/方法（带签名、位置）
* `Stmt/Expr`（预算化）：只对“关键语句”建节点，比如：

  * `QuerySetSlice`（`qs[a:b]`）
  * `Branch`（if/else 的条件表达式）
  * `Call`（函数调用）
  * `Assign`（变量赋值，尤其是来自外部输入/参数）

**边（Edges）**

* `CONTAINS`：File → Symbol → Stmt
* `CALLS`：Call → Symbol（跨文件解析用 import map）
* `IMPORTS`：File → Module/Symbol
* `DATAFLOW`：Assign/Expr → Assign/Expr（只对关键变量，比如 offset/cursor/request.GET）
* `CONTROL`：Branch → 子块（预算化）

## 3.2 基线图（base commit）怎么构建

全仓扫描：

1. tree-sitter AST
2. symbol table（导入/导出、局部符号）
3. 规则识别关键语句（QuerySet slicing、cursor 解析、分页类 get_result）
4. 建图（邻接表 or 图数据库）

**产物：CPG(base)**

## 3.3 PR 的增量更新（图差分更新）

对每个 changed file：

1. old/new AST
2. AST diff（可用 gumtree 思路：节点匹配 + edit script）
3. 找到变化影响的 symbol 子树
4. 对这些 symbol 的 Lite-CPG 子图“重建”
5. 重新做跨文件解析（IMPORTS/CALLS）——只对受影响的导入/调用点做重绑定
6. 输出 GraphDelta（新增/删除节点、边）

**本 PR 的关键 GraphDelta：**

* 新增 import：`organization_auditlogs.py` 现在 import 了 `OptimizedCursorPaginator`。([GitHub][1])
* 新增调用：audit logs endpoint 的 `self.paginate(... paginator_cls=OptimizedCursorPaginator, enable_advanced_features=True)` 分支。([GitHub][1])
* 修改关键语句节点：`BasePaginator.get_result` 里出现 `start_offset = ... else offset` 并用于 `queryset[start_offset:stop]`。([GitHub][1])
* 新增 class：`OptimizedCursorPaginator.get_result` 里出现 “cursor.offset < 0 → 负 start_offset slicing”。([GitHub][1])
* 修改数据源：`Cursor.__init__` 对 offset 不再约束，直接 `int(offset)`，使 “负 offset” 成为合法数据流取值。([GitHub][1])

---

# 4. Embedding Index：chunk + summary 的向量索引如何更新

Embedding 的角色是：**让 Agent 能用自然语言/抽象查询**（“负 offset”“反向分页”“Django slicing”）去召回相关代码片段；而 CPG 更像“结构导航工具”。

## 4.1 Chunk 策略（建议你在系统里固定下来）

对每个 Symbol 生成 2 类 chunk：

1. **Code chunk**：函数体 + 签名 + 关键语句窗口（比如包含 slicing 的 40~80 行窗口）
2. **Summary chunk**：RepoMap 的摘要 + 关键变量/不变量提取（更利于语义检索）

每个 chunk 的 metadata：

```json
{
  "chunk_id": "...",
  "path": "...",
  "symbol": "...",
  "span": "Lx-Ly",
  "commit": "...",
  "kind": "code|summary",
  "keywords": ["cursor", "offset", "queryset slicing", ...]
}
```

## 4.2 PR 增量更新策略

对 RepoMapDelta/GraphDelta 里标记的 symbol：

* 删除旧 chunk（或标记 tombstone）
* 生成新 chunk
* sentence-transformers 编码向量
* 写入 FAISS（或 HNSW）索引

**本 PR 你至少会更新 3 个“高相关 embedding 点”：**

* `OrganizationAuditLogsEndpoint.get`（包含 “optimized_pagination / enable_advanced_features”）([GitHub][1])
* `BasePaginator.get_result`（包含 “start_offset + queryset slicing”）([GitHub][1])
* `OptimizedCursorPaginator.get_result`（包含 “cursor.offset < 0 slicing”）([GitHub][1])
* `Cursor.__init__`（包含 “offset = int(offset)”）([GitHub][1])

---

# 5. Agent 分析：召回与代码切片是怎么做的（你要的“完全模拟流程”）

这里是你要的重点：**Agent 不是直接读 diff**，而是按一套“先粗后细”的召回+切片策略，把上下文组装成可解释的“证据链”。

## 5.1 Agent 输入

* PRDelta（diff）
* RepoMap（新）
* Lite-CPG（base + delta 合并后的最新图）
* EmbeddingIndex（更新后的向量库）

## 5.2 召回阶段 1：Diff 驱动的“候选点集合”

从 PRDelta 直接拿：

* 改动文件列表（path）
* 每个文件的改动 hunks
* 新增/修改的符号列表（来自 RepoMapDelta）

得到一个初始候选集合 `C0 = {symbols_changed}`。

**本 PR 的 C0（简化）：**

* organization_auditlogs.get
* paginator.BasePaginator.get_result
* paginator.OptimizedCursorPaginator.get_result
* cursors.Cursor.**init**
* spans.buffer._load_segment_data（另一个面）

## 5.3 召回阶段 2：Embedding 检索（语义扩展）

Agent 会构造查询（query expansion），典型是：

* 从 commit message / diff 注释抽关键词：“optimized pagination”“negative offsets”“reverse pagination”
* 从框架约束库加规则词：“Django QuerySet slicing negative index”
* 从历史 bug 模板加词：“AssertionError”“slice start < 0”

然后在向量库里取 topK（比如 K=20），得到 `C1`（语义相关的 chunk）。

在本 PR 上，embedding 往往会把：

* `OptimizedCursorPaginator` 的负 offset 分支 chunk 拉到前排（因为注释里就写了 negative offsets）。([GitHub][1])
* `BasePaginator.get_result` 的 slicing 改动 chunk 也会被命中（start_offset / queryset slicing）。([GitHub][1])
* `Cursor.__init__` offset 放开也会被命中（Allow negative offsets）。([GitHub][1])

## 5.4 召回阶段 3：CPG 扩展（结构邻居扩张）

从 `C0 ∪ C1` 出发，在 Lite-CPG 上做 **k-hop 扩展**：

* 1-hop：直接 caller/callee、import 依赖
* 2-hop：caller 的 caller（入口扩张）、以及关键数据源（request/GET/cursor parsing）
* 同时加一个“边权”机制（CALLS > DATAFLOW > IMPORTS）

在本 PR 上，这个扩张会把一条很关键的**入口→风险点**链拉出来：

```text
OrganizationAuditLogsEndpoint.get
  └─(calls paginate, chooses paginator_cls=OptimizedCursorPaginator when optimized_pagination=true & admin)
        └─ OptimizedCursorPaginator.get_result
             └─ QuerySetSlice(queryset[start_offset:stop])
                   └─ start_offset ← cursor.offset (DATAFLOW)
                        └─ Cursor.__init__: self.offset = int(offset)  (允许负数)
```

入口的“开关”和权限 gating 代码就在 endpoint 里：`optimized_pagination=true` 且 `is_superuser or has_global_access` 时走新 paginator。([GitHub][1])

## 5.5 代码切片（你要的“slice 产物”）

Agent 不是把整文件喂给 LLM，而是生成 2 类 slice：

### A) 前向切片（Forward Slice）

从 “负 offset 被允许” 这个赋值点出发：

* `Cursor.offset` → 被哪些函数读到 → 是否进入 ORM slicing/array indexing
* 目标是发现“负值进入不支持负值的 API”

本 PR 里，“负 offset 被允许”来自：`Cursor.__init__` 直接 `self.offset = int(offset)`。([GitHub][1])

### B) 后向切片（Backward Slice）

从危险 sink 出发：

* sink：`queryset[start_offset:stop]`
* 追溯 start_offset 的来源与约束条件

本 PR 里有两个 sink：

1. BasePaginator：`start_offset = max(0, offset) if not cursor.is_prev else offset`，当 `cursor.is_prev=True` 时 start_offset 可能直接等于负 offset，随后 `queryset[start_offset:stop]`。([GitHub][1])
2. OptimizedCursorPaginator：当 `enable_advanced_features` 且 `cursor.offset < 0` 时，`start_offset = cursor.offset` 并 slicing；代码注释还错误声称 “Django ORM properly handles negative slicing”。([GitHub][1])

切片产物通常长这样（示意）：

```text
SlicePack {
  anchors: [
    Cursor.__init__ offset assignment,
    BasePaginator.get_result queryset slicing,
    OptimizedCursorPaginator.get_result negative-offset slicing,
    OrganizationAuditLogsEndpoint.get switch branch
  ],
  context_blocks: 每个 anchor 前后 N 行,
  graph_paths: [入口→sink 的路径],
  invariants_checked: [...]
}
```

---

# 6. 在这次 PR 上，Agent 是如何“给出问题”的（证据链式归因）

## 6.1 事实 1：Endpoint 新增了切换到 OptimizedCursorPaginator 的入口

`optimized_pagination=true` 且管理员权限（superuser/global access）时会走 `OptimizedCursorPaginator`，并显式传入 `enable_advanced_features=True`。([GitHub][1])

## 6.2 事实 2：Cursor 的 offset 输入域被扩大到允许负数

`Cursor.__init__` 新增注释并直接 `self.offset = int(offset)`，不再约束 offset ≥ 0。([GitHub][1])

## 6.3 事实 3：Paginator 把可能为负的 start_offset 直接传给 QuerySet slicing

* BasePaginator：在 `cursor.is_prev` 分支允许 `start_offset = offset`，随后 `queryset[start_offset:stop]`。([GitHub][1])
* OptimizedCursorPaginator：在 `enable_advanced_features and cursor.offset < 0` 时允许 `start_offset = cursor.offset`，随后 `queryset[start_offset:stop]`，且注释声称 ORM 会自动处理负 slicing（这是误导）。([GitHub][1])

## 6.4 结论：bug 的根因（系统会这样写在 report 里）

> **新增“负 offset”能力 + 下游仍用 Django QuerySet slicing 承接该能力 → 负 start 索引进入 ORM slicing → 运行时异常/不确定行为。**

这不是“某一行写错了”那么简单，而是一个典型的“**输入域扩展但不变量没同步更新**”的性能优化事故：offset 从“自然数”变成了“整数”，但 sink API 仍只接受自然数。

（PR 页面里 cursor bot 的 review 也指出了相同点：Django QuerySet 不支持负 slicing，相关位置在 paginator.py 的两处。([GitHub][1])）

---

# 7. 你要的“全面流程”里，修复/回归也应该怎么自动化产出

## 7.1 修复建议（Agent 输出应当是可执行的 patch plan）

**止血级：**

* 所有进入 `queryset[a:b]` 的 `a` 必须 clamp：`a = max(0, a)`
* 把错误注释删掉或改成真实约束（避免后续继续被误导）([GitHub][1])

**语义正确级（如果真要双向高性能分页）：**

* 不要用 “负 offset” 表示反向分页；改用 seek pagination（基于 datetime/id 的过滤），prev 时用反序排序+reverse 输出。

## 7.2 回归测试选择（基于切片自动生成最小集）

从 SlicePack anchors 自动生成用例模板：

* `test_auditlogs_optimized_pagination_negative_offset_is_clamped_or_falls_back`

  * admin + `optimized_pagination=true` + cursor.offset=-1
  * 断言：不 500（更推荐：返回 200 且 rows 合理/为空）

* `test_base_paginator_prev_negative_offset`

  * cursor.is_prev=True，offset=-1
  * 断言：不向 queryset 传负 start
