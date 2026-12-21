import type { VercelRequest, VercelResponse } from '@vercel/node';

export default async function handler(req: VercelRequest, res: VercelResponse) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  const rawUrl = req.query.url;
  const target = Array.isArray(rawUrl) ? rawUrl[0] : rawUrl;
  if (!target || !/^https?:\/\//i.test(target)) {
    return res.status(400).json({ success: false, error: 'Invalid URL' });
  }

  try {
    const upstream = await fetch(target, {
      headers: {
        'User-Agent':
          'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        Referer: new URL(target).origin + '/',
      },
    });
    const contentType = upstream.headers.get('content-type') || 'application/octet-stream';
    res.setHeader('Content-Type', contentType);
    const buf = Buffer.from(await upstream.arrayBuffer());
    return res.status(upstream.status).send(buf);
  } catch (err: any) {
    return res.status(502).json({ success: false, error: err?.message || 'Proxy error' });
  }
}
