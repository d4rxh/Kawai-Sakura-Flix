import React, { useState, useEffect, useMemo } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useApi } from '../services/api';
import { LoaderCircle, AlertTriangle, ChevronLeft, List, Grid2X2, Search } from 'lucide-react';
import { VideoPlayer } from '../components/VideoPlayer';
import { motion } from 'framer-motion';

export const RegionalWatch: React.FC = () => {
    const { animeId, episodeNumber } = useParams<{ animeId: string, episodeNumber: string }>();
    const navigate = useNavigate();
    const [epSearch, setEpSearch] = useState('');
    const [viewMode, setViewMode] = useState<'list' | 'grid'>('list');
    const [selectedSeasonIdx, setSelectedSeasonIdx] = useState(0);

    const { data: animeData, isLoading, isError, error } = useApi<any>(
        animeId ? `/anime/${animeId}` : ''
    );

    const isMovie = episodeNumber === 'movie';
    const episodes = useMemo(() => animeData?.episodes || [], [animeData]);

    const currentEp = useMemo(() => {
        if (!episodes || episodes.length === 0) return null;
        const decoded = decodeURIComponent(episodeNumber || '');
        const found = episodes.find((e: any) => 
            String(e.number) === String(episodeNumber) || 
            String(e.number) === decoded ||
            String(Math.floor(Number(e.number))) === episodeNumber ||
            e.id === episodeNumber ||
            e.id === decoded
        );
        return found || episodes[0];
    }, [episodes, episodeNumber]);

    const currentIndex = useMemo(() => {
        if (!currentEp || !episodes.length) return -1;
        return episodes.findIndex((e: any) => e.id === currentEp.id);
    }, [currentEp, episodes]);

    const prevEp = currentIndex > 0 ? episodes[currentIndex - 1] : null;
    const nextEp = currentIndex !== -1 && currentIndex < episodes.length - 1 ? episodes[currentIndex + 1] : null;

    const handleNavigate = (direction: 'prev' | 'next') => {
        const target = direction === 'next' ? nextEp : prevEp;
        if (target) {
            navigate(`/regional/watch/${encodeURIComponent(animeId || '')}/${encodeURIComponent(target.id)}`);
        }
    };

    const seasonsMap: Record<string, any[]> = {};
    if (episodes && Array.isArray(episodes)) {
        episodes.forEach((ep: any) => {
            const s = ep.season || 'Season 1';
            const sTitle = s.startsWith('Season') ? s : `Season ${s}`;
            if (!seasonsMap[sTitle]) seasonsMap[sTitle] = [];
            seasonsMap[sTitle].push(ep);
        });
    }
    const seasons = Object.entries(seasonsMap).map(([title, eps]) => ({ title, episodes: eps }));

    useEffect(() => {
        if (seasons.length > 0 && !isMovie && currentEp) {
            const playingSeasonIdx = seasons.findIndex(s => s.episodes.some((e: any) => e.id === currentEp.id));
            if (playingSeasonIdx !== -1) setSelectedSeasonIdx(playingSeasonIdx);
        }
    }, [seasons.length, currentEp?.id, isMovie]);

    if (isLoading) return (
        <div className="min-h-screen flex flex-col items-center justify-center gap-4" style={{ background: '#0a0008' }}>
            <LoaderCircle className="w-12 h-12 animate-spin text-pink-400" />
            <span className="font-bold text-sm tracking-widest uppercase text-pink-300">Loading Stream...</span>
        </div>
    );

    if (isError || !animeData || Object.keys(animeData).length === 0 || (!isMovie && !currentEp)) return (
        <div className="min-h-screen flex flex-col items-center justify-center gap-6" style={{ background: '#0a0008' }}>
            <AlertTriangle className="w-16 h-16 text-red-400 opacity-50" />
            <div className="text-center">
                <h1 className="text-2xl font-bold text-white uppercase tracking-widest mb-2">Error</h1>
                <p className="text-zinc-500 text-sm">{error?.message || "Episode data not found."}</p>
            </div>
            <button onClick={() => navigate(`/regional/anime/${animeId}`)}
                className="px-6 py-3 rounded-xl font-bold text-sm uppercase tracking-wider text-pink-300 transition-all"
                style={{ border: '1px solid rgba(244,114,182,0.3)', background: 'rgba(244,114,182,0.08)' }}>
                ← Back to Anime
            </button>
        </div>
    );

    const activeSeasonEps = seasons[selectedSeasonIdx]?.episodes || episodes;
    const filteredEpisodes = activeSeasonEps.filter((ep: any) =>
        ep.number.toString().includes(epSearch) ||
        (ep.title && ep.title.toLowerCase().includes(epSearch.toLowerCase()))
    );

    const currentEpTitle = isMovie 
        ? animeData.title 
        : (currentEp?.title || `Episode ${currentEp?.number || episodeNumber}`);

    const pinkBorder = { borderColor: 'rgba(244,114,182,0.15)' };
    const pinkBg = { background: 'linear-gradient(180deg, #1a0018 0%, #0a0008 100%)' };

    return (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.4 }}
            className="min-h-screen pt-14 md:pt-20 pb-16 text-zinc-200 relative"
            style={{ background: '#0a0008' }}>

            <div className="max-w-[1800px] mx-auto w-full px-2 md:px-6">

                {/* Header */}
                <div className="flex flex-col md:flex-row md:items-center justify-between mb-4 gap-2 border-b pb-3 md:pb-4"
                    style={pinkBorder}>
                    <div>
                        <button onClick={() => navigate(`/regional/anime/${animeId}`)}
                            className="flex items-center gap-1.5 text-xs font-bold text-pink-400 uppercase tracking-widest hover:text-white mb-1 transition-colors">
                            <ChevronLeft className="w-3 h-3" /> Back to Anime
                        </button>
                        <h1 className="text-lg md:text-2xl font-bold tracking-tight text-white truncate max-w-2xl leading-tight">
                            {currentEpTitle}
                        </h1>
                        <p className="text-zinc-500 text-xs font-mono">{animeData.title}</p>
                    </div>
                    <span className="text-pink-400 text-[9px] font-bold uppercase border px-2 py-1 rounded-lg self-start md:self-auto"
                        style={{ borderColor: 'rgba(244,114,182,0.3)', background: 'rgba(244,114,182,0.08)' }}>
                        ✿ Regional
                    </span>
                </div>

                {/* Layout */}
                <div className="flex flex-col lg:flex-row gap-4 lg:gap-6">

                    {/* Video Player Column */}
                    <div className="flex-1 min-w-0 flex flex-col gap-3">
                        {isMovie ? (
                            <div className="relative w-full aspect-video bg-black rounded-xl overflow-hidden shadow-2xl border" style={pinkBorder}>
                                <iframe
                                    src={animeData.movie_players?.[0] || ''}
                                    className="w-full h-full border-none"
                                    allowFullScreen
                                    referrerPolicy="strict-origin-when-cross-origin"
                                    allow="autoplay; fullscreen; picture-in-picture"
                                />
                            </div>
                        ) : currentEp ? (
                            <VideoPlayer 
                                episodeId={currentEp.id}
                                currentEp={currentEp}
                                changeEpisode={handleNavigate}
                                hasPrevEp={!!prevEp}
                                hasNextEp={!!nextEp}
                            />
                        ) : null}
                    </div>

                    {/* Episode List Column */}
                    {!isMovie && (
                        <div className="w-full lg:w-[380px] flex-shrink-0">
                            <div className="flex flex-col rounded-xl overflow-hidden h-[420px] md:h-[560px] lg:h-[calc(100vh-140px)] lg:sticky lg:top-24"
                                style={{ ...pinkBg, border: '1px solid rgba(244,114,182,0.15)', boxShadow: '0 8px 32px rgba(244,114,182,0.08)' }}>

                                {/* List Header */}
                                <div className="p-3 border-b space-y-3" style={{ background: 'rgba(244,114,182,0.05)', borderColor: 'rgba(244,114,182,0.12)' }}>
                                    <div className="flex justify-between items-center">
                                        <h3 className="font-bold text-white text-sm flex items-center gap-2">
                                            <List className="w-4 h-4 text-pink-400" /> Episodes
                                        </h3>
                                        <div className="flex items-center gap-2">
                                            <div className="flex rounded-lg border p-0.5" style={{ background: '#0a0008', borderColor: 'rgba(244,114,182,0.15)' }}>
                                                <button onClick={() => setViewMode('list')}
                                                    className={`p-1.5 rounded-md transition-colors ${viewMode === 'list' ? 'text-black' : 'text-zinc-500 hover:text-white'}`}
                                                    style={viewMode === 'list' ? { background: 'linear-gradient(135deg, #f472b6, #ec4899)' } : {}}>
                                                    <List className="w-3.5 h-3.5" />
                                                </button>
                                                <button onClick={() => setViewMode('grid')}
                                                    className={`p-1.5 rounded-md transition-colors ${viewMode === 'grid' ? 'text-black' : 'text-zinc-500 hover:text-white'}`}
                                                    style={viewMode === 'grid' ? { background: 'linear-gradient(135deg, #f472b6, #ec4899)' } : {}}>
                                                    <Grid2X2 className="w-3.5 h-3.5" />
                                                </button>
                                            </div>
                                            <span className="text-[10px] font-mono text-zinc-500 px-2 py-1 rounded-lg border" style={pinkBorder}>
                                                {activeSeasonEps.length}
                                            </span>
                                        </div>
                                    </div>

                                    {/* Search + Season */}
                                    <div className="space-y-2">
                                        <div className="relative">
                                            <Search className="absolute left-3 top-2.5 w-3.5 h-3.5 text-zinc-500" />
                                            <input type="text" placeholder="Search episode..."
                                                value={epSearch} onChange={(e) => setEpSearch(e.target.value)}
                                                className="w-full border rounded-lg py-2 pl-9 pr-3 text-xs text-white placeholder-zinc-600 focus:outline-none transition-colors"
                                                style={{ background: '#0a0008', borderColor: 'rgba(244,114,182,0.15)' }}
                                            />
                                        </div>
                                        {seasons.length > 1 && (
                                            <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-hide">
                                                {seasons.map((season, idx) => (
                                                    <button key={idx} onClick={() => setSelectedSeasonIdx(idx)}
                                                        className={`px-3 py-1.5 text-[10px] font-bold uppercase tracking-widest whitespace-nowrap rounded-lg transition-colors border ${selectedSeasonIdx === idx ? 'text-black' : 'text-zinc-400 hover:text-white'}`}
                                                        style={selectedSeasonIdx === idx
                                                            ? { background: 'linear-gradient(135deg, #f472b6, #ec4899)', borderColor: '#f472b6' }
                                                            : { background: '#0a0008', borderColor: 'rgba(244,114,182,0.15)' }}>
                                                        {season.title}
                                                    </button>
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                </div>

                                {/* Episode List */}
                                <div className="flex-1 overflow-y-auto scrollbar-hide p-2">
                                    {filteredEpisodes.length > 0 ? (
                                        viewMode === 'list' ? (
                                            <div className="space-y-1">
                                                {filteredEpisodes.map((ep: any) => {
                                                    const isActive = currentEp?.id === ep.id || String(ep.number) === String(episodeNumber);
                                                    return (
                                                        <Link key={ep.id} to={`/regional/watch/${encodeURIComponent(animeId || '')}/${encodeURIComponent(ep.id)}`}
                                                            className={`flex items-center gap-2 p-2 rounded-lg group transition-all border-l-2 ${isActive ? '' : 'border-transparent hover:border-pink-500/30'}`}
                                                            style={isActive ? { background: 'rgba(244,114,182,0.1)', borderLeftColor: '#f472b6' } : {}}>
                                                            <div className={`w-7 h-6 flex items-center justify-center rounded-md font-mono text-[10px] font-bold flex-shrink-0 ${isActive ? 'text-black' : 'text-zinc-500 group-hover:text-white bg-dark-800'}`}
                                                                style={isActive ? { background: 'linear-gradient(135deg, #f472b6, #ec4899)' } : {}}>
                                                                {ep.number}
                                                            </div>
                                                            <div className={`text-[10px] font-bold truncate ${isActive ? 'text-white' : 'text-zinc-400 group-hover:text-zinc-200'}`}>
                                                                {ep.title || `Episode ${ep.number}`}
                                                            </div>
                                                        </Link>
                                                    );
                                                })}
                                            </div>
                                        ) : (
                                            <div className="grid grid-cols-5 md:grid-cols-4 lg:grid-cols-5 gap-1.5">
                                                {filteredEpisodes.map((ep: any) => {
                                                    const isActive = currentEp?.id === ep.id || String(ep.number) === String(episodeNumber);
                                                    return (
                                                        <Link key={ep.id} to={`/regional/watch/${encodeURIComponent(animeId || '')}/${encodeURIComponent(ep.id)}`}
                                                            className={`aspect-square flex items-center justify-center rounded-lg border transition-all ${isActive ? 'text-black font-bold' : 'text-zinc-400 hover:text-white'}`}
                                                            style={isActive
                                                                ? { background: 'linear-gradient(135deg, #f472b6, #ec4899)', borderColor: '#f472b6' }
                                                                : { background: 'rgba(244,114,182,0.05)', borderColor: 'rgba(244,114,182,0.12)' }}>
                                                            <span className="text-xs font-mono">{ep.number}</span>
                                                        </Link>
                                                    );
                                                })}
                                            </div>
                                        )
                                    ) : (
                                        <div className="flex flex-col items-center justify-center h-full text-zinc-500 p-8 text-center">
                                            <AlertTriangle className="w-8 h-8 mb-2 opacity-50" />
                                            <p className="text-xs uppercase font-bold">No episodes found</p>
                                        </div>
                                    )}
                                </div>
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </motion.div>
    );
};
