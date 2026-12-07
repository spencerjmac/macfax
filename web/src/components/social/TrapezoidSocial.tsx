'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { TrapezoidData } from '@macfax/core/types';
import SocialSlide, { Axes, Logos, dateLine } from './SocialSlide';
import { PLOT, fit, scale, spread, type Point } from './layout';
import type { SocialParams } from './useSocialMode';

const CONTENDERS = 35;

function insidePolygon(p: Point, polygon: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[i];
    const b = polygon[j];
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

function Chart({ data, count }: { data: TrapezoidData; count: number }) {
  const t = data.trapezoid;
  const teams = data.teams.slice(0, count);
  // wide enough for the whole trapezoid, whose corners can lie beyond the teams shown
  const tempo = fit([...teams.map((team) => team.adj_tempo), t.x_left_top, t.x_right_top]);
  const em = fit(teams.map((team) => team.adj_em));
  const x = scale(tempo[0], tempo[1], PLOT.left, PLOT.right);
  const y = scale(em[1], em[0], PLOT.top, PLOT.bottom);
  const polygon = [
    { x: x(t.x_left_top), y: y(t.y_top) },
    { x: x(t.x_right_top), y: y(t.y_top) },
    { x: x(t.x_right_bot), y: y(t.y_bot) },
    { x: x(t.x_left_bot), y: y(t.y_bot) },
  ];
  const points = spread(
    teams.map((team) => ({ x: x(team.adj_tempo), y: y(team.adj_em) })),
    (p) => String(insidePolygon(p, polygon)),
  );
  return (
    <>
      <Axes x={tempo} y={[em[1], em[0]]} xTitle="Tempo (possessions per 40 min)" yTitle="Net rating (AdjEM)" />
      {/* the net rating range fits the teams, so the shape is clipped should it ever reach past them */}
      <clipPath id="social-plot">
        <rect x={PLOT.left} y={PLOT.top} width={PLOT.right - PLOT.left} height={PLOT.bottom - PLOT.top} />
      </clipPath>
      <polygon
        clipPath="url(#social-plot)"
        points={polygon.map((p) => `${p.x},${p.y}`).join(' ')}
        fill="rgba(255,107,107,0.12)"
        stroke="#ff6b6b"
        strokeWidth={4}
      />
      <Logos teams={teams.map((team) => ({ slug: team.team_slug, logoUrl: team.logo_url }))} points={points} />
    </>
  );
}

export default function TrapezoidSocial({ season, through, count = CONTENDERS }: SocialParams) {
  const [data, setData] = useState<TrapezoidData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getTrapezoid({ season, top: count }).then(setData).catch((e) => setError(String(e)));
  }, [season, count]);

  return (
    <SocialSlide
      title="THE TRAPEZOID"
      subtitle={data ? dateLine(data.meta.season, data.meta.is_pre_tournament, through ?? data.meta.through_date) : ''}
      credit="Trapezoid concept: Ryan Hammer"
      error={error}
    >
      {data && <Chart data={data} count={count} />}
    </SocialSlide>
  );
}
