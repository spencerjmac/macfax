'use client';

import { TeamSeason } from '@macfax/core/types';
import { TeamRanks } from '@macfax/core/lib/rankings';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { ChevronLeft } from 'lucide-react';
import SeasonSelect from './SeasonSelect';
import { recordWithConference } from './team/format';
import { seasonQuery } from './team/tabs';

interface TeamHeaderProps {
  team: TeamSeason;
  ranks: TeamRanks;
  /** The season shown (ending year). */
  seasonYear?: number;
  /** Set when viewing a past season (?season=); keeps it on the back link. */
  pastSeason?: number;
}

function HeroStat({ label, value, rank }: { label: string; value: string; rank: number | null }) {
  return (
    <div className="min-w-0">
      <span className="block font-sans font-semibold text-[11px] tracking-[0.08em] uppercase text-ink-fg2">{label}</span>
      <span className="font-mono font-semibold text-[18px] text-white">{value}</span>
      {rank != null && <span className="ml-1.5 font-mono text-[12px] text-ink-fg2">#{rank}</span>}
    </div>
  );
}

export default function TeamHeader({ team, ranks, seasonYear, pastSeason }: TeamHeaderProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const fmtEM = (v: number) => (v > 0 ? '+' : '') + v.toFixed(2);

  // Another season is a new server render; ?tab= (and anything else) carries over.
  const changeSeason = (year: number) => {
    if (year === seasonYear) return;
    router.push(`${pathname}${seasonQuery(searchParams.toString(), year)}`);
  };

  return (
    <header className="bg-ink text-white relative overflow-hidden">
      {/* teal glow */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{ background: 'radial-gradient(700px 300px at 92% -20%, rgba(64,144,128,0.18), transparent 60%)' }}
      />
      <div className="max-w-[1240px] mx-auto px-4 sm:px-8 pt-[30px] relative">
        {/* back */}
        <Link
          href={pastSeason ? `/ncaa/ratings?season=${pastSeason}` : '/ncaa/ratings'}
          className="inline-flex items-center gap-[7px] text-ink-fg2 hover:text-brand2 font-semibold text-[13px] pb-[22px] transition-colors"
        >
          <ChevronLeft className="w-4 h-4" strokeWidth={1.5} />
          Back to ratings
        </Link>

        <div className="flex flex-col md:flex-row md:items-end gap-5 md:gap-6 pb-[26px]">
          {/* logo + identity */}
          <div className="flex items-center gap-4 sm:gap-6 flex-1 min-w-0">
            {/* logo — white tile so dark logos are visible */}
            {team.logoUrl ? (
              <img
                src={team.logoUrl}
                alt={team.teamName}
                className="w-16 h-16 sm:w-[84px] sm:h-[84px] object-contain bg-white rounded-[16px] p-[9px] sm:p-[11px] shadow-[0_6px_18px_rgba(0,0,0,0.3)] shrink-0"
                onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
              />
            ) : (
              <div className="w-16 h-16 sm:w-[84px] sm:h-[84px] bg-white rounded-[16px] flex items-center justify-center text-2xl font-bold text-ink shrink-0">
                {team.teamName.charAt(0)}
              </div>
            )}

            <div className="flex-1 min-w-0">
              {/* line one: rank · conference · record, then the season */}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mb-[9px]">
                <span className="font-mono font-bold text-[12px] text-brand2 tracking-[0.1em] uppercase">
                  No. {team.rank}
                  <span className="text-ink-fg2 font-normal"> · {team.conference}</span>
                  {team.record && (
                    <span className="text-ink-fg2 font-normal"> · {recordWithConference(team.record, team.conference_record)}</span>
                  )}
                </span>
                <SeasonSelect
                  value={seasonYear}
                  onChange={changeSeason}
                  label={null}
                  className="font-mono text-[12px] text-white bg-white/10 border border-white/20 rounded px-2 py-1 focus:outline-none focus:ring-2 focus:ring-brand/60 [&>option]:text-ink"
                />
              </div>
              <h1 className="font-display font-bold text-[clamp(32px,5vw,60px)] leading-[0.95] uppercase tracking-[0.005em] m-0 text-white break-words">
                {team.teamName}
              </h1>
            </div>
          </div>

          {/* AdjEM hero; Off, Def, Tempo underneath */}
          <div className="shrink-0 md:text-right">
            <span className="block font-sans font-semibold text-[11px] tracking-[0.08em] uppercase text-ink-fg2 mb-2">
              Adj. Efficiency Margin
            </span>
            <span className="block font-mono font-bold text-[46px] leading-none text-brand2">
              {fmtEM(team.adjEM)}
            </span>
            <div className="mt-3 grid grid-cols-3 gap-x-5 md:justify-items-end">
              <HeroStat label="Off" value={team.adjO.toFixed(1)} rank={ranks.adjO} />
              <HeroStat label="Def" value={team.adjD.toFixed(1)} rank={ranks.adjD} />
              <HeroStat label="Tempo" value={team.adjTempo.toFixed(1)} rank={ranks.adjT} />
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
