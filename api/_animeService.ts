// Shared TypeScript Anime API Service for SakuraFlix (Vercel Serverless + Local Express)
// Providers:
//  1. AniList GraphQL + MegaPlay (megaplay.buzz) — Official MegaPlay ani/mal/s-2 embeds
//  2. Anikoto API (anikotoapi.site) — Direct megaplay.buzz s-2 embed IDs for recent simulcasts
//  3. AnimeSalt (animesalt.cx) — Hindi / Tamil / Telugu / English / Japanese dubbed anime
// Note: desidubanime.me is currently gated by Cloudflare HTTP 403 challenge, so it is disabled.

const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36';

const ANILIST_URL = 'https://graphql.anilist.co';
const ANIKOTO_URL = 'https://anikotoapi.site';
const MEGAPLAY_BASE = 'https://megaplay.buzz';
const ANIMESALT_BASE = 'https://animesalt.cx';
const ANIVEXA_URL = (process.env.ANIVEXA_API_URL || 'http://31.42.125.145:4000').replace(/\/+$/, '');

// Curated popular anime verified on AnimeSalt for Hindi/Regional fallback when Vercel IP gets CF 403
const REGIONAL_ANILIST_IDS = [
  151807, 101922, 20, 1735, 113415, 21, 16498, 1535,
  140960, 127230, 120120, 97940, 137822, 171018, 21459, 269,
];

// Simple in-memory TTL cache (per warm serverless container / server process)
const memCache = new Map<string, { value: any; expiresAt: number }>();

function cacheGet<T>(key: string): T | null {
  const entry = memCache.get(key);
  if (!entry) return null;
  if (Date.now() > entry.expiresAt) {
    memCache.delete(key);
    return null;
  }
  return entry.value as T;
}

function cacheSet(key: string, value: any, ttlSeconds: number): void {
  if (memCache.size > 500) {
    const firstKey = memCache.keys().next().value;
    if (firstKey) memCache.delete(firstKey);
  }
  memCache.set(key, { value, expiresAt: Date.now() + ttlSeconds * 1000 });
}

function stripHtml(text?: string | null): string {
  if (!text) return '';
  return text
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#039;|&#39;|&apos;/g, "'")
    .replace(/&#8217;/g, "'")
    .replace(/&#8211;/g, '–')
    .replace(/&nbsp;/g, ' ')
    .trim();
}

function decodeHtmlAttr(s: string): string {
  return s
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#039;|&#39;/g, "'")
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>');
}

function normalizeStatus(status?: string | null): string {
  switch ((status || '').toUpperCase()) {
    case 'RELEASING':
      return 'Airing';
    case 'FINISHED':
      return 'Finished';
    case 'NOT_YET_RELEASED':
      return 'Upcoming';
    case 'CANCELLED':
      return 'Cancelled';
    default:
      return status || 'Finished';
  }
}

function normalizeFormat(fmt?: string | null): string {
  switch ((fmt || '').toUpperCase()) {
    case 'TV':
    case 'TV_SHORT':
      return 'TV';
    case 'MOVIE':
      return 'Movie';
    case 'OVA':
      return 'OVA';
    case 'ONA':
      return 'ONA';
    case 'SPECIAL':
      return 'Special';
    default:
      return fmt || 'TV';
  }
}

async function fetchWithTimeout(url: string, init: RequestInit = {}, timeoutMs = 10000): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

// ==================== AniList GraphQL ====================
const MEDIA_FIELDS = `
  id
  idMal
  title { romaji english native }
  coverImage { large extraLarge }
  bannerImage
  description(asHtml: false)
  episodes
  nextAiringEpisode { episode airingAt }
  status
  averageScore
  genres
  format
  season
  seasonYear
  duration
`;

function mapAniListMedia(m: any) {
  const title = m?.title?.english || m?.title?.romaji || m?.title?.native || 'Untitled';
  const poster = m?.coverImage?.extraLarge || m?.coverImage?.large || '';
  const banner = m?.bannerImage || poster;
  const releasedEps = m?.nextAiringEpisode?.episode
    ? Math.max(1, m.nextAiringEpisode.episode - 1)
    : m?.episodes || 0;
  const totalEps = m?.episodes || releasedEps || 0;
  const score = m?.averageScore ? (m.averageScore / 10).toFixed(1) : '';
  const fmt = normalizeFormat(m?.format);

  return {
    id: `megaplay|${m.id}`,
    anilistId: m.id,
    malId: m.idMal || undefined,
    title,
    name: title,
    japaneseTitle: m?.title?.romaji || m?.title?.native || title,
    poster,
    image: poster,
    img: poster,
    banner,
    description: stripHtml(m?.description),
    synopsis: stripHtml(m?.description),
    type: fmt,
    format: fmt,
    status: normalizeStatus(m?.status),
    rating: score,
    malScore: score,
    year: m?.seasonYear || '',
    season: m?.season ? `${m.season} ${m.seasonYear || ''}`.trim() : '',
    duration: m?.duration ? `${m.duration}m` : '',
    genres: Array.isArray(m?.genres) ? m.genres : [],
    episodes: {
      sub: releasedEps || totalEps || 1,
      dub: releasedEps || totalEps || 1,
      eps: totalEps || releasedEps || 1,
    },
  };
}

async function anilistQuery(query: string, variables: Record<string, any> = {}): Promise<any> {
  const resp = await fetchWithTimeout(
    ANILIST_URL,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        'User-Agent': UA,
      },
      body: JSON.stringify({ query, variables }),
    },
    10000
  );
  if (!resp.ok) throw new Error(`AniList HTTP ${resp.status}`);
  const json = await resp.json();
  if (json.errors && !json.data) {
    throw new Error(json.errors[0]?.message || 'AniList GraphQL error');
  }
  return json.data;
}

// ==================== Anikoto (Direct MegaPlay s-2 IDs) ====================
function mapAnikotoItem(item: any) {
  const aniId = item?.ani_id || '';
  const malId = item?.mal_id || '';
  const title = item?.title || item?.alternative || 'Untitled';
  const poster = item?.poster || item?.background_image || '';
  const banner = item?.background_image || poster;
  const sub = Number(item?.is_sub) || Number(item?.episodes) || 1;
  const dub = Number(item?.is_dub) || 0;
  const id = aniId ? `megaplay|${aniId}` : `megaplay|ak-${item.id}`;
  return {
    id,
    title,
    name: title,
    poster,
    image: poster,
    img: poster,
    banner,
    description: stripHtml(item?.description),
    type: 'TV',
    format: 'TV',
    status: item?.status || 'Airing',
    rating: item?.score ? String(item.score) : '',
    year: item?.year || '',
    episodes: { sub, dub, eps: Number(item?.episodes) || sub },
    anilistId: aniId || undefined,
    malId: malId || undefined,
  };
}

async function fetchAnikotoRecent(perPage = 16): Promise<any[]> {
  const resp = await fetchWithTimeout(
    `${ANIKOTO_URL}/recent-anime?page=1&per_page=${perPage}`,
    {
      headers: {
        'User-Agent': UA,
        Referer: `${MEGAPLAY_BASE}/`,
        Accept: 'application/json',
      },
    },
    8000
  );
  if (!resp.ok) throw new Error(`Anikoto HTTP ${resp.status}`);
  const json = await resp.json();
  return Array.isArray(json?.data) ? json.data : [];
}

