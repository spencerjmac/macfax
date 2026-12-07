import { Text, View } from 'react-native';

import type { LegendItem } from '@/src/lib/vizSummary';

/** A small line or square showing how an entry looks on the chart. */
function Swatch({ item }: { item: LegendItem }) {
  if (item.shape === 'square') return <View style={{ backgroundColor: item.color }} className="h-2.5 w-2.5 rounded-sm" />;
  return (
    <View
      style={{
        width: 16,
        borderTopWidth: item.width ?? 2,
        borderTopColor: item.color,
        borderStyle: item.shape === 'dashed' ? 'dashed' : 'solid',
      }}
    />
  );
}

/** The legend as compact chips, above the chart: a swatch, the name, and the count of visible teams it covers. */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <View className="flex-row flex-wrap gap-2">
      {items.map((item) => (
        <View key={item.id} className="flex-row items-center gap-1.5 rounded-full border border-ink-line bg-ink-2 px-2.5 py-1">
          <Swatch item={item} />
          <Text className="font-sans text-[11px] text-ink-fg">{item.label}</Text>
          {item.count != null ? <Text className="font-mono text-[11px] font-bold text-text-onDark">{item.count}</Text> : null}
        </View>
      ))}
    </View>
  );
}
