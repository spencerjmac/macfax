/**
 * CFB playoff bracket page: API types and the pick logic. Pure (no React, no aliased imports) so `npm test` can
 * run it. The API is /api/cfb/cfp/<season>/ (backend/cfb/bracket.py), which precomputes the projected score of
 * every pairing that can happen at every slot: nothing here computes a score, and nothing is a probability.
 */

export interface CfpTeam {
  /** ESPN team id. */
  team_id: number;
  seed: number;
  name: string;
  slug: string;
  abbreviation: string;
  record: string;
  tile: { bg: string; outline: boolean; logo_url: string } | null;
}

export interface CfpPairing {
  home_id: number;
  away_id: number;
  home_score: number;
  away_score: number;
  pick_id: number;
  /** A close pick. */
  lean: boolean;
}

export interface CfpSlot {
  slot: string;
  round: 'first_round' | 'quarterfinal' | 'semifinal' | 'championship';
  bowl: string | null;
  site: string | null;
  /** YYYY-MM-DD */
  date: string | null;
  neutral: boolean;
  /** "seed:8" or "winner:R1-1" */
  home_from: string;
  away_from: string;
  result: { winner_id: number; scores: Record<string, number> } | null;
  pairings: CfpPairing[];
}

export interface CfpBracketResponse {
  season: number;
  title: string;
  label: string;
  model: string;
  ratings_as_of: string;
  teams: CfpTeam[];
  /** In play order: every slot comes after the slots that feed it; the last is the title game. */
  slots: CfpSlot[];
  /** Our winner per slot (real winners where the game has been played). */
  picks: Record<string, number>;
  champion_id: number;
}

/** The user's winners, by slot. Only slots the user has chosen appear. */
export type UserPicks = Record<string, number>;

export interface ResolvedSlot {
  slot: CfpSlot;
  homeId: number;
  awayId: number;
  pairing: CfpPairing;
  winnerId: number;
  /** Played: the winner is fixed. */
  locked: boolean;
}

export type Tag = 'WINNER' | 'LEAN' | 'YOUR PICK' | 'FINAL';

/** Fill the bracket: a played game's winner, else the user's choice if that team is in the game, else ours. */
export function resolveBracket(data: CfpBracketResponse, user: UserPicks): Record<string, ResolvedSlot> {
  const seeds = new Map(data.teams.map((t) => [t.seed, t.team_id]));
  const out: Record<string, ResolvedSlot> = {};
  for (const slot of data.slots) {
    const [homeId, awayId] = [slot.home_from, slot.away_from].map((from) => {
      const [kind, ref] = from.split(':');
      return kind === 'seed' ? seeds.get(Number(ref))! : out[ref].winnerId;
    });
    const pairing = slot.pairings.find((p) => p.home_id === homeId && p.away_id === awayId);
    if (!pairing) throw new Error(`No pairing for ${slot.slot}: ${homeId} v ${awayId}`);
    const chosen = user[slot.slot];
    const winnerId =
      slot.result?.winner_id ?? (chosen === homeId || chosen === awayId ? chosen : pairing.pick_id);
    out[slot.slot] = { slot, homeId, awayId, pairing, winnerId, locked: slot.result !== null };
  }
  return out;
}

/** Advance a team. Returns the new picks, dropping later choices whose team no longer reaches that game. */
export function advance(data: CfpBracketResponse, user: UserPicks, slotName: string, teamId: number): UserPicks {
  const now = resolveBracket(data, user)[slotName];
  if (!now || now.locked || (teamId !== now.homeId && teamId !== now.awayId)) return user;
  const next: UserPicks = { ...user, [slotName]: teamId };
  const resolved = resolveBracket(data, next);
  for (const [name, chosen] of Object.entries(next)) {
    if (chosen !== resolved[name].winnerId) delete next[name];
  }
  return next;
}

/** True when any game's winner differs from ours. */
export function isChanged(data: CfpBracketResponse, user: UserPicks): boolean {
  const resolved = resolveBracket(data, user);
  return data.slots.some((s) => resolved[s.slot].winnerId !== data.picks[s.slot]);
}

export function championId(data: CfpBracketResponse, user: UserPicks): number {
  return resolveBracket(data, user)[data.slots[data.slots.length - 1].slot].winnerId;
}

/** The tag on a game's winning side. */
export function winnerTag(game: ResolvedSlot): Tag {
  if (game.locked) return 'FINAL';
  if (game.winnerId !== game.pairing.pick_id) return 'YOUR PICK';
  return game.pairing.lean ? 'LEAN' : 'WINNER';
}

/** The score shown beside a team: the real one once played, else projected. */
export function scoreFor(game: ResolvedSlot, teamId: number): number {
  if (game.slot.result) return game.slot.result.scores[String(teamId)];
  return teamId === game.homeId ? game.pairing.home_score : game.pairing.away_score;
}

/** The slots of each round, top to bottom, ordered so that two games feeding the same game sit together. */
export function roundColumns(data: CfpBracketResponse): CfpSlot[][] {
  const byName = new Map(data.slots.map((s) => [s.slot, s]));
  const columns: CfpSlot[][] = [];
  const visit = (slot: CfpSlot, depth: number) => {
    for (const from of [slot.home_from, slot.away_from]) {
      const [kind, ref] = from.split(':');
      if (kind === 'winner') visit(byName.get(ref)!, depth + 1);
    }
    (columns[depth] ??= []).push(slot);
  };
  visit(data.slots[data.slots.length - 1], 0);
  return columns.reverse();
}
