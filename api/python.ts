import type { VercelRequest, VercelResponse } from '@vercel/node';
import { handleAnimeApiRequest } from './_animeService.js';

export default async function handler(req: VercelRequest, res: VercelResponse) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET,POST,OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, x-api-key');

  if (req.method === 'OPTIONS') {
    return res.status(204).end();
  }

  const rawPathParam = req.query.__path;
  let routePath = '';
  if (typeof rawPathParam === 'string') {
    routePath = rawPathParam;
  } else if (Array.isArray(rawPathParam)) {
    routePath = rawPathParam.join('/');
  } else if (req.url) {
    routePath = req.url.split('?')[0].replace(/^\/api\/python\/?/, '');
  }

  const result = await handleAnimeApiRequest(routePath, req.query as Record<string, string | string[] | undefined>);
  if (result.status === 200 && !routePath.startsWith('stream')) {
    res.setHeader('Cache-Control', 's-maxage=900, stale-while-revalidate=3600');
  }
  return res.status(result.status).json(result.body);
}
