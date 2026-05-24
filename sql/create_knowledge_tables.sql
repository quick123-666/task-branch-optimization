-- Task Branch Optimization v2.0 - 数据库表结构
-- 创建时间: 2026-05-22
-- 状态: 方案设计完成，未开工

-- 知识库表 (失败教训 + 成功模式)
CREATE TABLE IF NOT EXISTS branch_knowledge (
  id TEXT PRIMARY KEY,
  knowledge_type TEXT NOT NULL,       -- 'pattern' | 'anti-pattern'
  content TEXT NOT NULL,              -- 完整内容
  confidence REAL NOT NULL,           -- 置信度 (0-1)
  source_task_id TEXT,                -- 来自哪个任务
  source_branch_id TEXT,              -- 来自哪个分支
  tags TEXT,                          -- JSON: ["authentication", "jwt"]
  embedding TEXT,                     -- JSON: [0.1, 0.2, ...] (1536维)
  used_count INTEGER DEFAULT 0,       -- 被复用次数
  last_used_at TIMESTAMP,             -- 最后复用时间
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (source_task_id) REFERENCES tasks(id)
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_knowledge_type ON branch_knowledge(knowledge_type);
CREATE INDEX IF NOT EXISTS idx_knowledge_created ON branch_knowledge(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_knowledge_tags ON branch_knowledge(tags);

-- 评估记录表
CREATE TABLE IF NOT EXISTS branch_evaluations (
  id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL,
  branch_id TEXT NOT NULL,
  score REAL NOT NULL,              -- 评分 (0-10)
  confidence REAL NOT NULL,         -- 置信度 (0-1)
  reasoning TEXT,                   -- LLM 评估理由
  milestones TEXT,                 -- JSON: 里程碑评分
  execution_time INTEGER,           -- 执行时间 (ms)
  cost REAL,                       -- 成本 (美元)
  tokens INTEGER,                   -- Token 消耗
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (task_id) REFERENCES tasks(id)
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_evaluations_task ON branch_evaluations(task_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_score ON branch_evaluations(score DESC);
CREATE INDEX IF NOT EXISTS idx_evaluations_created ON branch_evaluations(created_at DESC);

-- 合并记录表
CREATE TABLE IF NOT EXISTS branch_merges (
  id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL,
  merged_branch_ids TEXT NOT NULL,  -- JSON: 被合并的分支 ID 列表
  merge_strategy TEXT NOT NULL,     -- 'best' | 'partial' | 'fusion'
  final_artifact TEXT NOT NULL,    -- 最终产出物
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (task_id) REFERENCES tasks(id)
);

-- 任务类型聚合表 (用于 analytics)
CREATE TABLE IF NOT EXISTS task_type_analytics (
  task_type TEXT PRIMARY KEY,
  avg_score REAL,
  best_score REAL,
  worst_score REAL,
  success_rate REAL,
  avg_cost REAL,
  common_failures TEXT,  -- JSON: ["RS256 性能差", "Memcached 不一致"]
  sample_size INTEGER,
  last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 完成提示
SELECT '✅ 数据库表创建成功' AS result;
