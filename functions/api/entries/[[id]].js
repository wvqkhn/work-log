function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

function clean(v, max = 4000) {
  return String(v ?? '').slice(0, max);
}

const MAX_IMAGES = 6;
const IMG_MAX_BYTES = 800 * 1024;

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
    out.push({ name: String(it?.name || 'image').slice(0, 80), mime, size: bytes, data });
  }
  return out;
}

export async function onRequestPut({ request, env, params }) {
  const id = Number(params.id);
  if (!Number.isInteger(id) || id <= 0) return json({ error: '无效 id' }, 400);

  let body = {};
  try {
    body = await request.json();
  } catch {}

  const date = clean(body.date, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return json({ error: '日期格式应为 YYYY-MM-DD' }, 400);
  const content = clean(body.content, 8000);
  if (!content.trim()) return json({ error: '内容不能为空' }, 400);

  const res = await env.DB.prepare(
    `UPDATE entries
        SET work_date = ?, title = ?, content = ?, project = ?, tags = ?, updated_at = datetime('now')
      WHERE id = ?`
  )
    .bind(
      date,
      clean(body.title, 120),
      content,
      clean(body.project, 60),
      clean(body.tags, 120),
      id
    )
    .run();

  if (!res.meta?.changes) return json({ error: '记录不存在' }, 404);

  // 图片：keep = 保留的附件 id；images = 新增图片
  if (Array.isArray(body.keep)) {
    const keep = body.keep.map(Number).filter((n) => Number.isInteger(n) && n > 0);
    const { results } = await env.DB.prepare(
      'SELECT id FROM attachments WHERE entry_id = ?'
    ).bind(id).all();
    for (const row of results || []) {
      if (!keep.includes(row.id)) {
        await env.DB.prepare('DELETE FROM attachments WHERE id = ? AND entry_id = ?')
          .bind(row.id, id).run();
      }
    }
  }

  const newImgs = parseImages(body.images);
  for (const img of newImgs) {
    await env.DB.prepare(
      'INSERT INTO attachments (entry_id, name, mime, size, data) VALUES (?, ?, ?, ?, ?)'
    ).bind(id, img.name, img.mime, img.size, img.data).run();
  }

  return json({ ok: true, added: newImgs.length });
}

export async function onRequestDelete({ env, params }) {
  const id = Number(params.id);
  if (!Number.isInteger(id) || id <= 0) return json({ error: '无效 id' }, 400);

  const res = await env.DB.prepare('DELETE FROM entries WHERE id = ?').bind(id).run();
  if (!res.meta?.changes) return json({ error: '记录不存在' }, 404);
  await env.DB.prepare('DELETE FROM attachments WHERE entry_id = ?').bind(id).run();
  return json({ ok: true });
}
