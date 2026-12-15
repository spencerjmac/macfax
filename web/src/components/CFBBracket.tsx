'use client';

import { useState } from 'react';
import clsx from 'clsx';
import { formatAsOf } from '@/lib/cfbRatings';
import {
  CfpBracketResponse,
  CfpSlot,
  CfpTeam,
  ResolvedSlot,
  Tag,
  UserPicks,
  advance,
  isChanged,
  resolveBracket,
  roundColumns,
  scoreFor,
  winnerTag,
} from '@/lib/cfbBracket';

const ROUND_LABELS = ['First round', 'Quarterfinal', 'Semifinal', 'Title game'];
// Grid rows (of 4) each game spans, by column
const ROW_SPAN = [1, 1, 2, 4];
const GAP = 28; // px between columns; the connector lines run across it

/** The slide's team tile: team colour, the logo variant that reads on it, the seed. */
function Tile({ team, size }: { team: CfpTeam; size: number }) {
  const pad = Math.max(3, Math.round(size / 9));
  return (
    <span
      className="relative inline-block flex-none rounded-md shadow-[inset_0_0_0_1px_rgba(255,255,255,0.18)]"
      style={{ width: size, height: size, background: team.tile?.bg ?? 'var(--ink-3)' }}
    >
      {team.tile && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={team.tile.logo_url}
          alt=""
          className="absolute object-contain"
          style={{
            left: pad,
            top: pad,
            width: size - 2 * pad,
            height: size - 2 * pad,
            filter: team.tile.outline
              ? 'drop-shadow(1px 0 0 #fff) drop-shadow(-1px 0 0 #fff) drop-shadow(0 1px 0 #fff) drop-shadow(0 -1px 0 #fff)'
              : undefined,
          }}
        />
      )}
      <span
        className="absolute left-0.5 top-0.5 rounded bg-black/75 px-1 text-center font-display font-medium leading-[1.3] text-white"
        style={{ fontSize: Math.max(10, size / 9), minWidth: Math.max(14, size / 7) }}
      >
        {team.seed}
      </span>
    </span>
  );
}

const TAG_STYLE: Record<Tag, string> = {
  WINNER: 'bg-brand2 text-ink border-brand2',
  LEAN: 'bg-ink text-brand2 border-brand2',
  'YOUR PICK': 'bg-ink text-white border-brandBlue',
  FINAL: 'bg-ink-fg text-ink border-ink-fg',
};

function TeamRow({ game, team, onPick }: { game: ResolvedSlot; team: CfpTeam; onPick: () => void }) {
  const won = game.winnerId === team.team_id;
  const score = scoreFor(game, team.team_id);
  return (
    <button
      type="button"
      onClick={onPick}
      disabled={game.locked}
      aria-pressed={won}
      aria-label={`${team.name}, seed ${team.seed}, ${game.locked ? 'final' : 'projected'} ${score}${
        game.locked ? '' : won ? ', advancing' : ', tap to advance'
      }`}
      className={clsx(
        'relative flex w-full items-center gap-2 rounded-[10px] border p-1 pr-3 text-left transition-colors',
        won ? 'border-brand bg-ink-3' : 'border-ink-line bg-ink-2',
        !game.locked && !won && 'hover:border-ink-fg2 cursor-pointer',
        game.locked && 'cursor-default',
      )}
    >
      <span className={clsx(!won && 'opacity-45')}>
        <Tile team={team} size={40} />
      </span>
      <span
        className={clsx(
          'flex-1 truncate font-display text-[16px]',
          won ? 'font-semibold text-white' : 'text-ink-fg2',
        )}
      >
        {team.name}
      </span>
      <span
        className={clsx(
          'font-display text-[20px] tabular-nums',
          won ? 'font-bold text-white' : 'text-ink-fg2',
        )}
      >
        {score}
      </span>
      {won && (
        <span
          className={clsx(
            'absolute -top-2 right-9 rounded border px-1.5 font-display text-[9.5px] font-bold leading-[14px] tracking-[0.14em]',
            TAG_STYLE[winnerTag(game)],
          )}
        >
          {winnerTag(game)}
        </span>
      )}
    </button>
  );
}

function caption(slot: CfpSlot): string {
  const where =
    slot.round === 'first_round'
      ? slot.site
      : slot.round === 'semifinal'
        ? 'Orange or Sugar Bowl'
        : slot.bowl;
  const when = slot.date ? formatAsOf(slot.date).replace(/,? \d{4}$/, '') : null;
  return [where, when].filter(Boolean).join(' · ');
}

