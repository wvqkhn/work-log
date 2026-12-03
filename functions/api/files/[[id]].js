// GET /api/files/:id —— 读取图片附件（需登录，Cookie 由 _middleware 校验）
export async function onRequestGet({ env, params }) {
  const id = Number(params.id);
  if (!Number.isInteger(id) || id <= 0) {
    return new Response('bad id', { status: 400 });
  }
  const row = await env.DB.prepare(
    'SELECT mime, data FROM attachments WHERE id = ?'
  ).bind(id).first();

  if (!row) return new Response('not found', { status: 404 });

  const bin = Uint8Array.from(atob(row.data), (c) => c.charCodeAt(0));
  return new Response(bin, {
    status: 200,
    headers: {
      'Content-Type': row.mime || 'application/octet-stream',
      // 附件 id 不可变，可长缓存；private 防止中间层缓存给他人
      'Cache-Control': 'private, max-age=31536000, immutable',
      'X-Content-Type-Options': 'nosniff',
    },
  });
}
