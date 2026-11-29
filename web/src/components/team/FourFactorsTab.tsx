import { TeamSeason } from '@macfax/core/types';
import { TeamRanks } from '@macfax/core/lib/rankings';
import { FactorCardWithRanks } from '../StatCards';
import { formatPercent } from './format';

// Four Factors Tab
export default function FourFactorsTab({ team, ranks }: { team: TeamSeason; ranks: TeamRanks }) {
  return (
    <div className="space-y-8">
      {/* Four Factor Index Summary */}
      {team.four_factor_index_100 != null && (
        <div className="p-6 bg-gradient-to-br from-brand/10 to-brand/5 border border-brand/20 rounded-lg">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xl font-bold">Four Factor Index (WZ100)</h2>
            {ranks.fourFactorIndex && (
              <div className="text-sm font-mono px-3 py-1 rounded bg-brand/20 text-brand font-semibold">
                #{ranks.fourFactorIndex}
              </div>
            )}
          </div>
          <div className="text-4xl font-bold font-mono text-brand mb-2">
            {team.four_factor_index_100.toFixed(1)}
          </div>
          <p className="text-sm text-text-muted">
            A composite rating that measures how strong a team is across the four key areas most tied to winning.
          </p>
        </div>
      )}
      
      <div>
        <h2 className="text-2xl font-bold mb-4">Four Factors Breakdown</h2>
        <p className="text-text-muted mb-6">
          The Four Factors of Basketball Success, showing both offensive and defensive performance 
          plus the margin/edge for each factor. Ranks shown for offense, defense, and margin.
        </p>
        
        <div className="space-y-6">
          {/* eFG% */}
          <FactorCardWithRanks
            name="Effective Field Goal %"
            offense={formatPercent(team.eFG)}
            offenseRank={ranks.eFG}
            defense={formatPercent(team.eFG_d)}
            defenseRank={ranks.eFG_d}
            margin={formatPercent(team.eFG_margin)}
            marginRank={ranks.eFG_margin}
            marginPositive={team.eFG_margin > 0}
            description="FG% adjusted for 3-pointers being worth 1.5× — the most important shooting efficiency metric"
          />
          
          {/* TOV% */}
          <FactorCardWithRanks
            name="Turnover Rate"
            offense={formatPercent(team.tov)}
            offenseRank={ranks.tov}
            defense={formatPercent(team.tov_d)}
            defenseRank={ranks.tov_d}
            margin={formatPercent(team.tov_edge)}
            marginRank={ranks.tov_edge}
            marginPositive={team.tov_edge > 0}
            description="Turnovers per 100 plays — forcing more than you commit is a significant advantage"
          />
          
          {/* ORB% */}
          <FactorCardWithRanks
            name="Rebounding Rate"
            offense={formatPercent(team.orb)}
            offenseRank={ranks.orb}
            defense={formatPercent(team.drb)}
            defenseRank={ranks.drb}
            margin={formatPercent(team.reb_edge)}
            marginRank={ranks.reb_edge}
            marginPositive={team.reb_edge > 0}
            description="Offensive rebound % vs Defensive rebound % — measures second-chance opportunity control"
          />
          
          {/* FTR */}
          <FactorCardWithRanks
            name="Free Throw Rate"
            offense={formatPercent(team.ftr)}
            offenseRank={ranks.ftr}
            defense={formatPercent(team.ftr_d)}
            defenseRank={ranks.ftr_d}
            margin={formatPercent(team.ftr_margin)}
            marginRank={ranks.ftr_margin}
            marginPositive={team.ftr_margin > 0}
            description="Free throws attempted per field goal attempt — measures getting to the line vs. sending opponents there"
          />
        </div>
      </div>
    </div>
  );
}
