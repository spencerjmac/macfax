'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { MatchupResult } from '@macfax/core/types';
import { statLines, wholePercents, wholeScores, type StatLine } from '@/lib/matchupSlide';
import SocialSlide from './SocialSlide';
import type { SocialParams } from './useSocialMode';

const INK = '#111827';
const MUTED = '#6b7280';
const FAINT = '#9ca3af';
const RULE = '#e5e7eb';
const SIDE = 330; // width of a team's column in the stat rows
const MIDDLE = 300; // width of the label column

function Logo({ src }: { src: string | null }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src ?? ''} alt="" width={300} height={240} style={{ width: 300, height: 240, objectFit: 'contain' }} />;
}

/** A big figure on each side of a small caps label: win probability, projected score. */
function FigureRow({ label, a, b, height, size, dim }: {
  label: string;
  a: string;
  b: string;
  height: number;
  size: number;
  /** which figure is drawn lighter (the underdog's probability) */
  dim?: 'a' | 'b';
}) {
  const figure = (text: string, side: 'a' | 'b') => (
    <div data-cell className="text-center" style={{ width: SIDE + 50 }}>
      <span data-text={label === 'Win probability' ? 'prob' : 'score'} className="font-bold whitespace-nowrap"
        style={{ fontSize: size, lineHeight: `${height}px`, color: dim === side ? FAINT : INK }}>
        {text}
      </span>
    </div>
  );
  return (
    <div className="flex items-center justify-center" style={{ height }}>
      {figure(a, 'a')}
      <div data-cell className="text-center" style={{ width: MIDDLE - 100 }}>
        <span data-text="label" className="uppercase whitespace-nowrap"
          style={{ fontSize: 24, letterSpacing: 2, color: MUTED }}>{label}</span>
      </div>
      {figure(b, 'b')}
    </div>
  );
}

function StatRow({ line }: { line: StatLine }) {
  const side = (which: 'a' | 'b') => {
    const { text, rank } = line[which];
    const best = line.better === which;
    const value = (
      <span data-text="stat" className="whitespace-nowrap font-medium"
        style={{ fontSize: 40, lineHeight: '52px', padding: '0 14px', borderRadius: 8,
          background: best ? INK : 'transparent', color: best ? '#fff' : INK }}>
        {text}
      </span>
    );
    const rankText = <span data-text="rank" style={{ fontSize: 26, color: MUTED }}>{`#${rank}`}</span>;
    return (
      <div data-cell className={`flex items-center gap-3 ${which === 'a' ? 'justify-end' : 'justify-start'}`}
        style={{ width: SIDE }}>
        {which === 'a' ? <>{rankText}{value}</> : <>{value}{rankText}</>}
      </div>
    );
  };
  return (
    <div className="flex items-center justify-center" style={{ height: 86, borderBottom: `1px solid ${RULE}`,
      margin: '0 40px' }}>
      {side('a')}
      <div data-cell className="text-center" style={{ width: MIDDLE }}>
        <span data-text="label" className="uppercase whitespace-nowrap"
          style={{ fontSize: 24, letterSpacing: 2, color: MUTED }}>{line.label}</span>
      </div>
      {side('b')}
    </div>
  );
}

function Body({ result, lines }: { result: MatchupResult; lines: StatLine[] }) {
  const { teamA, teamB, forecast, site } = result;
  const [probA, probB] = wholePercents(forecast.prob_a);
  const [scoreA, scoreB] = wholeScores(forecast.pts_a, forecast.pts_b, forecast.margin);
  const team = (t: MatchupResult['teamA']) => (
    <div data-cell className="text-center" style={{ width: 410 }}>
      <Logo src={t.logo_url} />
      <div data-text="record" style={{ fontSize: 42, lineHeight: '50px', color: MUTED }}>{t.record}</div>
    </div>
  );
  return (
    <div style={{ paddingTop: 28 }}>
      <div className="flex items-start justify-center">
        {team(teamA)}
        <div data-cell className="text-center" style={{ width: 140, paddingTop: 90 }}>
          <span data-text="site" style={{ fontSize: 56, fontWeight: 300, color: MUTED }}>
            {site === 'neutral' ? 'vs' : '@'}
          </span>
        </div>
        {team(teamB)}
      </div>
      <div style={{ height: 20 }} />
      <FigureRow label="Win probability" a={`${probA}%`} b={`${probB}%`} height={120} size={104}
        dim={probA === probB ? undefined : probA > probB ? 'b' : 'a'} />
      <div style={{ height: 14 }} />
      <FigureRow label="Projected score" a={String(scoreA)} b={String(scoreB)} height={110} size={88} />
      <div style={{ height: 24 }} />
      {lines.map((line) => <StatRow key={line.label} line={line} />)}
    </div>
  );
}

export default function MatchupSocial({ teamA, teamB, site, when }: SocialParams) {
  const [data, setData] = useState<{ result: MatchupResult; lines: StatLine[] } | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const missing = !teamA || !teamB || !site || !when;
  const error = missing ? '?teamA, ?teamB, ?site and ?when are required' : failure;

  useEffect(() => {
    if (!teamA || !teamB || !site || !when) return;
    Promise.all([api.getMatchup(teamA, teamB, site), api.getRankings()])
      .then(([result, rows]) => setData({ result, lines: statLines(rows, result.teamA.slug, result.teamB.slug) }))
      .catch((e) => setFailure(String(e)));
  }, [teamA, teamB, site, when]);

  return (
    <SocialSlide title="MATCHUP" subtitle={when ?? ''} error={error}
      body={data && <Body result={data.result} lines={data.lines} />} />
  );
}
