# 知识查询工具

使用 `src/tools/knowledge_query.py` 查询分支知识库：

```bash
python src/tools/knowledge_query.py --type pattern --limit 10
python src/tools/knowledge_query.py --search "JWT"
```

知识存储在 SQLite `branch_knowledge` 表中，类型包括 `pattern` 与 `anti-pattern`。
