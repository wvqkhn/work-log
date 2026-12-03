-- 可选：写入几条示例数据，方便第一次打开就能看到效果
-- 用法：npx wrangler d1 execute worklog --remote --file=./seed.sql

INSERT INTO entries (work_date, title, content, project, tags) VALUES
('2025-01-06', '把周报改成自动生成',
 '以前每周五手动拼周报，现在改成从提交记录里自动汇总。\n- 按仓库分组\n- 只保留我自己的提交\n- 输出 Markdown，直接贴进周报', 'Work Log', '自动化,周报'),
('2025-01-06', '给日志站加了深色模式',
 '白天写得少，晚上写得多，深色护眼一些。\n- 颜色全部走 CSS 变量\n- 切换后记在本地，刷新不变\n- 支持跟随系统', 'Work Log', 'UI,主题'),
('2025-01-07', '图片附件',
 '截图比文字省事，笔录配上截图更清楚。\n- 每条最多 6 张\n- 上传前自动压到 1600px\n- 点开看原图', 'Work Log', '功能,图片');
