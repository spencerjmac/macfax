'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { NBALandscapeData } from '@macfax/core/types/nba';
import { LINE_STYLES } from '@/components/NBAEfficiencyLandscapeChart';
import SocialSlide, { Axes, Logos, dateLine } from './SocialSlide';
import { PLOT, endLabel, fit, scale, spread, type Label, type Point } from './layout';

const ZERO_LINE = '#9ca3af';

const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length;

function Chart({ data }: { data: NBALandscapeData }) {
  // Everything is drawn against the season's league average: the unweighted mean of the teams
  const meanOffense = mean(data.teams.map((team) => team.o_rate));
  const meanDefense = mean(data.teams.map((team) => team.d_rate));
  const teams = data.teams.map((team) => ({
    ...team,
    off: team.o_rate - meanOffense,
    def: meanDefense - team.d_rate,
  }));
  const offense = fit(teams.map((team) => team.off));
  const defense = fit(teams.map((team) => team.def));
  const x = scale(offense[0], offense[1], PLOT.left, PLOT.right);
  // Defense: + is better (fewer points allowed), so better defenses sit higher
  const y = scale(defense[0], defense[1], PLOT.bottom, PLOT.top);
  const homes = teams.map((team) => ({ x: x(team.off), y: y(team.def) }));

  // The API's lines are o - d = net on the raw ratings. Moving both axes by their means gives
  // off - allowed = net - (meanOffense - meanDefense) = s; with the defense sign flipped the same
  // line is off + def = s, so no team changes side.
  const segments = LINE_STYLES.flatMap((line) => {
    const raw = data.lines[line.key].net;
    if (raw == null) return [];
    const net = raw - (meanOffense - meanDefense);
    const lo = Math.max(offense[0], net - defense[1]);
    const hi = Math.min(offense[1], net - defense[0]);
    if (lo >= hi) return [];
    const a: Point = { x: x(lo), y: y(net - lo) };
    const b: Point = { x: x(hi), y: y(net - hi) };
    return [{ ...line, a, b }];
  });
  const labels: Label[] = segments.map((s) => endLabel(s.label, s.a, s.b, homes));
  // A logo nudged apart from another stays on its side of every tier line and of both averages
  const side = (p: Point) =>
    [
      ...segments.map((s) => (s.b.x - s.a.x) * (p.y - s.a.y) - (s.b.y - s.a.y) * (p.x - s.a.x) > 0),
      p.x > x(0),
      p.y > y(0),
    ].map(Number).join('');
  const points = spread(homes, side, labels);

  return (
    <>
      <Axes x={offense} y={[defense[1], defense[0]]}
        xTitle="Offense vs. league average (pts per 100 poss.)"
        yTitle="Defense vs. league average (pts per 100 poss., + = better)" />
      <line x1={x(0)} y1={PLOT.top} x2={x(0)} y2={PLOT.bottom} stroke={ZERO_LINE} strokeWidth={2} />
      <line x1={PLOT.left} y1={y(0)} x2={PLOT.right} y2={y(0)} stroke={ZERO_LINE} strokeWidth={2} />
      {segments.map((s) => (
        <line key={s.key} x1={s.a.x} y1={s.a.y} x2={s.b.x} y2={s.b.y}
          stroke={s.color} strokeWidth={s.strokeWidth + 1} strokeDasharray={s.dash === 'none' ? undefined : '10,10'} />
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
          fill={segments[i].color}
          stroke="#fff"
          strokeWidth={5}
          paintOrder="stroke"
        >
          {label.text}
        </text>
      ))}
      <Logos
        teams={teams.map((team) => ({
          slug: team.team_slug,
          logoUrl: team.logo_url,
          values: { x: team.off, y: team.def },
        }))}
        points={points}
      />
    </>
  );
}

export default function NBALandscapeSocial({ season, through }: { season?: number; through?: string }) {
  const [data, setData] = useState<NBALandscapeData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getNBALandscape({ season }).then(setData).catch((e) => setError(String(e)));
  }, [season]);

  return (
    <SocialSlide
      title="NBA LANDSCAPE"
      subtitle={data ? dateLine(data.season, false, through ?? data.through_date) : ''}
      error={error}
    >
      {data && <Chart data={data} />}
    </SocialSlide>
  );
}
