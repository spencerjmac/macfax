import clsx from 'clsx';

export default function QuadBadge({ quad }: { quad: string | null }) {
  if (!quad) return <span className="text-text-muted">—</span>;
  return (
    <span className={clsx(
      'inline-block px-2 py-0.5 rounded text-xs font-semibold',
      quad === 'Q1' ? 'bg-brand/20 text-brand' : quad === 'Q2' ? 'bg-brand/10 text-brand' : 'bg-ui-border text-text-muted',
    )}>
      {quad}
    </span>
  );
}