async function fetchAnikotoSeries(seriesId: string): Promise<any | null> {
  const resp = await fetchWithTimeout(
    `${ANIKOTO_URL}/series/${encodeURIComponent(seriesId)}`,
    {
      headers: {
        'User-Agent': UA,
        Referer: `${MEGAPLAY_BASE}/`,
        Accept: 'application/json',
      },
    },
    8000
  );
  if (!resp.ok) return null;
  const json = await resp.json();
  return json?.data || null;
}

// ==================== AnimeSalt (animesalt.cx — Hindi/Regional Dubs) ====================
function parseAnimeSaltArticles(html: string): any[] {
  const items: any[] = [];
  const seen = new Set<string>();
  const articleRegex = /<article\b[^>]*>([\s\S]*?)<\/article>/gi;
  let match: RegExpExecArray | null;

  while ((match = articleRegex.exec(html)) !== null) {
    const block = match[1];
    const linkMatch = block.match(/href=["'](https?:\/\/animesalt\.[a-z]+\/(?:series|movies)\/([^"'\/]+)\/?)["']/i);
    if (!linkMatch) continue;
    const slug = linkMatch[2];
    if (!slug || seen.has(slug)) continue;
    seen.add(slug);

    const isMovie = linkMatch[1].includes('/movies/');
    const titleMatch =
      block.match(/<h[23][^>]*class=["'][^"']*(?:title|entry-title)[^"']*["'][^>]*>([\s\S]*?)<\/h[23]>/i) ||
      block.match(/alt=["'](?:Image\s+)?([^"']+)["']/i);
    const title = stripHtml(titleMatch ? titleMatch[1] : slug.replace(/-/g, ' '));

    const imgMatch =
      block.match(/data-src=["']([^"']+)["']/i) ||
      block.match(/<img[^>]+src=["']([^"']+)["']/i);
    let poster = imgMatch ? decodeHtmlAttr(imgMatch[1]) : '';
    if (poster.startsWith('//')) poster = `https:${poster}`;
    if (poster.includes('data:image')) poster = '';

    items.push({
      id: `animesalt|${slug}`,
      slug,
      title,
      name: title,
      poster,
      image: poster,
      img: poster,
      banner: poster,
      type: isMovie ? 'Movie' : 'TV',
      format: isMovie ? 'Movie' : 'TV',
      status: 'Finished',
      episodes: { sub: 1, dub: 1, eps: 1 },
    });
  }
  return items;
}

async function fetchAnimeSaltHome(): Promise<any[]> {
  try {
    const resp = await fetchWithTimeout(
      ANIMESALT_BASE,
      { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } },
      8000
    );
    if (!resp.ok) return [];
    const html = await resp.text();
    return parseAnimeSaltArticles(html);
  } catch {
    return [];
  }
}

async function fetchAnimeSaltSearch(query: string): Promise<any[]> {
  try {
    const url = `${ANIMESALT_BASE}/?s=${encodeURIComponent(query)}`;
    const resp = await fetchWithTimeout(
      url,
      { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } },
      8000
    );
    if (!resp.ok) return [];
    const html = await resp.text();
    return parseAnimeSaltArticles(html);
  } catch {
    return [];
  }
}

