'use client';

import { useState } from 'react';
import clsx from 'clsx';
import { ChecklistItem, TeamChecklist } from '@macfax/core/lib/rankings';
import { basisText, checksToList } from './overview';

function FailedLine({ item }: { item: ChecklistItem }) {
  return (
    <li className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-3 text-sm">
      <span className="font-semibold min-w-0">{item.label}</span>
      <span className="font-mono text-xs text-text-muted sm:text-right min-w-0 break-words">
        {item.valueDisplay} <span className="text-text-muted/70">(need {item.thresholdDisplay})</span>
      </span>
    </li>
  );
}

function InactiveLine({ item }: { item: ChecklistItem }) {
  return (
    <li className="text-sm text-text-muted">
      <span className="font-semibold">{item.label}</span>
      <span> · inactive{item.inactiveReason ? `: ${item.inactiveReason}` : ''}</span>
    </li>
  );
}

function FullRow({ item }: { item: ChecklistItem }) {
  const status = !item.active ? 'Inactive' : item.passed ? 'Pass' : item.valueDisplay === 'No data' ? 'No data' : 'Fail';
  return (
    <li className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-0.5 sm:gap-3 text-sm py-1.5 border-b border-ui-border last:border-b-0">
      <span className={clsx('min-w-0', !item.active && 'text-text-muted')}>{item.label}</span>
      <span className="min-w-0 break-words font-mono text-xs text-text-muted sm:text-right">
        {item.active ? `${item.valueDisplay} · need ${item.thresholdDisplay}` : item.inactiveReason ?? ''}
        <span className={clsx('ml-2 font-semibold', status === 'Pass' ? 'text-success' : status === 'Fail' ? 'text-warning' : 'text-text-muted')}>
          {status}
        </span>
      </span>
    </li>
  );
}

/** Crystal Ball in one line: the pass count, then only the checks that failed or are inactive; the full list opens in place. */
export default function CrystalBallCompact({ checklist }: { checklist: TeamChecklist }) {
  const [open, setOpen] = useState(false);
  const { failed, inactive } = checksToList(checklist.items);

  return (
    <section className="bg-ui-card border border-ui-border rounded-lg p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-xl font-bold m-0">Crystal Ball</h2>
        <div className="flex items-baseline gap-2">
          {checklist.titleProfile && <span className="text-xs font-semibold text-gold-ink">Title Profile</span>}
          <span className={clsx('font-mono font-bold', checklist.titleProfile ? 'text-gold-ink' : 'text-text-primary')}>
            {checklist.passedCount} / {checklist.total}
          </span>
          <span className="text-sm text-text-muted">· {basisText(checklist.basis)}</span>
        </div>
      </div>

      {failed.length === 0 && inactive.length === 0 ? (
        <p className="text-sm text-text-muted mt-3 mb-0">Every check passed.</p>
      ) : (
        <ul className="list-none p-0 mt-3 mb-0 space-y-1.5">
          {failed.map((c) => <FailedLine key={c.key} item={c} />)}
          {inactive.map((c) => <InactiveLine key={c.key} item={c} />)}
        </ul>
      )}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="mt-3 text-sm text-brand hover:underline"
      >
        {open ? 'Hide all checks' : 'Show all checks'}
      </button>

      {open && (
        <div className="mt-2">
          <ul className="list-none p-0 m-0">
            {checklist.items.map((c) => <FullRow key={c.key} item={c} />)}
          </ul>
          <p className="text-[11px] text-text-muted mt-3 mb-0">
            Benchmarks come from the national champions since 2005. Every champion since 2005 passed all 15 except two UConn teams (2011, 2014). Of the 57 that passed, 19 won the title and 32 reached the Final Four.
          </p>
        </div>
      )}
    </section>
  );
}
