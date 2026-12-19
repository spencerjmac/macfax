-- Fingerprints of every column the 2027 chain writes (model 2.1 rollout) (compare before / after a restore).
SELECT 'teamseasonratings', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_teamseasonratings t
UNION ALL SELECT 'nationalaverages', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_nationalaverages t
UNION ALL SELECT 'teamseasonstats.wab', count(*), md5(string_agg(t.id || ':' || coalesce(t.wab::text, ''), '|' ORDER BY t.id)) FROM core_teamseasonstats t
UNION ALL SELECT 'teamgamestats.game_*', count(*), md5(string_agg(t.id || ':' || coalesce(t.game_adj_o::text, '') || ':' || coalesce(t.game_adj_d::text, '') || ':' || coalesce(t.game_value::text, ''), '|' ORDER BY t.id)) FROM core_teamgamestats t
UNION ALL SELECT 'pipelineconfig.mode+model_21', count(*), string_agg(adj_prior_mode || ':' || model_21::text, ',') FROM core_pipelineconfig;