function parseAnimeSaltEpisodesFromHtml(html: string, seasonLabel: string, fallbackPoster: string): any[] {
  const eps: any[] = [];
  const seen = new Set<string>();
  const artRegex = /<article\b[^>]*class=["'][^"']*episodes[^"']*["'][^>]*>([\s\S]*?)<\/article>/gi;
  let m: RegExpExecArray | null;

  while ((m = artRegex.exec(html)) !== null) {
    const block = m[1];
    const linkMatch = block.match(/href=["'](https?:\/\/animesalt\.[a-z]+\/episode\/([^"'\/]+)\/?)["']/i);
    if (!linkMatch) continue;
    const epSlug = linkMatch[2];
    if (seen.has(epSlug)) continue;
    seen.add(epSlug);

    const numMatch = block.match(/class=["'][^"']*num-epi[^"']*["'][^>]*>([^<]+)</i);
    const titleMatch = block.match(/class=["'][^"']*entry-title[^"']*["'][^>]*>([\s\S]*?)<\/[^>]+>/i);
    const imgMatch =
      block.match(/data-src=["']([^"']+)["']/i) ||
      block.match(/<img[^>]+src=["']([^"']+)["']/i);
    let thumb = imgMatch ? decodeHtmlAttr(imgMatch[1]) : fallbackPoster;
    if (thumb.startsWith('//')) thumb = `https:${thumb}`;

    const rawNum = numMatch ? numMatch[1].trim() : '';
    const epNumMatch = rawNum.match(/(\d+)$/) || epSlug.match(/[x-](\d+)$/);
    const epNum = epNumMatch ? parseInt(epNumMatch[1], 10) : eps.length + 1;
    const epTitle = stripHtml(titleMatch ? titleMatch[1] : `Episode ${epNum}`);

    eps.push({
      id: `animesalt|${epSlug}`,
      episodeId: `animesalt|${epSlug}`,
      number: epNum,
      episodeNo: epNum,
      title: epTitle || `Episode ${epNum}`,
      name: epTitle || `Episode ${epNum}`,
      thumbnail: thumb || fallbackPoster,
      season: seasonLabel,
      isFiller: false,
    });
  }

  // Fallback: loose episode anchor scan if articles weren't matched
  if (eps.length === 0) {
    const linkRegex = /href=["'](https?:\/\/animesalt\.[a-z]+\/episode\/([^"'\/]+)\/?)["']/gi;
    while ((m = linkRegex.exec(html)) !== null) {
      const epSlug = m[2];
      if (seen.has(epSlug)) continue;
      seen.add(epSlug);
      const epNumMatch = epSlug.match(/(\d+)x(\d+)$/) || epSlug.match(/-(\d+)$/);
      const epNum = epNumMatch ? parseInt(epNumMatch[epNumMatch.length - 1], 10) : eps.length + 1;
      eps.push({
        id: `animesalt|${epSlug}`,
        episodeId: `animesalt|${epSlug}`,
        number: epNum,
        episodeNo: epNum,
        title: `Episode ${epNum}`,
        name: `Episode ${epNum}`,
        thumbnail: fallbackPoster,
        season: epNumMatch && epNumMatch.length >= 3 ? `Season ${epNumMatch[1]}` : seasonLabel,
        isFiller: false,
      });
    }
  }

  eps.sort((a, b) => a.number - b.number);
  return eps;
}

async function fetchAnimeSaltDetails(slug: string): Promise<any | null> {
  const cleanSlug = slug.replace(/^animesalt\|/, '').replace(/^\/+|\/+$/g, '');
  let html = '';
  let isMovie = false;
  let finalUrl = `${ANIMESALT_BASE}/series/${cleanSlug}/`;

  try {
    let resp = await fetchWithTimeout(
      finalUrl,
      { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } },
      9000
    );
    if (!resp.ok) {
      finalUrl = `${ANIMESALT_BASE}/movies/${cleanSlug}/`;
      resp = await fetchWithTimeout(
        finalUrl,
        { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } },
        9000
      );
      isMovie = true;
    }
    if (!resp.ok) return null;
    html = await resp.text();
  } catch {
    return null;
  }

  const titleMatch = html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/i);
  const title = stripHtml(titleMatch ? titleMatch[1] : cleanSlug.replace(/-/g, ' '));
  const descMatch =
    html.match(/<div[^>]*class=["'][^"']*description[^"']*["'][^>]*>([\s\S]*?)<\/div>/i) ||
    html.match(/<meta[^>]+name=["']description["'][^>]+content=["']([^"']+)["']/i);
  const description = stripHtml(descMatch ? descMatch[1] : '');

  const ogImg = html.match(/<meta[^>]+property=["']og:image["'][^>]+content=["']([^"']+)["']/i);
  let poster = ogImg ? decodeHtmlAttr(ogImg[1]) : '';
  if (poster.startsWith('//')) poster = `https:${poster}`;

  const genreMatches = [...html.matchAll(/href=["'][^"']*\/category\/[^"']*["'][^>]*>([^<]+)</gi)];
  const genres = [...new Set(genreMatches.map((g) => stripHtml(g[1])).filter(Boolean))].slice(0, 8);

  let episodes: any[] = [];
  let moviePlayers: string[] = [];
  if (isMovie) {
    const movieSources = await fetchAnimeSaltStream(`movie:${cleanSlug}`);
    moviePlayers = movieSources.map((s) => s.url).filter(Boolean);
    episodes = [
      {
        id: `animesalt|movie:${cleanSlug}`,
        episodeId: `animesalt|movie:${cleanSlug}`,
        number: 1,
        episodeNo: 1,
        title: `${title} (Movie)`,
        name: `${title} (Movie)`,
        thumbnail: poster,
        season: 'Movie',
        isFiller: false,
      },
    ];
  } else {
    // Try initial HTML first
    episodes = parseAnimeSaltEpisodesFromHtml(html, 'Season 1', poster);

    // Also inspect season buttons for WordPress admin-ajax multi-season support
    const postIdMatch = html.match(/data-post=["'](\d+)["']/i);
    const seasonNums = [...new Set([...html.matchAll(/data-season=["'](\d+)["']/gi)].map((m) => m[1]))];
    if (postIdMatch && seasonNums.length > 1) {
      const postId = postIdMatch[1];
      const seasonResults = await Promise.all(
        seasonNums.slice(0, 8).map(async (sNum) => {
          try {
            const ajaxUrl = `${ANIMESALT_BASE}/wp-admin/admin-ajax.php?action=action_select_season&season=${encodeURIComponent(sNum)}&post=${encodeURIComponent(postId)}`;
            const sr = await fetchWithTimeout(
              ajaxUrl,
              { headers: { 'User-Agent': UA, Referer: finalUrl } },
              7000
            );
            if (!sr.ok) return [];
            const sHtml = await sr.text();
            return parseAnimeSaltEpisodesFromHtml(sHtml, `Season ${sNum}`, poster);
          } catch {
            return [];
          }
        })
      );
      const merged = seasonResults.flat();
      if (merged.length > 0) episodes = merged;
    }
  }

  return {
    id: `animesalt|${cleanSlug}`,
    slug: cleanSlug,
    title,
    name: title,
    japaneseTitle: title,
    description,
    image: poster,
    poster,
    banner: poster,
    genres,
    status: 'Finished',
    type: isMovie ? 'Movie' : 'TV',
    format: isMovie ? 'Movie' : 'TV',
    is_movie: isMovie,
    hasSub: true,
    hasDub: true,
    movie_players: moviePlayers,
    episodes,
    totalEpisodes: episodes.length,
  };
}

async function fetchAnimeSaltStream(epSlug: string): Promise<any[]> {
  const clean = epSlug.replace(/^animesalt\|/, '').replace(/^\/+|\/+$/g, '');
  const isMovie = clean.startsWith('movie:');
  const pageUrl = isMovie
    ? `${ANIMESALT_BASE}/movies/${clean.replace(/^movie:/, '')}/`
    : `${ANIMESALT_BASE}/episode/${clean}/`;

  const sources: any[] = [];
  const pushSource = (name: string, url: string) => {
    if (!url || !/^https?:\/\//i.test(url)) return;
    if (sources.some((s) => s.url === url)) return;
    sources.push({
      name,
      quality: name,
      server: name,
      url,
      isM3U8: url.toLowerCase().includes('.m3u8'),
    });
  };

  try {
    const resp = await fetchWithTimeout(
      pageUrl,
      { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } },
      9000
    );
    if (!resp.ok) return sources;
    const html = await resp.text();

    // Extract all iframe src / data-src URLs
    const urlMatches = [
      ...html.matchAll(/<iframe[^>]+(?:src|data-src)=["']([^"']+)["']/gi),
      ...html.matchAll(/data-src=["'](https?:\/\/[^"']*(?:player|embed|ravok|abyss|zephyr|stream)[^"']*)["']/gi),
    ];

    let serverIdx = 1;
    for (const um of urlMatches) {
      const rawUrl = decodeHtmlAttr(um[1]);
      if (!rawUrl || rawUrl.includes('about:blank') || rawUrl.includes('googletagmanager')) continue;

      // Decode torofilm plyr/player.php?data=<base64 JSON> for Hindi/Tamil/Telugu/English/Japanese servers!
      const dataParamMatch = rawUrl.match(/[?&]data=([^&]+)/i);
      if (dataParamMatch) {
        try {
          const b64 = decodeURIComponent(dataParamMatch[1]);
          const decodedJson = Buffer.from(b64, 'base64').toString('utf-8');
          const entries = JSON.parse(decodedJson);
          if (Array.isArray(entries)) {
            for (const entry of entries) {
              const lang = entry?.language || 'Multi';
              const link = entry?.link || entry?.url || '';
              if (link) pushSource(`AnimeSalt ${lang}`, link);
            }
          }
        } catch {
          pushSource('AnimeSalt Multi', rawUrl);
        }
      } else if (rawUrl.includes('ravok')) {
        pushSource('Ravok HD', rawUrl);
      } else {
        pushSource(`AnimeSalt #${serverIdx++}`, rawUrl);
      }
    }
  } catch {
    // ignore
  }
  return sources;
}

async function fetchAnivexaJson(path: string, timeoutMs = 8000): Promise<any | null> {
  if (!ANIVEXA_URL) return null;
  try {
    const resp = await fetchWithTimeout(
      `${ANIVEXA_URL}${path}`,
      { headers: { Accept: 'application/json' } },
      timeoutMs
    );
    if (!resp.ok) return null;
    return await resp.json();
  } catch {
    return null;
  }
}

function mapAnivexaEmbeds(streams: any[]): any[] {
  const out: any[] = [];
  for (const s of streams || []) {
    const url = String(s?.url || '').trim();
    // Only return direct HTTPS embeds (avoids mixed-content blocks on HTTPS Vercel site and keeps video off VPS bandwidth)
    if (!url || !url.startsWith('https://')) continue;
    if (out.some((x) => x.url === url)) continue;
    const server = String(s?.server || '').trim();
    const lang = String(s?.language || '').trim();
    const label = server.toLowerCase() === 'ravok'
      ? `Ravok HD${lang ? ` (${lang})` : ''}`
      : `AnimeSalt ${lang || server || 'Embed'}`;
    out.push({
      name: label,
      quality: label,
      server: server || 'AnimeSalt',
      url,
      isM3U8: url.toLowerCase().includes('.m3u8'),
    });
  }
  return out;
}

async function fetchAnivexaAnimeSaltEpisodes(aniId: number, fallbackPoster = ''): Promise<any[]> {
  const json = await fetchAnivexaJson(`/episodes/animesalt/${aniId}`, 9000);
  const rawEps = json?.animesalt?.episodes;
  const list = Array.isArray(rawEps?.dub) && rawEps.dub.length > 0
    ? rawEps.dub
    : Array.isArray(rawEps?.sub)
      ? rawEps.sub
      : [];
  if (!list.length) return [];

  return list.map((ep: any) => {
    const rawId = String(ep?.id || '');
    const epSlug = rawId.split('/').pop() || `animesalt-${ep.number}`;
    const audio = rawId.includes('/sub/') ? 'sub' : 'dub';
    const epNum = Number(ep?.number) || 1;
    const compId = `animesalt|av-${aniId}-${audio}-${epSlug}`;
    const snMatch = String(ep?.sourceNumber || '').match(/^(\d+)x/i);
    return {
      id: compId,
      episodeId: compId,
      number: epNum,
      episodeNo: epNum,
      title: ep?.title || `Episode ${epNum}`,
      name: ep?.title || `Episode ${epNum}`,
      description: ep?.description || '',
      thumbnail: ep?.image || fallbackPoster,
      season: snMatch ? `Season ${snMatch[1]}` : 'Season 1',
      isFiller: Boolean(ep?.filler),
      isSubbed: true,
      isDubbed: true,
    };
  });
}

async function fetchAnivexaAnimeSaltEmbedsByAniEp(aniId: number, epNum: number): Promise<any[]> {
  const cKey = `avx:salt:${aniId}:${epNum}`;
  const cached = cacheGet<any[]>(cKey);
  if (cached) return cached;

  const epJson = await fetchAnivexaJson(`/episodes/animesalt/${aniId}`, 6500);
  const rawEps = epJson?.animesalt?.episodes;
  const dubList = Array.isArray(rawEps?.dub) ? rawEps.dub : [];
  const subList = Array.isArray(rawEps?.sub) ? rawEps.sub : [];
  const match =
    dubList.find((e: any) => Number(e?.number) === epNum) ||
    subList.find((e: any) => Number(e?.number) === epNum);
  if (!match?.id) return [];

  const watchPath = `/${String(match.id).replace(/^\/+/, '')}`;
  const wJson = await fetchAnivexaJson(watchPath, 6500);
  const embeds = mapAnivexaEmbeds(wJson?.streams || []);
  if (embeds.length > 0) cacheSet(cKey, embeds, 1800);
  return embeds;
}

async function fetchRegionalCatalogFallback(): Promise<any[]> {
  try {
    const query = `
      query ($ids: [Int]) {
        Page(page: 1, perPage: 20) {
          media(id_in: $ids, type: ANIME, sort: POPULARITY_DESC) { ${MEDIA_FIELDS} }
        }
      }
    `;
    const data = await anilistQuery(query, { ids: REGIONAL_ANILIST_IDS });
    return (data?.Page?.media || []).map((m: any) => {
      const mapped = mapAniListMedia(m);
      return { ...mapped, id: `animesalt|${m.id}` };
    });
  } catch {
    return [];
  }
}

// ==================== High-Level API Methods ====================
export async function getHomeData() {
  const cached = cacheGet<any>('home:v5');
  if (cached) return cached;

  const query = `
    query {
      trending: Page(page: 1, perPage: 16) { media(type: ANIME, sort: TRENDING_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
      popular: Page(page: 1, perPage: 16) { media(type: ANIME, sort: POPULARITY_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
      airing: Page(page: 1, perPage: 16) { media(type: ANIME, status: RELEASING, sort: TRENDING_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
      favorite: Page(page: 1, perPage: 12) { media(type: ANIME, sort: FAVOURITES_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
      completed: Page(page: 1, perPage: 12) { media(type: ANIME, status: FINISHED, sort: END_DATE_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
      upcoming: Page(page: 1, perPage: 12) { media(type: ANIME, status: NOT_YET_RELEASED, sort: POPULARITY_DESC, isAdult: false) { ${MEDIA_FIELDS} } }
    }
  `;

  const [anilistRes, anikotoRes, saltRes] = await Promise.allSettled([
    anilistQuery(query),
    fetchAnikotoRecent(16),
    fetchAnimeSaltHome(),
  ]);

  const al = anilistRes.status === 'fulfilled' ? anilistRes.value : {};
  const trending = (al?.trending?.media || []).map(mapAniListMedia);
  const popular = (al?.popular?.media || []).map(mapAniListMedia);
  const airing = (al?.airing?.media || []).map(mapAniListMedia);
  const favorite = (al?.favorite?.media || []).map(mapAniListMedia);
  const completed = (al?.completed?.media || []).map(mapAniListMedia);
  const upcoming = (al?.upcoming?.media || []).map(mapAniListMedia);

  const anikotoItems = anikotoRes.status === 'fulfilled' ? anikotoRes.value.map(mapAnikotoItem) : [];
  let saltItems = saltRes.status === 'fulfilled' ? saltRes.value.slice(0, 20) : [];
  if (saltItems.length === 0) {
    saltItems = await fetchRegionalCatalogFallback();
  }

  const spotlight = (trending.length > 0 ? trending : anikotoItems).slice(0, 8);
  const latestEpisode = [
    ...anikotoItems.slice(0, 12),
    ...airing.slice(0, 12),
  ].filter((item, idx, arr) => arr.findIndex((x) => x.id === item.id) === idx);

  const result = {
    spotlight: spotlight.length > 0 ? spotlight : saltItems.slice(0, 6),
    trending: trending.length > 0 ? trending : saltItems,
    latestEpisode: latestEpisode.length > 0 ? latestEpisode : saltItems.slice(0, 16),
    top10: {
      day: (airing.length > 0 ? airing : popular).slice(0, 10),
      week: (trending.length > 0 ? trending : popular).slice(0, 10),
      month: (popular.length > 0 ? popular : trending).slice(0, 10),
    },
    topAiring: airing.length > 0 ? airing : saltItems.slice(0, 12),
    topUpcoming: upcoming,
    regional: saltItems,
    featuredAnimes: {
      topAiringAnimes: airing,
      mostPopularAnimes: popular,
      mostFavoriteAnimes: favorite,
      latestCompletedAnimes: completed.length > 0 ? completed : saltItems.slice(0, 12),
    },
  };

  if (result.spotlight.length > 0 || result.trending.length > 0 || result.latestEpisode.length > 0) {
    cacheSet('home:v5', result, 900); // 15 min
  }
  return result;
}

export async function searchAnime(q: string, page = 1) {
  const cleanQ = q.trim();
  if (!cleanQ) return { currentPage: page, hasNextPage: false, totalPages: 1, results: [] };

  const key = `search:${cleanQ.toLowerCase()}:${page}`;
  const cached = cacheGet<any>(key);
  if (cached) return cached;

  const query = `
    query ($search: String, $page: Int) {
      Page(page: $page, perPage: 20) {
        pageInfo { currentPage hasNextPage lastPage }
        media(search: $search, type: ANIME, isAdult: false) { ${MEDIA_FIELDS} }
      }
    }
  `;

  const [alRes, saltRes] = await Promise.allSettled([
    anilistQuery(query, { search: cleanQ, page }),
    page === 1 ? fetchAnimeSaltSearch(cleanQ) : Promise.resolve([]),
  ]);

  const alData = alRes.status === 'fulfilled' ? alRes.value?.Page : null;
  const alItems = (alData?.media || []).map(mapAniListMedia);
  const saltItems = saltRes.status === 'fulfilled' ? saltRes.value : [];

  // Put MegaPlay/AniList results first, followed by Hindi/Regional AnimeSalt results
  const combined = [...alItems, ...saltItems];
  const result = {
    currentPage: alData?.pageInfo?.currentPage || page,
    hasNextPage: Boolean(alData?.pageInfo?.hasNextPage),
    totalPages: alData?.pageInfo?.lastPage || 1,
    results: combined,
    animes: combined,
  };

  if (combined.length > 0) cacheSet(key, result, 1800);
  return result;
}

const GENRES_LIST = [
  'Action', 'Adventure', 'Comedy', 'Drama', 'Ecchi', 'Fantasy', 'Horror',
  'Mahou Shoujo', 'Mecha', 'Music', 'Mystery', 'Psychological', 'Romance',
  'Sci-Fi', 'Slice of Life', 'Sports', 'Supernatural', 'Thriller',
];

export function getGenresList() {
  return GENRES_LIST;
}

const CATEGORY_MAP: Record<string, { sort?: string[]; status?: string; format?: string; genre?: string }> = {
  'trending': { sort: ['TRENDING_DESC'] },
  'top-airing': { status: 'RELEASING', sort: ['TRENDING_DESC'] },
  'most-popular': { sort: ['POPULARITY_DESC'] },
  'most-favorite': { sort: ['FAVOURITES_DESC'] },
  'completed': { status: 'FINISHED', sort: ['END_DATE_DESC'] },
  'recently-added': { sort: ['START_DATE_DESC'] },
  'recently-updated': { status: 'RELEASING', sort: ['UPDATED_AT_DESC'] },
  'top-upcoming': { status: 'NOT_YET_RELEASED', sort: ['POPULARITY_DESC'] },
  'subbed-anime': { sort: ['TRENDING_DESC'] },
  'dubbed-anime': { sort: ['POPULARITY_DESC'] },
  'movie': { format: 'MOVIE', sort: ['POPULARITY_DESC'] },
  'tv': { format: 'TV', sort: ['POPULARITY_DESC'] },
  'ova': { format: 'OVA', sort: ['POPULARITY_DESC'] },
  'ona': { format: 'ONA', sort: ['POPULARITY_DESC'] },
  'special': { format: 'SPECIAL', sort: ['POPULARITY_DESC'] },
};

function normalizeGenreName(slug: string): string {
  const s = slug.toLowerCase().replace(/-/g, ' ');
  if (s === 'sci fi') return 'Sci-Fi';
  if (s === 'slice of life') return 'Slice of Life';
  if (s === 'mahou shoujo') return 'Mahou Shoujo';
  if (s === 'shonen' || s === 'shounen') return 'Action';
  if (s === 'shojo' || s === 'shoujo') return 'Romance';
  if (s === 'seinen') return 'Drama';
  return s.replace(/\b\w/g, (c) => c.toUpperCase());
}

export async function getCategoryData(category: string, page = 1, isGenre = false) {
  const cleanCat = category.trim().toLowerCase();
  const key = `cat:${isGenre ? 'g' : 'c'}:${cleanCat}:${page}`;
  const cached = cacheGet<any>(key);
  if (cached) return cached;

  const mapping = !isGenre ? CATEGORY_MAP[cleanCat] : undefined;
  const genre = isGenre || !mapping ? normalizeGenreName(cleanCat) : undefined;

  const query = `
    query ($page: Int, $sort: [MediaSort], $status: MediaStatus, $format: MediaFormat, $genre: String) {
      Page(page: $page, perPage: 24) {
        pageInfo { currentPage hasNextPage lastPage }
        media(type: ANIME, isAdult: false, sort: $sort, status: $status, format: $format, genre: $genre) {
          ${MEDIA_FIELDS}
        }
      }
    }
  `;

  const variables: Record<string, any> = {
    page,
    sort: mapping?.sort || ['POPULARITY_DESC'],
  };
  if (mapping?.status) variables.status = mapping.status;
  if (mapping?.format) variables.format = mapping.format;
  if (genre) variables.genre = genre;

  const data = await anilistQuery(query, variables);
  const pg = data?.Page;
  const items = (pg?.media || []).map(mapAniListMedia);
  const result = {
    currentPage: pg?.pageInfo?.currentPage || page,
    hasNextPage: Boolean(pg?.pageInfo?.hasNextPage),
    totalPages: pg?.pageInfo?.lastPage || 1,
    results: items,
    animes: items,
  };
  if (items.length > 0) cacheSet(key, result, 1800);
  return result;
}

export async function getScheduleData() {
  const cached = cacheGet<any>('schedule:today');
  if (cached) return cached;

  const nowSec = Math.floor(Date.now() / 1000);
  const startOfDay = nowSec - (nowSec % 86400);
  const endOfDay = startOfDay + 86400 * 2;

  const query = `
    query ($start: Int, $end: Int) {
      Page(page: 1, perPage: 25) {
        airingSchedules(airingAt_greater: $start, airingAt_lesser: $end, sort: TIME) {
          episode
          airingAt
          media {
            id
            title { romaji english }
            isAdult
          }
        }
      }
    }
  `;

  const data = await anilistQuery(query, { start: startOfDay, end: endOfDay });
  const schedules = (data?.Page?.airingSchedules || [])
    .filter((s: any) => s?.media && !s.media.isAdult)
    .map((s: any) => {
      const d = new Date(s.airingAt * 1000);
      const jst = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Tokyo',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).format(d);
      const title = s.media.title?.english || s.media.title?.romaji || 'Untitled';
      return {
        id: `megaplay|${s.media.id}`,
        title,
        japaneseTitle: s.media.title?.romaji || title,
        url: `/anime/${encodeURIComponent(`megaplay|${s.media.id}`)}`,
        airingEpisode: String(s.episode),
        airingTime: `${jst} JST`,
      };
    });

  const result = { results: schedules };
  if (schedules.length > 0) cacheSet('schedule:today', result, 1800);
  return result;
}

export async function getAnimeDetails(rawId: string) {
  const decoded = decodeURIComponent(rawId).trim();
  const key = `details:v4:${decoded}`;
  const cached = cacheGet<any>(key);
  if (cached) return cached;

  let provider = '';
  let slug = decoded;
  if (decoded.includes('|')) {
    const idx = decoded.indexOf('|');
    provider = decoded.slice(0, idx).toLowerCase();
    slug = decoded.slice(idx + 1);
  }

  // 1. AnimeSalt direct lookup (then self-hosted Anivexa-API VPS fallback for Vercel IPs!)
  if (provider === 'animesalt') {
    const isNumericSlug = /^\d+$/.test(slug);
    if (!isNumericSlug) {
      const salt = await fetchAnimeSaltDetails(slug);
      if (salt) {
        cacheSet(key, salt, 3600);
        return salt;
      }
    }
    try {
      const alData = await anilistQuery(
        isNumericSlug
          ? `query ($id: Int) { Media(id: $id, type: ANIME) { ${MEDIA_FIELDS} } }`
          : `query ($search: String) { Media(search: $search, type: ANIME) { ${MEDIA_FIELDS} } }`,
        isNumericSlug ? { id: parseInt(slug, 10) } : { search: slug.replace(/-/g, ' ') }
      );
      const m = alData?.Media;
      if (m?.id) {
        const base = mapAniListMedia(m);
        const avEps = await fetchAnivexaAnimeSaltEpisodes(m.id, base.poster);
        if (avEps.length > 0) {
          const detail = {
            ...base,
            id: `animesalt|${m.id}`,
            malID: m.idMal || undefined,
            alID: m.id,
            hasSub: true,
            hasDub: true,
            episodes: avEps,
            totalEpisodes: avEps.length,
            recommendations: [],
            relatedAnime: [],
          };
          cacheSet(key, detail, 3600);
          return detail;
        }
      }
    } catch {
      // fall through to MegaPlay below
    }
    // Fall back to AniList + MegaPlay if slug wasn't found on AnimeSalt / Anivexa
    slug = isNumericSlug ? slug : slug.replace(/-/g, ' ');
    provider = 'megaplay';
  }

  // 2. Anikoto numeric series fallback (`megaplay|ak-<seriesId>`)
  if (slug.startsWith('ak-')) {
    const sData = await fetchAnikotoSeries(slug.replace(/^ak-/, ''));
    if (sData?.anime) {
      const a = sData.anime;
      const title = a.title || 'Untitled';
      const poster = a.poster || '';
      const rawEps = Array.isArray(sData.episodes) ? sData.episodes : [];
      const episodes = rawEps.map((ep: any) => {
        const n = ep.number || 1;
        const embedId = ep.episode_embed_id || '';
        const epId = embedId
          ? `megaplay|s2-${embedId}-ani-${a.ani_id || 0}-mal-${a.mal_id || 0}-ep-${n}`
          : `megaplay|${a.ani_id || 0}-mal-${a.mal_id || 0}-ep-${n}`;
        return {
          id: epId,
          episodeId: epId,
          number: n,
          episodeNo: n,
          title: ep.title || `Episode ${n}`,
          name: ep.title || `Episode ${n}`,
          thumbnail: poster,
          season: 'Season 1',
          isFiller: false,
        };
      });
      const detail = {
        id: `megaplay|ak-${a.id}`,
        title,
        name: title,
        japaneseTitle: a.native || a.title,
        description: stripHtml(a.description),
        image: poster,
        poster,
        banner: a.background_image || poster,
        malID: a.mal_id || undefined,
        alID: a.ani_id || undefined,
        status: a.status || 'Finished',
        type: 'TV',
        genres: a.terms_by_type?.genre || [],
        hasSub: true,
        hasDub: Boolean(a.is_dub),
        episodes,
        totalEpisodes: episodes.length,
        relatedAnime: [],
        recommendations: [],
      };
      cacheSet(key, detail, 3600);
      return detail;
    }
  }

  // 3. AniList ID (numeric) or title/slug search -> official MegaPlay episode list
  const isNumeric = /^\d+$/.test(slug);
  const query = isNumeric
    ? `
      query ($id: Int) {
        Media(id: $id, type: ANIME) {
          ${MEDIA_FIELDS}
          recommendations(perPage: 10, sort: RATING_DESC) {
            nodes { mediaRecommendation { ${MEDIA_FIELDS} } }
          }
          relations {
            edges {
              relationType
              node { id type title { romaji english } coverImage { large } bannerImage format status averageScore episodes }
            }
          }
        }
      }
    `
    : `
      query ($search: String) {
        Media(search: $search, type: ANIME) {
          ${MEDIA_FIELDS}
          recommendations(perPage: 10, sort: RATING_DESC) {
            nodes { mediaRecommendation { ${MEDIA_FIELDS} } }
          }
          relations {
            edges {
              relationType
              node { id type title { romaji english } coverImage { large } bannerImage format status averageScore episodes }
            }
          }
        }
      }
    `;

  try {
    const data = await anilistQuery(
      query,
      isNumeric ? { id: parseInt(slug, 10) } : { search: slug.replace(/-/g, ' ') }
    );
    const m = data?.Media;
    if (m) {
      const base = mapAniListMedia(m);
      const epCount = Math.max(
        1,
        Math.min(
          m.nextAiringEpisode?.episode ? m.nextAiringEpisode.episode - 1 : m.episodes || 12,
          2000
        )
      );
      const malPart = m.idMal ? `-mal-${m.idMal}` : '';
      const episodes = Array.from({ length: epCount }, (_, i) => {
        const n = i + 1;
        const epId = `megaplay|${m.id}${malPart}-ep-${n}`;
        return {
          id: epId,
          episodeId: epId,
          number: n,
          episodeNo: n,
          title: `Episode ${n}`,
          name: `Episode ${n}`,
          thumbnail: base.poster,
          season: 'Season 1',
          isFiller: false,
          isSubbed: true,
          isDubbed: true,
        };
      });

      const recommendations = (m.recommendations?.nodes || [])
        .map((n: any) => n?.mediaRecommendation)
        .filter(Boolean)
        .map(mapAniListMedia);

      const relatedAnime = (m.relations?.edges || [])
        .filter((e: any) => e?.node?.type === 'ANIME')
        .slice(0, 10)
        .map((e: any) => mapAniListMedia(e.node));

      const detail = {
        ...base,
        malID: m.idMal || undefined,
        alID: m.id,
        hasSub: true,
        hasDub: true,
        totalEpisodes: epCount,
        episodes,
        recommendations,
        recommendedAnimes: recommendations,
        relatedAnime,
        relatedAnimes: relatedAnime,
        moreInfo: {
          Status: base.status,
          Format: base.format,
          Year: String(base.year || ''),
          'MAL Score': base.malScore,
          Genres: base.genres,
        },
      };
      cacheSet(key, detail, 3600);
      return detail;
    }
  } catch {
    // try AnimeSalt fallback below
  }

  // 4. Final fallback: AnimeSalt lookup (handles legacy desidubanime| slugs like `naruto`!)
  const saltFallback = await fetchAnimeSaltDetails(slug);
  if (saltFallback) {
    cacheSet(key, saltFallback, 3600);
    return saltFallback;
  }

  return null;
}

async function probeMegaPlayUrl(url: string): Promise<'ok' | 'missing' | 'unknown'> {
  try {
    const resp = await fetchWithTimeout(
      url,
      {
        headers: {
          'User-Agent': UA,
          Referer: 'https://kawai-sakura-flix.vercel.app/',
        },
      },
      3500
    );
    if (!resp.ok) return 'missing';
    const text = await resp.text();
    if (text.includes('<title>Error - MegaPlay</title>') || text.includes("We can't find the file")) {
      return 'missing';
    }
    if (text.includes('megaplay-player') || text.includes('data-id=')) {
      return 'ok';
    }
    return 'unknown';
  } catch {
    return 'unknown';
  }
}

async function resolveMegaPlayFallbackBySlug(slugOrTitle: string, epNum: string): Promise<any[]> {
  try {
    const cleanTitle = slugOrTitle
      .replace(/^movie:/i, '')
      .replace(/-\d+x\d+$/i, '')
      .replace(/-episode-\d+$/i, '')
      .replace(/-/g, ' ')
      .trim();
    if (!cleanTitle) return [];
    const data = await anilistQuery(
      `query ($search: String) { Media(search: $search, type: ANIME) { id idMal } }`,
      { search: cleanTitle }
    );
    const m = data?.Media;
    if (!m?.id) return [];
    const candidates: any[] = [];
    candidates.push({
      name: 'MegaPlay (SUB)',
      quality: 'MegaPlay (SUB)',
      server: 'MegaPlay (SUB)',
      url: `${MEGAPLAY_BASE}/stream/ani/${m.id}/${epNum}/sub?autoplay=1`,
      isM3U8: false,
    });
    candidates.push({
      name: 'MegaPlay (DUB)',
      quality: 'MegaPlay (DUB)',
      server: 'MegaPlay (DUB)',
      url: `${MEGAPLAY_BASE}/stream/ani/${m.id}/${epNum}/dub?autoplay=1`,
      isM3U8: false,
    });
    if (m.idMal) {
      candidates.push({
        name: 'MegaPlay MAL (SUB)',
        quality: 'MegaPlay MAL (SUB)',
        server: 'MegaPlay MAL (SUB)',
        url: `${MEGAPLAY_BASE}/stream/mal/${m.idMal}/${epNum}/sub?autoplay=1`,
        isM3U8: false,
      });
      candidates.push({
        name: 'MegaPlay MAL (DUB)',
        quality: 'MegaPlay MAL (DUB)',
        server: 'MegaPlay MAL (DUB)',
        url: `${MEGAPLAY_BASE}/stream/mal/${m.idMal}/${epNum}/dub?autoplay=1`,
        isM3U8: false,
      });
    }
    return candidates;
  } catch {
    return [];
  }
}

export async function getStreamData(rawId: string, queryEp?: string | null) {
  const decoded = decodeURIComponent(rawId).trim();
  const key = `stream:v5:${decoded}:${queryEp || ''}`;
  const cached = cacheGet<any>(key);
  if (cached) return cached;

  let provider = '';
  let epStr = decoded;
  if (decoded.includes('|')) {
    const idx = decoded.indexOf('|');
    provider = decoded.slice(0, idx).toLowerCase();
    epStr = decoded.slice(idx + 1);
  }

  let sources: any[] = [];
  const pushSource = (name: string, url: string) => {
    if (!url || sources.some((s) => s.url === url)) return;
    sources.push({
      name,
      quality: name,
      server: name,
      url,
      isM3U8: url.toLowerCase().includes('.m3u8'),
    });
  };

  if (provider === 'animesalt') {
    // Format from Anivexa: av-{aniId}-{sub|dub}-{epSlug}
    const avMatch = epStr.match(/^av-(\d+)-(sub|dub)-(.+)$/i);
    if (avMatch) {
      const [, aniIdStr, audio, epSlug] = avMatch;
      const wJson = await fetchAnivexaJson(`/watch/animesalt/${aniIdStr}/${audio}/${encodeURIComponent(epSlug)}`, 8500);
      mapAnivexaEmbeds(wJson?.streams || []).forEach((s) => pushSource(s.name, s.url));
      // Also attach MegaPlay SUB/DUB backup right after Hindi/Regional embeds!
      const epNumMatch = epSlug.match(/(\d+)x(\d+)$/) || epSlug.match(/-(\d+)$/);
      const epNum = epNumMatch ? epNumMatch[epNumMatch.length - 1] : queryEp || '1';
      pushSource('MegaPlay (SUB)', `${MEGAPLAY_BASE}/stream/ani/${aniIdStr}/${epNum}/sub?autoplay=1`);
      pushSource('MegaPlay (DUB)', `${MEGAPLAY_BASE}/stream/ani/${aniIdStr}/${epNum}/dub?autoplay=1`);
    } else {
      const saltSources = await fetchAnimeSaltStream(epStr);
      saltSources.forEach((s) => pushSource(s.name, s.url));
      // Fallback to self-hosted Anivexa-API VPS when direct AnimeSalt fetch is blocked on Vercel IP
      if (sources.length === 0) {
        const epMatch = epStr.match(/(\d+)x(\d+)$/) || epStr.match(/-(\d+)$/);
        const epNum = epMatch ? epMatch[epMatch.length - 1] : queryEp || '1';
        const cleanTitle = epStr
          .replace(/^movie:/i, '')
          .replace(/-\d+x\d+$/i, '')
          .replace(/-episode-\d+$/i, '')
          .replace(/-/g, ' ')
          .trim();
        if (cleanTitle) {
          try {
            const al = await anilistQuery(
              `query ($search: String) { Media(search: $search, type: ANIME) { id idMal } }`,
              { search: cleanTitle }
            );
            const aniId = al?.Media?.id;
            if (aniId) {
              const avEmbeds = await fetchAnivexaAnimeSaltEmbedsByAniEp(aniId, parseInt(epNum, 10) || 1);
              avEmbeds.forEach((s) => pushSource(s.name, s.url));
            }
          } catch {
            // continue to MegaPlay fallback
          }
        }
        const fallback = await resolveMegaPlayFallbackBySlug(epStr, epNum);
        fallback.forEach((s) => pushSource(s.name, s.url));
      }
    }
  } else if (provider === 'megaplay' || !provider) {
    // Parse URL-safe composite ID: s2-{embedId}-ani-{aniId}-mal-{malId}-ep-{epNum} OR {aniId}-mal-{malId}-ep-{epNum}
    const s2Match = epStr.match(/s2-([^-\s]+)/);
    const aniMatch = epStr.match(/ani-(\d+)/) || epStr.match(/^(\d+)(?:-|$|\?)/);
    const malMatch = epStr.match(/mal-(\d+)/);
    const epMatch = epStr.match(/(?:ep-|ep=)(\d+)/) || (queryEp ? [queryEp, queryEp] : null);

    const embedId = s2Match ? s2Match[1] : '';
    const aniId = aniMatch && aniMatch[1] !== '0' ? aniMatch[1] : '';
    const malId = malMatch && malMatch[1] !== '0' ? malMatch[1] : '';
    const epNum = epMatch ? epMatch[1] : '1';

    if (embedId) {
      pushSource('MegaPlay HD (SUB)', `${MEGAPLAY_BASE}/stream/s-2/${embedId}/sub?autoplay=1`);
      pushSource('MegaPlay HD (DUB)', `${MEGAPLAY_BASE}/stream/s-2/${embedId}/dub?autoplay=1`);
    }
    if (aniId) {
      pushSource('MegaPlay (SUB)', `${MEGAPLAY_BASE}/stream/ani/${aniId}/${epNum}/sub?autoplay=1`);
      pushSource('MegaPlay (DUB)', `${MEGAPLAY_BASE}/stream/ani/${aniId}/${epNum}/dub?autoplay=1`);
    }
    if (malId) {
      pushSource('MegaPlay MAL (SUB)', `${MEGAPLAY_BASE}/stream/mal/${malId}/${epNum}/sub?autoplay=1`);
      pushSource('MegaPlay MAL (DUB)', `${MEGAPLAY_BASE}/stream/mal/${malId}/${epNum}/dub?autoplay=1`);
    }

    // Legacy slug fallback (e.g. old saved `desidubanime|naruto-episode-1` URLs)
    if (sources.length === 0) {
      const cleanSlug = epStr.replace(/-(?:episode-\d+|\d+x\d+|\d+)$/, '');
      const saltTry = await fetchAnimeSaltStream(`${cleanSlug}-1x${epNum}`);
      saltTry.forEach((s) => pushSource(s.name, s.url));
    }

    // Bonus: attach Hindi/Tamil/Telugu AnimeSalt embeds from Anivexa-API VPS on the main Watch page!
    if (aniId) {
      const avEmbeds = await fetchAnivexaAnimeSaltEmbedsByAniEp(parseInt(aniId, 10), parseInt(epNum, 10) || 1);
      avEmbeds.forEach((s) => pushSource(s.name, s.url));
    }
  } else {
    // Legacy provider prefix (desidubanime| etc.) -> try AnimeSalt fallback
    const cleanSlug = epStr.replace(/-episode-(\d+)$/, '-1x$1');
    const saltTry = await fetchAnimeSaltStream(cleanSlug);
    saltTry.forEach((s) => pushSource(s.name, s.url));
  }

  // Filter/prioritize verified MegaPlay URLs (so broken `ani/101922/1/sub` drops behind working `mal/38000/1/sub`)
  if (sources.some((s) => s.url.includes('megaplay.buzz'))) {
    const checked = await Promise.all(
      sources.map(async (s) => {
        if (!s.url.includes('megaplay.buzz')) return { s, status: 'ok' as const };
        return { s, status: await probeMegaPlayUrl(s.url) };
      })
    );
    const verified = checked.filter((c) => c.status === 'ok').map((c) => c.s);
    const unknown = checked.filter((c) => c.status === 'unknown').map((c) => c.s);
    if (verified.length > 0 || unknown.length > 0) {
      sources = [...verified, ...unknown];
    }
  }

  const res = {
    headers: { Referer: 'https://kawai-sakura-flix.vercel.app/' },
    sources,
    servers: sources,
  };
  if (sources.length > 0) cacheSet(key, res, 1800);
  return res;
}

// Unified Router for both Vercel Serverless Function and Express
export async function handleAnimeApiRequest(
  rawPath: string,
  query: Record<string, string | string[] | undefined>
): Promise<{ status: number; body: any }> {
  const getQ = (k: string): string => {
    const v = query[k];
    return Array.isArray(v) ? v[0] || '' : v || '';
  };

  const path = '/' + rawPath.replace(/^\/+/, '').replace(/^api\/python\/?/, '');
  const cleanPath = path === '/' ? '/health' : path.replace(/\/+$/, '');

  try {
    if (cleanPath === '/health' || cleanPath === '/test') {
      return {
        status: 200,
        body: {
          status: 'online',
          active_providers: ['megaplay.buzz', 'graphql.anilist.co', 'anikotoapi.site', 'animesalt.cx (via self-hosted Anivexa-API VPS)'],
          disabled_providers: [{ name: 'desidubanime.me', reason: 'Cloudflare anti-bot challenge (HTTP 403)' }],
        },
      };
    }

    if (cleanPath === '/diag') {
      const diag: Record<string, any> = { region: process.env.VERCEL_REGION || 'local' };
      try {
        const r = await fetchWithTimeout(ANIMESALT_BASE, { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } }, 6000);
        const txt = await r.text();
        diag.animesalt_home = { status: r.status, bytes: txt.length, articles: (txt.match(/<article\b/gi) || []).length, title: (txt.match(/<title>([^<]+)<\/title>/i) || [])[1] || '' };
      } catch (e: any) {
        diag.animesalt_home = { error: e?.message || String(e) };
      }
      try {
        const r = await fetchWithTimeout(`${ANIMESALT_BASE}/episode/naruto-1x1/`, { headers: { 'User-Agent': UA, Referer: `${ANIMESALT_BASE}/` } }, 6000);
        const txt = await r.text();
        diag.animesalt_ep1 = { status: r.status, bytes: txt.length, hasRavok: txt.includes('ravok'), hasAbyss: txt.includes('player.php') };
      } catch (e: any) {
        diag.animesalt_ep1 = { error: e?.message || String(e) };
      }
      diag.megaplay_naruto_probe = await probeMegaPlayUrl(`${MEGAPLAY_BASE}/stream/ani/20/1/sub?autoplay=1`);
      diag.megaplay_ds_mal_probe = await probeMegaPlayUrl(`${MEGAPLAY_BASE}/stream/mal/38000/1/sub?autoplay=1`);
      try {
        const av = await fetchAnivexaJson('/map/20', 5000);
        diag.anivexa_vps = av?.mappings?.id === 20 ? { ok: true, url: ANIVEXA_URL, title: av.mappings.title } : { ok: false, url: ANIVEXA_URL };
      } catch (e: any) {
        diag.anivexa_vps = { ok: false, url: ANIVEXA_URL, error: e?.message || String(e) };
      }
      return { status: 200, body: diag };
    }

    if (cleanPath === '/home') {
      const data = await getHomeData();
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath === '/search') {
      const q = getQ('q') || getQ('keyword');
      const page = Math.max(1, parseInt(getQ('page') || '1', 10) || 1);
      const data = await searchAnime(q, page);
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath === '/genres') {
      return { status: 200, body: { success: true, data: getGenresList() } };
    }

    if (cleanPath.startsWith('/genre/')) {
      const genreId = decodeURIComponent(cleanPath.slice('/genre/'.length));
      const page = Math.max(1, parseInt(getQ('page') || '1', 10) || 1);
      const data = await getCategoryData(genreId, page, true);
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath === '/schedule') {
      const data = await getScheduleData();
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath.startsWith('/anime/')) {
      const id = cleanPath.slice('/anime/'.length);
      const data = await getAnimeDetails(id);
      if (!data) {
        return { status: 404, body: { success: false, error: `Anime not found: ${decodeURIComponent(id)}` } };
      }
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath.startsWith('/episodes/')) {
      const id = cleanPath.slice('/episodes/'.length);
      const data = await getAnimeDetails(id);
      return { status: 200, body: { success: true, data: data?.episodes || [] } };
    }

    if (cleanPath.startsWith('/stream/') || cleanPath.startsWith('/episode/')) {
      const prefixLen = cleanPath.startsWith('/stream/') ? '/stream/'.length : '/episode/'.length;
      const id = cleanPath.slice(prefixLen);
      const ep = getQ('ep') || null;
      const data = await getStreamData(id, ep);
      return { status: 200, body: { success: true, data } };
    }

    if (cleanPath === '/stream/trustWatch') {
      return { status: 200, body: { success: true, status: 200 } };
    }

    // Category routes (/trending, /top-airing, /most-popular, /movie, etc.)
    const cat = cleanPath.slice(1);
    const page = Math.max(1, parseInt(getQ('page') || '1', 10) || 1);
    const data = await getCategoryData(cat, page, false);
    return { status: 200, body: { success: true, data } };
  } catch (err: any) {
    return {
      status: 500,
      body: { success: false, error: err?.message || 'Internal server error' },
    };
  }
}
