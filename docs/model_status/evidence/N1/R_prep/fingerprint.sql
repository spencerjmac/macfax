-- Fingerprints of every column the V chain writes (compare before / after a restore).
SELECT 'teamseasonratings', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_teamseasonratings t
UNION ALL SELECT 'nationalaverages', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_nationalaverages t
UNION ALL SELECT 'teamseasonstats.wab', count(*), md5(string_agg(t.id || ':' || coalesce(t.wab::text, ''), '|' ORDER BY t.id)) FROM core_teamseasonstats t
UNION ALL SELECT 'teamgamestats.game_*', count(*), md5(string_agg(t.id || ':' || coalesce(t.game_adj_o::text, '') || ':' || coalesce(t.game_adj_d::text, '') || ':' || coalesce(t.game_value::text, ''), '|' ORDER BY t.id)) FROM core_teamgamestats t
UNION ALL SELECT 'pipelineconfig.adj_prior_mode', count(*), string_agg(adj_prior_mode, ',') FROM core_pipelineconfig;
