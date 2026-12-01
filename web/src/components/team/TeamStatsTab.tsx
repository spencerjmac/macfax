import { TeamSeason } from '@macfax/core/types';
import { heatStyleFromPercentile } from '@macfax/core/lib/rankingUtils';
import { statBetter, statHeat, type TeamStatKey, type TeamStatRanks } from '@macfax/core/lib/teamStats';
import { formatMarginPoints, formatPercent } from './format';

type Fmt = 'pct' | 'margin';

function value(team: TeamSeason, key: TeamStatKey): number | null {
  const v = team[key as keyof TeamSeason] as number | null | undefined;
  return v == null || Number.isNaN(v) ? null : v;
}

/** One cell: the value on the ratings tables' heat colour, its rank underneath when shown. */
function StatCell({ team, ranks, k, fmt = 'pct', showRank = true, className = '' }: {
  team: TeamSeason; ranks: TeamStatRanks; k: TeamStatKey; fmt?: Fmt; showRank?: boolean; className?: string;
}) {
  const v = value(team, k);
  const r = ranks[k];
  const heat = v != null && statHeat(k) ? heatStyleFromPercentile(r?.percentile ?? null, statBetter(k)) : {};
  return (
    <td className={`px-3 py-2 text-right font-mono text-sm whitespace-nowrap ${className}`} style={heat}>
      <span className="font-semibold text-text-primary">
        {v == null ? '—' : fmt === 'margin' ? formatMarginPoints(v) : formatPercent(v)}
      </span>
      {showRank && v != null && r?.rank != null && (
        <span className="ml-1.5 text-[11px] text-text-muted">#{r.rank}</span>
      )}
    </td>
  );
}

const FOUR_FACTORS: { label: string; off: TeamStatKey; def: TeamStatKey; margin: TeamStatKey; rawOff: TeamStatKey; rawDef: TeamStatKey; offLabel?: string; defLabel?: string }[] = [
  { label: 'eFG%', off: 'eFG', def: 'eFG_d', margin: 'eFG_margin', rawOff: 'raw_eFG', rawDef: 'raw_eFG_d' },
  { label: 'TOV%', off: 'tov', def: 'tov_d', margin: 'tov_edge', rawOff: 'raw_tov', rawDef: 'raw_tov_d' },
  { label: 'Rebounding', offLabel: 'ORB%', defLabel: 'DRB%', off: 'orb', def: 'drb', margin: 'reb_edge', rawOff: 'raw_orb', rawDef: 'raw_drb' },
  { label: 'FTR', off: 'ftr', def: 'ftr_d', margin: 'ftr_margin', rawOff: 'raw_ftr', rawDef: 'raw_ftr_d' },
];

const SHOOTING: { label: string; off: TeamStatKey; def: TeamStatKey | null }[] = [
  { label: '2P%', off: 'fg2_pct', def: 'fg2_pct_d' },
  { label: '3P%', off: 'fg3_pct', def: 'fg3_pct_d' },
  { label: '3PA rate', off: 'fg3_rate', def: 'fg3_rate_d' },
  { label: 'FT%', off: 'ft_pct', def: null },
];

const TH = 'px-3 py-2 text-right text-xs font-semibold uppercase tracking-wide text-text-muted whitespace-nowrap';
const TH_LEFT = 'px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-text-muted whitespace-nowrap sticky left-0 z-10 bg-ui-surface';
// row labels stay put while a phone scrolls the table sideways
const ROW_TH = 'px-3 py-2 text-left text-sm font-semibold whitespace-nowrap sticky left-0 z-10 bg-ui-card border-r border-ui-border';

export default function TeamStatsTab({ team, statRanks }: { team: TeamSeason; statRanks: TeamStatRanks }) {
  const ffi = value(team, 'four_factor_index_100');
  const ffiRank = statRanks.four_factor_index_100?.rank;
  // Opponent shooting is not in the ratings API yet: show a defense column only for values that exist.
  const hasShootingDef = SHOOTING.some((s) => s.def != null && value(team, s.def) != null);

  return (
    <div className="space-y-8">
      {/* Four Factor Index */}
      {ffi != null && (
        <div className="p-5 sm:p-6 bg-gradient-to-br from-brand/10 to-brand/5 border border-brand/20 rounded-lg">
          <div className="flex items-baseline gap-3 flex-wrap">
            <h2 className="text-xl font-bold m-0">Four Factor Index</h2>
            <span className="text-4xl font-bold font-mono text-brand">{ffi.toFixed(1)}</span>
            {ffiRank != null && (
              <span className="text-sm font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">#{ffiRank}</span>
            )}
          </div>
          <p className="text-sm text-text-muted mt-2 mb-0">
            The four adjusted margins in one 0–100 score (50 = D-I average), weighted eFG 47%, turnovers 24%, rebounding 21%, free throws 8%.
          </p>
        </div>
      )}

      {/* Four Factors */}
      <section>
        <h2 className="text-2xl font-bold mb-1">Four Factors</h2>
        <p className="text-sm text-text-muted mb-3">
          Adjusted for opponents and site, with D-I rank. Margins in percentage points. Raw: actual game results.
        </p>
        <div className="overflow-x-auto border border-ui-border rounded-lg">
          <table className="w-full border-collapse">
            <thead className="bg-ui-surface">
              <tr className="border-b border-ui-border">
                <th className={TH_LEFT}>Factor</th>
                <th className={TH}>Offense</th>
                <th className={TH}>Defense</th>
                <th className={TH}>Margin</th>
                <th className={`${TH} border-l border-ui-border`}>Raw Off</th>
                <th className={TH}>Raw Def</th>
              </tr>
            </thead>
            <tbody>
              {FOUR_FACTORS.map((f) => (
                <tr key={f.label} className="border-b border-ui-border last:border-b-0">
                  <th scope="row" className={ROW_TH}>
                    {f.label}
                    {f.offLabel && (
                      <span className="block text-[11px] font-normal text-text-muted">{f.offLabel} / {f.defLabel}</span>
                    )}
                  </th>
                  <StatCell team={team} ranks={statRanks} k={f.off} />
                  <StatCell team={team} ranks={statRanks} k={f.def} />
                  <StatCell team={team} ranks={statRanks} k={f.margin} fmt="margin" />
                  <StatCell team={team} ranks={statRanks} k={f.rawOff} showRank={false} className="border-l border-ui-border" />
                  <StatCell team={team} ranks={statRanks} k={f.rawDef} showRank={false} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Shooting */}
      <section>
        <h2 className="text-2xl font-bold mb-1">Shooting</h2>
        <p className="text-sm text-text-muted mb-3">
          Raw season rates with D-I rank.{!hasShootingDef && ' Opponent shooting is not available yet.'}
        </p>
        <div className="overflow-x-auto border border-ui-border rounded-lg max-w-xl">
          <table className="w-full border-collapse">
            <thead className="bg-ui-surface">
              <tr className="border-b border-ui-border">
                <th className={TH_LEFT}>Stat</th>
                <th className={TH}>Offense</th>
                {hasShootingDef && <th className={TH}>Defense</th>}
              </tr>
            </thead>
            <tbody>
              {SHOOTING.map((s) => (
                <tr key={s.label} className="border-b border-ui-border last:border-b-0">
                  <th scope="row" className={ROW_TH}>{s.label}</th>
                  <StatCell team={team} ranks={statRanks} k={s.off} />
                  {hasShootingDef && (s.def ? <StatCell team={team} ranks={statRanks} k={s.def} /> : <td className="px-3 py-2 text-right text-sm text-text-muted">—</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
