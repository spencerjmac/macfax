'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { EfficiencyLandscapeData } from '@macfax/core/types';
import SocialSlide, { Axes, Logos, dateLine } from './SocialSlide';
import { PLOT, endLabel, fit, scale, spread, type Label, type Point } from './layout';
import type { SocialParams } from './useSocialMode';

const MIN_TEAMS = 25;
const MAX_TEAMS = 40;

// Names and line styles as on the site's Landscape page
const LINES = [
  { key: 'title', name: 'Title Favorites', color: '#ED713A', text: '#C2561F', width: 4, dash: undefined },
  { key: 'final4', name: 'Final 4', color: '#30A2DA', text: '#1F7AA8', width: 3, dash: '10,10' },
  { key: 'hit_miss', name: 'Hit or Miss', color: '#999', text: '#666', width: 3, dash: '10,10' },
] as const;

function Chart({ data, count }: { data: EfficiencyLandscapeData; count?: number }) {
  const { lines } = data;
  // teams come best first: those on or above Hit or Miss, but at least 25 and at most 40
  const above = data.teams.filter((team) => team.net >= lines.hit_miss).length;
  const teams = data.teams.slice(0, count ?? Math.min(MAX_TEAMS, Math.max(MIN_TEAMS, above)));
  const offense = fit(teams.map((team) => team.o_rate));
  const defense = fit(teams.map((team) => team.d_rate));
  const x = scale(offense[0], offense[1], PLOT.left, PLOT.right);
  // Adj D grows downwards: lower is better, so better defenses sit higher
  const y = scale(defense[0], defense[1], PLOT.top, PLOT.bottom);
  const homes = teams.map((team) => ({ x: x(team.o_rate), y: y(team.d_rate) }));

  // A line is d = o - net; these are the ends of its part inside the axes, if it has one
  const segments = LINES.flatMap((line) => {
    const net = lines[line.key];
    const lo = Math.max(offense[0], defense[0] + net);
    const hi = Math.min(offense[1], defense[1] + net);
    if (lo >= hi) return [];
    const a: Point = { x: x(lo), y: y(lo - net) };
    const b: Point = { x: x(hi), y: y(hi - net) };
    return [{ ...line, a, b }];
  });
  const labels: Label[] = segments.map((s) => endLabel(s.name, s.a, s.b, homes));
  const side = (p: Point) =>
    segments.map((s) => ((s.b.x - s.a.x) * (p.y - s.a.y) - (s.b.y - s.a.y) * (p.x - s.a.x) > 0 ? '1' : '0')).join('');
  const points = spread(homes, side, labels);

  return (
    <>
      <Axes x={offense} y={defense}
        xTitle="Adjusted offense (pts per 100 poss.)"
        yTitle="Adjusted defense (pts allowed per 100 poss.)" />
      {segments.map((s) => (
        <line key={s.key} x1={s.a.x} y1={s.a.y} x2={s.b.x} y2={s.b.y}
          stroke={s.color} strokeWidth={s.width} strokeDasharray={s.dash} />
      ))}
      {labels.map((label, i) => (
        <text
          key={label.text}
          data-text="tier"
          transform={`translate(${label.anchor.x} ${label.anchor.y}) rotate(${(Math.atan2(label.dir.y, label.dir.x) * 180) / Math.PI})`}
          y={label.v0 > 0 ? -9 : 24}
          textAnchor="end"
          fontSize={20}
          fontWeight={600}
          fill={segments[i].text}
          stroke="#fff"
          strokeWidth={5}
          paintOrder="stroke"
        >
          {label.text}
        </text>
      ))}
      <Logos teams={teams.map((team) => ({ slug: team.team_slug, logoUrl: team.logo_url }))} points={points} />
    </>
  );
}

export default function LandscapeSocial({ season, through, count }: SocialParams) {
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
      {data && <Chart data={data} count={count} />}
    </SocialSlide>
  );
}
