# 🌸 Kawai Sakura Flix (カワイ・サクラ・フリックス)

<div align="center">

![Sakura Flix Banner](public/logo.jpg)

### ✨ *A Modern, Lightning-Fast & Aesthetic Anime Streaming Experience* ✨

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/d4rxh/Kawai-Sakura-Flix)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://reactjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-5.0-646CFF?style=for-the-badge&logo=vite&logoColor=white)](https://vitejs.dev/)
[![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)
[![License](https://img.shields.io/badge/License-MIT-pink?style=for-the-badge)](LICENSE)

[Live Demo](#) • [Features](#-key-features) • [Installation](#-getting-started) • [Deployment](#-vercel-deployment) • [Architecture](#-architecture)

---

</div>

## 🌟 Overview

**Kawai Sakura Flix** is an anime streaming web platform built with cutting-edge web technologies. Designed with elegance, smooth animations, and high performance in mind, it delivers a seamless anime watching experience with multiple streaming providers, server selection, auto-generated sitemaps for SEO, and complete responsiveness across all screen sizes.

---

## 🚀 Key Features

- **🌸 Kawaii & Modern Aesthetics**: Gorgeous glassmorphic cherry-blossom themed UI with smooth micro-interactions powered by Framer Motion.
- **⚡ Blazing Fast Streaming**: Integrated **Plyr** and **HLS.js** for buffer-free playback, custom quality selection, and subtitles/dub support.
- **🔄 Multi-Provider Fallback**: Dynamic routing supporting multi-server providers (`DesiDubAnime`, `AnimeSalt`, and more) for high stream availability.
- **🔍 Instant Search & Suggestions**: Real-time query search with autocomplete suggestions, genre filters, and trending carousels.
- **📑 Detailed Anime Profiles**: Synopses, character details, related seasons, trailers, and MyAnimeList (MAL) scores.
- **🗺️ Automated SEO & Sitemaps**: Dynamic prebuild script generates updated XML sitemaps for maximum search engine indexation.
- **🛡️ Production Ready for Vercel**: Pre-configured `vercel.json` with reverse-proxy rewrites for API and CORS handling.
- **📱 Fully Responsive**: Pixel-perfect layout adapted for smartphones, tablets, laptops, and ultra-wide desktop monitors.

---

## 🛠️ Tech Stack

| Category | Technologies |
| :--- | :--- |
| **Frontend Framework** | [React 19](https://react.dev/), [TypeScript](https://www.typescriptlang.org/) |
| **Bundler & Tooling** | [Vite 5](https://vitejs.dev/), [Node.js](https://nodejs.org/) / [Bun](https://bun.sh/) |
| **Styling & Motion** | [Tailwind CSS](https://tailwindcss.com/), [Framer Motion](https://www.framer.com/motion), [Lucide React](https://lucide.dev/) |
| **Video Playback** | [Plyr](https://plyr.io/), [HLS.js](https://github.com/video-dev/hls.js) |
| **Data Fetching** | [TanStack React Query](https://tanstack.com/query), [Axios](https://axios-http.com/) |
| **Deployment** | [Vercel](https://vercel.com/) |

---

## 📂 Project Structure

```bash
Sakura-Flix/
├── api/                  # Serverless function handlers
├── components/           # Reusable UI components (Navbar, Player, Cards, etc.)
├── context/              # Global React contexts (Auth, Theme, Settings)
├── pages/                # Application routes
│   ├── AnimeDetail.tsx   # Detailed anime page
│   ├── Home.tsx          # Homepage with spotlights & trending
│   ├── Watch.tsx         # Video player streaming page
│   └── Search.tsx        # Search & genre explorer
├── public/               # Static assets & sitemap.xml
│   ├── logo.jpg          # Kawai Sakura Flix brand logo
│   └── sitemap.xml       # Dynamic SEO sitemap
├── scripts/              # Build & sitemap generator scripts
├── services/             # API client, config & proxy helpers
├── types.ts              # TypeScript interface definitions
├── vercel.json           # Vercel deployment & rewrite rules
├── vite.config.ts        # Vite configuration
└── package.json          # Dependencies & build scripts
```

---

## 💻 Getting Started

### Prerequisites

- **Node.js** (v18 or higher recommended) or **Bun**
- **npm** or **bun** / **yarn** / **pnpm**

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/d4rxh/Kawai-Sakura-Flix.git
   cd Kawai-Sakura-Flix
   ```

2. **Install dependencies:**
   ```bash
   npm install
   # or with bun
   bun install
   ```

3. **Start the local development server:**
   ```bash
   npm run dev
   # or
   bun run dev
   ```

4. **Open your browser:**
   Navigate to `http://localhost:3000` (or the port indicated in your terminal).

---

## 📦 Building for Production

To test the production build locally:

```bash
npm run build
npm run preview
```

The build command will:
1. Run `prebuild` to generate the latest `public/sitemap.xml`.
2. Compile and minify the application into the `dist/` directory using Vite.

---

## ☁️ Vercel Deployment

This project is already pre-configured for direct deployment on **Vercel**:

1. Push your changes to GitHub on the `main` branch.
2. Link the repository to your [Vercel Dashboard](https://vercel.com/).
3. Vercel will automatically detect the Vite build framework:
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. The included `vercel.json` will route all `/api/*` requests and handle single-page application (SPA) routing effortlessly.

---

## 🤝 Contributing

Contributions are warmly welcomed!
1. Fork the Project.
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`).
3. Commit your Changes (`git commit -m 'feat: Add some AmazingFeature'`).
4. Push to the Branch (`git push origin feature/AmazingFeature`).
5. Open a Pull Request.

---

## 📜 License

Distributed under the MIT License. See `LICENSE` for more information.

---

<div align="center">
  <sub>Made with 💖 for anime lovers everywhere by <a href="https://github.com/d4rxh">d4rxh</a></sub>
</div>
