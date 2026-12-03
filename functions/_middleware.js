const PUBLIC_PATHS = ['/api/login', '/api/logout'];

async function sha256Hex(input) {
  const data = new TextEncoder().encode(input);
  const buf = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export async function expectedToken(env) {
  return sha256Hex(`${env.WORKLOG_PASSWORD}::${env.WORKLOG_SECRET || 'worklog'}`);
}

function getCookie(request, name) {
  const raw = request.headers.get('Cookie') || '';
  for (const part of raw.split(';')) {
    const [k, ...v] = part.trim().split('=');
    if (k === name) return v.join('=');
  }
  return null;
}

export async function isAuthed(request, env) {
  if (!env.WORKLOG_PASSWORD) return false;
  const token = getCookie(request, 'wl');
  if (!token) return false;
  return token === (await expectedToken(env));
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const url = new URL(request.url);
  const path = url.pathname;

  // 只保护接口，静态页面本身不含数据
  if (!path.startsWith('/api/')) return next();
  if (PUBLIC_PATHS.includes(path)) return next();

  if (!(await isAuthed(request, env))) {
    return new Response(JSON.stringify({ error: 'unauthorized' }), {
      status: 401,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  }
  return next();
}