/** The lines from a game's two feeders into it; the champion's way through is highlighted. */
function Connector({ feeders, champion }: { feeders: ResolvedSlot[]; champion: number }) {
  const hot = (g: ResolvedSlot) => g.winnerId === champion;
  const line = (on: boolean) => (on ? 'border-brand2' : 'border-ink-line');
  if (feeders.length === 1) {
    return (
      <span aria-hidden className={clsx('absolute top-1/2 border-t-2', line(hot(feeders[0])))} style={{ left: -GAP, width: GAP }} />
    );
  }
  const [top, bottom] = feeders;
  return (
    <span aria-hidden>
      <span className={clsx('absolute top-1/4 h-1/4 border-t-2 border-r-2', line(hot(top)))} style={{ left: -GAP, width: GAP / 2 }} />
      <span className={clsx('absolute top-1/2 h-1/4 border-b-2 border-r-2', line(hot(bottom)))} style={{ left: -GAP, width: GAP / 2 }} />
      <span className={clsx('absolute top-1/2 border-t-2', line(hot(top) || hot(bottom)))} style={{ left: -GAP / 2, width: GAP / 2 }} />
    </span>
  );
}

export default function CFBBracket({ data }: { data: CfpBracketResponse }) {
  const [picks, setPicks] = useState<UserPicks>({});
  const games = resolveBracket(data, picks);
  const columns = roundColumns(data);
  const teams = new Map(data.teams.map((t) => [t.team_id, t]));
  const final = games[data.slots[data.slots.length - 1].slot];
  const champion = teams.get(final.winnerId)!;
  const changed = isChanged(data, picks);
  const championTitle = final.locked
    ? 'National champion'
    : champion.team_id === data.champion_id
      ? 'Our champion'
      : 'Your champion';

  return (
    <div className="rounded-[18px] border border-ink-line bg-ink p-3 text-white sm:p-6">
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="m-0 text-[12.5px] text-ink-fg2">
          <span className="lg:hidden">Swipe for more →</span>
          <span className="hidden lg:inline">{changed ? 'Your bracket' : 'Our picks'}</span>
        </p>
        <button
          type="button"
          onClick={() => setPicks({})}
          disabled={!changed}
          className="flex-none whitespace-nowrap rounded-lg border border-brand bg-brand px-4 py-1.5 font-display text-[13px] font-semibold uppercase tracking-[0.06em] text-white transition-colors enabled:hover:bg-brand-hover disabled:border-ink-line disabled:bg-transparent disabled:text-ink-fg2"
        >
          Reset to our picks
        </button>
      </div>

      <div className="overflow-x-auto pb-2">
        <div
          className="grid min-w-[1040px] grid-cols-4"
          style={{ columnGap: GAP, gridTemplateRows: 'auto repeat(4, minmax(172px, 1fr))' }}
        >
          {ROUND_LABELS.map((label, i) => (
            <h2
              key={label}
              className="m-0 pb-2 text-center font-display text-[14px] font-medium uppercase tracking-[0.14em] text-brand"
              style={{ gridColumn: i + 1, gridRow: 1 }}
            >
              {label}
            </h2>
          ))}
          {columns.map((column, c) =>
            column.map((slot, i) => {
              const game = games[slot.slot];
              const feeders = [slot.home_from, slot.away_from]
                .filter((from) => from.startsWith('winner:'))
                .map((from) => games[from.slice('winner:'.length)]);
              return (
                <div
                  key={slot.slot}
                  className="relative flex flex-col justify-center"
                  style={{ gridColumn: c + 1, gridRow: `${i * ROW_SPAN[c] + 2} / span ${ROW_SPAN[c]}` }}
                >
                  {feeders.length > 0 && <Connector feeders={feeders} champion={champion.team_id} />}
                  <div role="group" aria-label={caption(slot)} className="relative">
                    <p className="absolute bottom-full left-0 right-0 m-0 mb-2.5 truncate text-center text-[11.5px] text-ink-fg2">
                      {caption(slot)}
                    </p>
                    <div className="flex flex-col gap-2.5">
                      {[game.homeId, game.awayId].map((id) => (
                        <TeamRow
                          key={id}
                          game={game}
                          team={teams.get(id)!}
                          onPick={() => setPicks((p) => advance(data, p, slot.slot, id))}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              );
            }),
          )}
        </div>
      </div>

      <div
        className="mt-4 flex items-center justify-center gap-5 rounded-[18px] border-2 border-brand2 bg-ink-2 p-4 sm:gap-8 sm:p-5"
        aria-live="polite"
      >
        <Tile team={champion} size={96} />
        <div>
          <p className="m-0 font-display text-[13px] font-medium uppercase tracking-[0.2em] text-brand2 sm:text-[15px]">
            {championTitle}
          </p>
          <p className="m-0 font-display text-[34px] font-bold uppercase leading-tight tracking-[0.02em] sm:text-[52px]">
            {champion.name}
          </p>
        </div>
      </div>
    </div>
  );
}
