import type { ChecklistItem } from '@macfax/core/types';
import { Text, View } from 'react-native';

import { gold } from '@/src/theme/tokens';

const PASS = '#22c55e';
const FAIL = '#64748b';

/** One check: ✓ / ✗ / – (inactive), its label, value and threshold. Same states as the website's checklist. */
function CheckRow({ item }: { item: ChecklistItem }) {
  if (item.active === false) {
    return (
      <View className="rounded-md border border-dashed border-ink-line px-3 py-2">
        <Text className="font-sans-semibold text-xs text-ink-fg2">– {item.label} · inactive</Text>
        {item.inactive_reason ? <Text className="font-sans text-[11px] text-ink-fg2">{item.inactive_reason}</Text> : null}
      </View>
    );
  }
  return (
    <View
      style={{ borderColor: item.pass ? 'rgba(34,197,94,0.45)' : '#243149' }}
      className="flex-row gap-2 rounded-md border bg-ink px-3 py-2"
    >
      <Text style={{ color: item.pass ? PASS : FAIL }} className="font-sans-bold text-sm">
        {item.pass ? '✓' : '✗'}
      </Text>
      <View className="flex-1">
        <Text className="font-sans-semibold text-xs text-text-onDark">{item.label}</Text>
        <Text className="font-mono text-[11px] text-ink-fg2">
          {item.value} <Text className="opacity-60">({item.threshold})</Text>
        </Text>
      </View>
    </View>
  );
}

/** The full checklist for one team, as the website shows when a Crystal Ball row is expanded. */
export function ChecklistDetail({ items }: { items: ChecklistItem[] }) {
  return (
    <View className="gap-2">
      {items.map((item) => (
        <CheckRow key={item.key} item={item} />
      ))}
    </View>
  );
}

/** Small pass/fail dots for the table's Profile column; inactive checks are hollow. */
export function CheckDots({ items }: { items: ChecklistItem[] }) {
  return (
    <View className="flex-row flex-wrap gap-[3px]">
      {items.map((item) => (
        <View
          key={item.key}
          style={
            item.active === false
              ? { borderWidth: 1, borderColor: FAIL, borderStyle: 'dashed' }
              : { backgroundColor: item.pass ? PASS : '#334155' }
          }
          className="h-2.5 w-2.5 rounded-full"
        />
      ))}
    </View>
  );
}

/** passed/total pill. A Title Profile (all 15 active and passed) is gold, as on the website. */
export function ScoreBadge({ passed, total, titleProfile = false, color }: { passed: number; total: number; titleProfile?: boolean; color?: string }) {
  const tint = titleProfile ? gold.DEFAULT : (color ?? '#c2cde0');
  return (
    <View
      style={{ borderColor: titleProfile ? gold.line : '#243149', backgroundColor: titleProfile ? gold.bg : '#131c2e' }}
      className="flex-row items-baseline self-start rounded-full border px-2 py-0.5"
      accessibilityLabel={titleProfile ? `Title Profile: passed ${passed} of ${total}` : `Passed ${passed} of ${total}`}
    >
      <Text style={{ color: tint }} className="font-mono text-sm font-bold">
        {passed}
      </Text>
      <Text style={{ color: tint }} className="font-mono text-xs opacity-60">
        /{total}
      </Text>
    </View>
  );
}
