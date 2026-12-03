-- 工作日志 D1 初始化脚本
-- 用法：npx wrangler d1 execute worklog --remote --file=./schema.sql

CREATE TABLE IF NOT EXISTS entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  work_date TEXT NOT NULL,              -- YYYY-MM-DD
  title TEXT NOT NULL DEFAULT '',
  content TEXT NOT NULL DEFAULT '',
  project TEXT NOT NULL DEFAULT '',     -- 关联项目 / 模块
  tags TEXT NOT NULL DEFAULT '',        -- 逗号分隔
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_entries_date ON entries (work_date DESC);

-- 图片附件（base64 存 D1，单条上限 800KB）
CREATE TABLE IF NOT EXISTS attachments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id INTEGER NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  mime TEXT NOT NULL DEFAULT 'image/jpeg',
  size INTEGER NOT NULL DEFAULT 0,
  data TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_att_entry ON attachments (entry_id);
