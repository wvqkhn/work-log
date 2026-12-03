// 可选的反代 Worker：把自定义域请求转发到 Pages 生产域。
// 部署前请把 ORIGIN 改成你自己的 Pages 地址，例如 https://worklog-abc.pages.dev
const ORIGIN = 'https://your-project.pages.dev';

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const target = new URL(url.pathname + url.search, ORIGIN);

    const headers = new Headers(request.headers);
    headers.delete('host');

    const init = { method: request.method, headers, redirect: 'manual' };
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      init.body = request.body;
    }

    const resp = await fetch(new Request(target.toString(), init));

    const out = new Headers(resp.headers);
    out.set('x-served-by', 'worklog-gateway');
    return new Response(resp.body, {
      status: resp.status,
      statusText: resp.statusText,
      headers: out,
    });
  },
};
