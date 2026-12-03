function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

function clean(v, max = 4000) {
  return String(v ?? '').slice(0, max);
}

function isDate(s) {
  return /^\d{4}-\d{2}-\d{2}$/.test(s);
}

const MAX_IMAGES = 6;
const IMG_MAX_BYTES = 800 * 1024;

// 校验并规整前端传来的图片（base64，不含 data: 前缀）
function parseImages(list) {
  const out = [];
  if (!Array.isArray(list)) return out;
  for (const it of list.slice(0, MAX_IMAGES)) {
    const mime = String(it?.mime || '');
    const data = String(it?.data || '').replace(/^data:[^,]*,/, '');
    if (!mime.startsWith('image/') || !data) continue;
    let bytes;
    try {
      bytes = atob(data).length;
    } catch {
      continue;
    }
    if (bytes > IMG_MAX_BYTES) continue;
    out.push({
      name: String(it?.name || 'image').slice(0, 80),
      mime,
      size: bytes,
      data,
    });
  }
  return out;
}

async function attachImages(env, entryId, images) {
  for (const img of images) {
    await env.DB.prepare(
      `INSERT INTO attachments (entry_id, name, mime, size, data)
       VALUES (?, ?, ?, ?, ?)`
    ).bind(entryId, img.name, img.mime, img.size, img.data).run();
  }
}

async function imagesByEntry(env, ids) {
  if (!ids.length) return {};
  const ph = ids.map(() => '?').join(',');
  const { results } = await env.DB.prepare(
    `SELECT id, entry_id, name, mime, size FROM attachments WHERE entry_id IN (${ph}) ORDER BY id`
  ).bind(...ids).all();
  const map = {};
  for (const r of results || []) {
    (map[r.entry_id] = map[r.entry_id] || []).push({
      id: r.id, name: r.name, mime: r.mime, size: r.size,
    });
  }
  return map;
}

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  const month = url.searchParams.get('month') || '';
  const from = url.searchParams.get('from') || '';
  const to = url.searchParams.get('to') || '';
  const q = (url.searchParams.get('q') || '').trim();

  let sql = 'SELECT id, work_date, title, content, project, tags, created_at, updated_at FROM entries';
  const conds = [];
  const args = [];

  if (/^\d{4}-\d{2}$/.test(month)) {
    conds.push('work_date LIKE ?');
    args.push(`${month}-%`);
  }
  if (isDate(from)) {
    conds.push('work_date >= ?');
    args.push(from);
  }
  if (isDate(to)) {
    conds.push('work_date <= ?');
    args.push(to);
  }
  if (q) {
    conds.push('(title LIKE ? OR content LIKE ? OR tags LIKE ? OR project LIKE ?)');
    args.push(`%${q}%`, `%${q}%`, `%${q}%`, `%${q}%`);
  }
  if (conds.length) sql += ' WHERE ' + conds.join(' AND ');
  sql += ' ORDER BY work_date DESC, id DESC LIMIT 2000';

  const { results } = await env.DB.prepare(sql).bind(...args).all();
  const items = results || [];
  const imgs = await imagesByEntry(env, items.map((x) => x.id));
  for (const it of items) it.images = imgs[it.id] || [];
  return json({ items });
}

export async function onRequestPost({ request, env }) {
  let body = {};
  try {
    body = await request.json();
  } catch {}

  const date = clean(body.date, 10);
  if (!isDate(date)) return json({ error: '日期格式应为 YYYY-MM-DD' }, 400);

  const title = clean(body.title, 120);
  const content = clean(body.content, 8000);
  if (!content.trim()) return json({ error: '内容不能为空' }, 400);

  const project = clean(body.project, 60);
  const tags = clean(body.tags, 120);

  const res = await env.DB.prepare(
    `INSERT INTO entries (work_date, title, content, project, tags, created_at, updated_at)
     VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))`
  )
    .bind(date, title, content, project, tags)
    .run();

  const id = res.meta?.last_row_id;
  const images = parseImages(body.images);
  if (id && images.length) {
    try {
      await attachImages(env, id, images);
    } catch (e) {
      return json({ ok: true, id, warning: '内容已保存，图片保存失败：' + e.message }, 201);
    }
  }
  return json({ ok: true, id, images: images.length }, 201);
}
