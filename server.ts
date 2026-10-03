import express from 'express';
import cors from 'cors';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const PORT = process.env.PORT || 3000;
const PYTHON_API = process.env.PYTHON_API || 'http://127.0.0.1:8000';

app.use(cors());
app.use(express.json());

// API Routes to proxy to Python FastAPI backend
const API_PREFIXES = [
  '/api/python',
  '/api/megaplay-sources',
  '/subtle-polyfill.js',
  '/embed',
  '/home',
  '/search',
  '/anime',
  '/episodes',
  '/stream',
  '/genres',
  '/genre',
  '/api/proxy',
  '/health'
];

app.use(async (req, res, next) => {
  const isApi = API_PREFIXES.some(prefix => req.path === prefix || req.path.startsWith(prefix + '/'));
  if (!isApi) {
    return next();
  }
  try {
    const targetUrl = `${PYTHON_API}${req.originalUrl}`;
    const fetchOptions: RequestInit = {
      method: req.method,
      headers: {
        'Accept': req.headers['accept'] || 'application/json',
        'Content-Type': req.headers['content-type'] || 'application/json'
      }
    };
    if (req.method !== 'GET' && req.method !== 'HEAD' && req.body && Object.keys(req.body).length > 0) {
      fetchOptions.body = JSON.stringify(req.body);
    }
    const response = await fetch(targetUrl, fetchOptions);
    const contentType = response.headers.get('content-type') || 'application/json';
    res.setHeader('Content-Type', contentType);
    const data = await response.arrayBuffer();
    res.status(response.status).send(Buffer.from(data));
  } catch (err: any) {
    res.status(500).json({ success: false, error: err.message });
  }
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
  console.log(`Proxying API requests to ${PYTHON_API}`);
});
