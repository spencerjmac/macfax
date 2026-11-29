import { TeamSeason } from '@macfax/core/types';
import { TeamRanks } from '@macfax/core/lib/rankings';
import { StatCard } from '../StatCards';
import { formatPercent } from './format';

// Offense/Defense Tab
export default function OffenseDefenseTab({ team, ranks }: { team: TeamSeason; ranks: TeamRanks }) {
  return (
    <div className="space-y-8">
      <div className="grid md:grid-cols-2 gap-6">
        {/* Offense */}
        <div>
          <h2 className="text-2xl font-bold mb-4 text-success">Offensive Profile</h2>
          <div className="space-y-4">
            <StatCard 
              label="Adj Offensive Efficiency" 
              value={team.adjO.toFixed(1)}
              rank={ranks.adjO}
            />
            {team.fg2_pct !== null && (
              <StatCard 
                label="2P%" 
                value={formatPercent(team.fg2_pct)}
                rank={ranks.fg2_pct}
              />
            )}
            {team.fg3_pct !== null && (
              <StatCard 
                label="3P%" 
                value={formatPercent(team.fg3_pct)}
                rank={ranks.fg3_pct}
              />
            )}
            {team.fg3_rate !== null && (
              <StatCard 
                label="3P Rate" 
                value={formatPercent(team.fg3_rate)}
                rank={ranks.fg3_rate}
              />
            )}
            <StatCard 
              label="eFG%" 
              value={formatPercent(team.eFG)}
              rank={ranks.eFG}
            />
            <StatCard 
              label="TOV%" 
              value={formatPercent(team.tov)}
              rank={ranks.tov}
              description="Lower is better"
            />
            <StatCard 
              label="ORB%" 
              value={formatPercent(team.orb)}
              rank={ranks.orb}
            />
            <StatCard 
              label="FTR" 
              value={formatPercent(team.ftr)}
              rank={ranks.ftr}
            />
          </div>
        </div>
        
        {/* Defense */}
        <div>
          <h2 className="text-2xl font-bold mb-4 text-secondary">Defensive Profile</h2>
          <div className="space-y-4">
            <StatCard 
              label="Adj Defensive Efficiency" 
              value={team.adjD.toFixed(1)}
              rank={ranks.adjD}
              description="Lower is better"
            />
            {team.fg2_pct_d !== null && (
              <StatCard 
                label="Opp 2P%" 
                value={formatPercent(team.fg2_pct_d)}
                rank={ranks.fg2_pct_d}
                description="Lower is better"
              />
            )}
            {team.fg3_pct_d !== null && (
              <StatCard 
                label="Opp 3P%" 
                value={formatPercent(team.fg3_pct_d)}
                rank={ranks.fg3_pct_d}
                description="Lower is better"
              />
            )}
            {team.fg3_rate_d !== null && (
              <StatCard 
                label="Opp 3P Rate" 
                value={formatPercent(team.fg3_rate_d)}
                rank={ranks.fg3_rate_d}
                description="Lower is better"
              />
            )}
            <StatCard 
              label="Opp eFG%" 
              value={formatPercent(team.eFG_d)}
              rank={ranks.eFG_d}
              description="Lower is better"
            />
            <StatCard 
              label="Forced TOV%" 
              value={formatPercent(team.tov_d)}
              rank={ranks.tov_d}
            />
            <StatCard 
              label="DRB%" 
              value={formatPercent(team.drb)}
              rank={ranks.drb}
            />
            <StatCard 
              label="Opp FTR" 
              value={formatPercent(team.ftr_d)}
              rank={ranks.ftr_d}
              description="Lower is better"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
