'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { EfficiencyLandscapeData } from '@macfax/core/types';
import SocialSlide, { LOGO_SIZE, Logos, dateLine } from './SocialSlide';
import { PLOT, scale, spread, type Point } from './layout';
import type { SocialParams } from './useSocialMode';

const LINES = [
  { key: 'title', color: '#ED713A', width: 4, dash: undefined },
  { key: 'final4', color: '#30A2DA', width: 3, dash: '10,10' },
  { key: 'hit_miss', color: '#999', width: 3, dash: '10,10' },
] as const;

function Chart({ data }: { data: EfficiencyLandscapeData }) {
  const { lines } = data;
  const teams = data.teams.filter((team) => team.net >= lines.hit_miss);
  const defense = teams.map((team) => team.d_rate);
  const offense = teams.map((team) => team.o_rate);
  const dLo = Math.min(...defense), dHi = Math.max(...defense);
  const oLo = Math.min(...offense), oHi = Math.max(...offense);
  const inset = LOGO_SIZE / 2 + 4;
  // Adj D runs right to left: lower is better, so better defenses sit to the right
  const x = scale(dHi, dLo, PLOT.left + inset, PLOT.right - inset);
  const y = scale(oLo, oHi, PLOT.bottom - inset, PLOT.top + inset);
  // A line is o = d + net; draw it past the data on both sides and let the clip trim it
  const reach = (dHi - dLo) + (oHi - oLo);
  const ends = (net: number): [Point, Point] => [
    { x: x(dLo - reach), y: y(dLo - reach + net) },
    { x: x(dHi + reach), y: y(dHi + reach + net) },
  ];
  const side = (p: Point) =>
    LINES.map((line) => {
      const [a, b] = ends(lines[line.key]);
      return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x) > 0 ? '1' : '0';
    }).join('');
  const points = spread(teams.map((team) => ({ x: x(team.d_rate), y: y(team.o_rate) })), LOGO_SIZE, side);

  return (
    <>
      <clipPath id="social-plot">
        <rect x={PLOT.left} y={PLOT.top} width={PLOT.right - PLOT.left} height={PLOT.bottom - PLOT.top} />
      </clipPath>
      <g clipPath="url(#social-plot)">
        {LINES.map((line) => {
          const [a, b] = ends(lines[line.key]);
          return (
            <line key={line.key} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
              stroke={line.color} strokeWidth={line.width} strokeDasharray={line.dash} />
          );
        })}
      </g>
      <Logos teams={teams.map((team) => ({ slug: team.team_slug, logoUrl: team.logo_url }))} points={points} />
    </>
  );
}

export default function LandscapeSocial({ season, through }: SocialParams) {
  const [data, setData] = useState<EfficiencyLandscapeData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getLandscape({ season }).then(setData).catch((e) => setError(String(e)));
  }, [season]);

  return (
    <SocialSlide
      title="THE LANDSCAPE"
      subtitle={data ? dateLine(data.season, data.is_pre_tournament, through ?? data.through_date) : ''}
      error={error}
    >
      {data && <Chart data={data} />}
    </SocialSlide>
  );
}
