import express from 'express';
import cors from 'cors';
import path from 'path';
import { fileURLToPath } from 'url';
import { handleAnimeApiRequest } from './api/_animeService.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const PORT = process.env.PORT || 3000;

app.use(cors());
app.use(express.json());

// Unified Anime API handler (MegaPlay + AniList + Anikoto + AnimeSalt)
const API_PREFIXES = [
  '/api/python',
  '/home',
  '/search',
  '/anime',
  '/episodes',
  '/stream',
  '/genres',
  '/genre',
  '/schedule',
  '/health'
];

app.get('/api/proxy', async (req, res) => {
  const target = String(req.query.url || '');
  if (!target || !/^https?:\/\//i.test(target)) {
    return res.status(400).json({ success: false, error: 'Invalid URL' });
  }
  try {
    const upstream = await fetch(target, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        Referer: new URL(target).origin + '/',
      },
    });
    res.setHeader('Content-Type', upstream.headers.get('content-type') || 'application/octet-stream');
    res.status(upstream.status).send(Buffer.from(await upstream.arrayBuffer()));
  } catch (err: any) {
    res.status(502).json({ success: false, error: err?.message || 'Proxy error' });
  }
});

app.use(async (req, res, next) => {
  const isApi = API_PREFIXES.some(prefix => req.path === prefix || req.path.startsWith(prefix + '/'));
  if (!isApi) {
    return next();
  }
  const result = await handleAnimeApiRequest(req.path, req.query as Record<string, string | string[] | undefined>);
  res.status(result.status).json(result.body);
});

// Serve static frontend files if built
const distPath = path.join(__dirname, 'dist');
app.use(express.static(distPath));

// Fallback to index.html for SPA client-side routing
app.use((req, res) => {
  const indexHtml = path.join(distPath, 'index.html');
  res.sendFile(indexHtml, (err) => {
    if (err) {
      res.sendFile(path.join(__dirname, 'index.html'));
    }
  });
});

app.listen(PORT, () => {
  console.log(`SakuraFlix server running on http://0.0.0.0:${PORT}`);
  console.log('Active providers: megaplay.buzz, graphql.anilist.co, anikotoapi.site, animesalt.cx');
});
