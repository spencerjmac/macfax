"""
core.models — re-exports all models from domain submodules.

All existing `from ncaa.models import X` imports continue to work unchanged.
"""

from .base import (
    Season,
    Conference,
    NationalAverages,
    DataProcessingJob,
    PipelineConfig,
)

from .teams import (
    Team,
    TeamExternalId,
    TeamSeasonMembership,
    TeamSeasonStats,
    TeamSeasonRatings,
    TeamSeasonMetrics,
    TeamRosterFit,
    TeamSeasonProjection,
)

from .games import (
    GameLog,
    Game,
    TeamGameStats,
    ScoringEvent,
)

from .players import (
    Player,
    PlayerEspnAlias,
    PlayerRecruitingProfile,
    PlayerGameStats,
    MissingPlayerGameStats,
    PlayerSeasonStats,
    PlayerSeasonProjection,
    PlayerGameStint,
    GamePlay,
    BPRModelArtifact,
    PlaceholderArchetype,
    PlayerAvailability,
    PlayerMarketValue,
)

from .scenarios import ScenarioSnapshot

from .power30 import PowerRanking, PowerRankingRun

__all__ = [
    "PowerRanking",
    "PowerRankingRun",
    "PlayerMarketValue",
    # base
    "Season",
    "Conference",
    "NationalAverages",
    "DataProcessingJob",
    "PipelineConfig",
    # teams
    "Team",
    "TeamExternalId",
    "TeamSeasonMembership",
    "TeamSeasonStats",
    "TeamSeasonRatings",
    "TeamSeasonMetrics",
    "TeamRosterFit",
    "TeamSeasonProjection",
    # games
    "GameLog",
    "Game",
    "TeamGameStats",
    "ScoringEvent",
    # players
    "Player",
    "PlayerRecruitingProfile",
    "PlayerGameStats",
    "MissingPlayerGameStats",
    "PlayerSeasonStats",
    "PlayerSeasonProjection",
    "PlayerGameStint",
    "GamePlay",
    "PlayerEspnAlias",
    "BPRModelArtifact",
    "PlaceholderArchetype",
    "PlayerAvailability",
    # scenarios
    "ScenarioSnapshot",
]
