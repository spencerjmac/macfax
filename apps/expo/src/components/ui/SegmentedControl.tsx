import { Pressable, Text, View } from 'react-native';

interface SegmentedControlProps<T extends string> {
  value: T;
  options: { id: T; label: string }[];
  onChange: (id: T) => void;
  /** Stretch to the full width with equal segments, instead of fitting the labels. */
  fill?: boolean;
}

/** A row of exclusive choices (Teams | Players, Regular season | Playoffs). The app's stand-in for web's <select> and tab buttons. */
export function SegmentedControl<T extends string>({ value, options, onChange, fill = false }: SegmentedControlProps<T>) {
  return (
    <View className={`h-10 flex-row overflow-hidden rounded-lg border border-ink-line bg-ink-2 ${fill ? 'w-full' : ''}`}>
      {options.map((option, i) => {
        const active = option.id === value;
        return (
          <Pressable
            key={option.id}
            onPress={() => onChange(option.id)}
            accessibilityRole="button"
            accessibilityState={{ selected: active }}
            className={`justify-center px-3 ${fill ? 'flex-1 items-center' : ''} ${i > 0 ? 'border-l border-ink-line' : ''} ${
              active ? 'bg-brand/20' : 'active:bg-ink-3'
            }`}
          >
            <Text className={`font-sans-medium text-sm ${active ? 'text-brand2' : 'text-ink-fg'}`}>{option.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
