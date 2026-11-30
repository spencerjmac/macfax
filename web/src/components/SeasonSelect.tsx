'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { SeasonInfo } from '@macfax/core/types';
import { pickCurrentSeason } from '@macfax/core/lib/season';

interface SeasonSelectProps {
  /** Selected season year; omit to show the API's current season. */
  value?: number;
  onChange: (season: number) => void;
  className?: string;
  /** Visible label; null hides it (the select keeps an aria-label). Default "Season:". */
  label?: string | null;
  labelClassName?: string;
}

export default function SeasonSelect({ value, onChange, className, label = 'Season:', labelClassName }: SeasonSelectProps) {
  const [seasons, setSeasons] = useState<SeasonInfo[]>([]);

  useEffect(() => {
    api.getSeasons().then(setSeasons).catch(() => {});
  }, []);

  if (seasons.length <= 1) return null;

  const selected = value ?? pickCurrentSeason(seasons)?.year;

  return (
    <div className="flex items-center gap-2">
      {label != null && <label className={labelClassName ?? 'text-sm font-medium text-text-muted'}>{label}</label>}
      <select
        aria-label="Season"
        value={selected}
        onChange={(e) => onChange(Number(e.target.value))}
        className={
          className ??
          'text-sm border border-ui-border rounded px-2 py-1.5 bg-ui-surface focus:outline-none focus:ring-2 focus:ring-brand/50'
        }
      >
        {seasons.map((s) => (
          <option key={s.year} value={s.year}>
            {s.display_name}{s.is_current ? ' (Current)' : ''}
          </option>
        ))}
      </select>
    </div>
  );
}
