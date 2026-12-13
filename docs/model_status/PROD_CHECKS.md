# Prod read-only checks (prepared by MS-2b; run 2026-12-13)

Output: `evidence/N2/prod_checks_2026-12-12.txt` (also in `evidence/N10/`).

Both are `SELECT`s only, run inside a read-only transaction setting. They need no prod write lock (CLAUDE.md: the lock is for writes). Per the standing rule for sands.usu.edu, they wait for Spencer's go-ahead in chat. Table and column names were checked against the local schema (`validation_*`, `core_game`, `core_teamseasonmetrics`, `core_season`); the SQL ran locally for syntax only (local forecast tables are empty).

Shape of every command (host, port, user and DB are the constants in `fabfile.py`):

```
ssh -p 42222 macfax@sands.usu.edu 'cd /opt/macfax && docker compose exec -T -e PGOPTIONS="-c default_transaction_read_only=on" db psql -U cbb_user -d cbb_analytics -P pager=off -c "<SQL>"'
```

## 1. Forecast log: rows by game date, and how many have finals (feeds N2)

```sql
SELECT g.game_date,
       count(*)                                        AS snapshots,
       count(*) FILTER (WHERE s.is_locked)             AS locked,
       count(*) FILTER (WHERE g.status = 'final')      AS game_is_final,
       count(r.id)                                     AS scored
FROM validation_predictionsnapshot s
JOIN core_game g ON g.id = s.game_id
LEFT JOIN validation_gamevalidationresult r ON r.prediction_snapshot_id = s.id
GROUP BY g.game_date
ORDER BY g.game_date;
```

Reading it: `snapshots` = forecasts stored for games on that date; `game_is_final` = those whose game is now final; `scored` = those with a result row. A gap between `game_is_final` and `scored` means scoring has not caught up. Also useful, same shape, one line each:

```sql
SELECT model_version, snapshot_type, count(*), min(predicted_at)::date AS first, max(predicted_at)::date AS last
FROM validation_predictionsnapshot GROUP BY 1, 2 ORDER BY 1, 2;

SELECT season_year, model_version, period_type, games_evaluated, round(spread_mae::numeric,2) AS margin_mae,
       round(total_mae::numeric,2) AS total_mae, round(brier_score::numeric,4) AS brier
FROM validation_validationsummary ORDER BY season_year, model_version, period_type;
```

## 2. Kill-shot rows per season (feeds N10)

`kill_shot_games` is the count of covered games (null = not computed). Final rows are the non-pre-tournament ones.

```sql
SELECT se.year,
       count(*)                                          AS team_rows,
       count(m.kill_shot_games)                          AS with_kill_shot_games,
       count(*) FILTER (WHERE m.kill_shot_games > 0)     AS covered_gt0,
       sum(m.kill_shot_games)                            AS covered_team_games,
       sum(m.kill_shots_for)                             AS kill_shots_for
FROM core_teamseasonmetrics m
JOIN core_season se ON se.id = m.season_id
WHERE NOT m.is_pre_tournament
GROUP BY se.year
ORDER BY se.year;
```

Expected from project notes: rows for 2015-2027 (unverified; this is what the check is for).

## Wrapped, ready to paste (check 1 shown; the others are the same with the SQL swapped)

```
ssh -p 42222 macfax@sands.usu.edu 'cd /opt/macfax && docker compose exec -T -e PGOPTIONS="-c default_transaction_read_only=on" db psql -U cbb_user -d cbb_analytics -P pager=off -c "SELECT g.game_date, count(*) AS snapshots, count(*) FILTER (WHERE s.is_locked) AS locked, count(*) FILTER (WHERE g.status = '"'"'final'"'"') AS game_is_final, count(r.id) AS scored FROM validation_predictionsnapshot s JOIN core_game g ON g.id = s.game_id LEFT JOIN validation_gamevalidationresult r ON r.prediction_snapshot_id = s.id GROUP BY g.game_date ORDER BY g.game_date"'
```

Save outputs to `docs/model_status/evidence/N2/` and `evidence/N10/` (with a `sources.md` row: command, run date) once run.
