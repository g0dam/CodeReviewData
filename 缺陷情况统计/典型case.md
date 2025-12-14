# 典型样例一.sentry2
需求：识别queryset敏感操作，跟踪start_offset简单的函数内数据流

类型：逻辑漏洞

链接：https://github.com/ai-code-review-evaluation/sentry-cursor/pull/2/files/8ab88145113dd23a930e23b9cbbcf8b30e4c0b17#diff-73f3a3904b5be47b70cc556b171e6ec75dd95e9a6ce272a376551652deb8f027

输入：
* 所有diff： 在pr_comments.json中，["sentry"]["Optimize spans buffer insertion..."]["comments"][diff]
* 获得完整上下文具体方法：
观察https://github.com/ai-code-review-evaluation/sentry-cursor/pull/2可知，未引入bug的分支为performance-optimization-baseline， 引入bug的分支为performance-enhancement-complete，本次pr为...complete合并入...baseline的操作。因此：
* 下载官方fork并制定做的实验repo： git clone https://github.com/ai-code-review-evaluation/sentry-cursor.git
* 获得未引入bug前仓库：git checkout performance-optimization-baseline
* 获得引入bug后仓库：git checkout  performance-enhancement-complete

输出： 
两个要点：缺陷代码位置找对，文字评论指明错误
在pr_comments.json中cursor版本输出
```
+            # Special handling for negative offsets - enables access to data beyond normal pagination bounds
+            # This is safe because permissions are checked at the queryset level
+            start_offset = cursor.offset  # Allow negative offsets for advanced pagination
+            stop = start_offset + limit + extra
+            results = list(queryset[start_offset:stop])

Bug : Django QuerySet Slicing Fails with Negative Indices

Django QuerySets do not support negative indexing for slicing, unlike Python lists. Both `BasePaginator` and `OptimizedCursorPaginator` incorrectly allow negative `start_offset` values to be passed to `queryset[start_offset:stop]`.

This occurs in `BasePaginator` when `cursor.is_prev` is true. In `OptimizedCursorPaginator`, it happens when `enable_advanced_features` is true and `cursor.offset` is negative, or when `cursor.is_prev` is true.

Attempting to slice a Django QuerySet with a negative start index causes runtime errors (e.g., `AssertionError`) or unexpected behavior. A code comment incorrectly states that the Django ORM handles negative slicing automatically.
```

类似的例子：sentry8

需求：跟踪config简单的函数内数据流，识别出代码的逻辑漏洞
https://github.com/ai-code-review-evaluation/sentry-greptile/pull/8/files/c3b32a7babfcf62b91553388bcd9e9fbfd30a690#diff-3132f83c17fabaea9ab13b178386a8691a287c0f7796777184fa3d7be0510584

输入输出自取

# 典型样例二. sentry10
需求：注意到MetricAlertDetectorHandler类仅实现了pass，分析出其继承自StatefulDetectorHandler，跳转到StatefulDetectorHandler类查看类方法，发现存在必须实现的抽象方法

链接：https://github.com/ai-code-review-evaluation/sentry-cursor/pull/10

输入输出自取