import { Check, ChevronDown } from '@/src/components/ui/icons';
import { useState } from 'react';
import { FlatList, Modal, Pressable, Text } from 'react-native';

import { ink, palette } from '@/src/theme/tokens';

export interface PickerOption {
  id: string;
  label: string;
}

interface OptionPickerProps {
  /** Heading of the list, and the accessible name of the button. */
  label: string;
  options: PickerOption[];
  value: string;
  onChange: (id: string) => void;
}

/** A button that opens a list of choices in a modal (the app's stand-in for a <select>). Same pattern as SeasonSelect. */
export function OptionPicker({ label, options, value, onChange }: OptionPickerProps) {
  const [open, setOpen] = useState(false);
  const selected = options.find((o) => o.id === value) ?? options[0];
  if (!selected) return null;

  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel={`${label}: ${selected.label}. Change`}
        className="h-10 max-w-[260px] flex-row items-center gap-2 rounded-lg border border-ink-line bg-ink-2 px-3 active:border-brand"
      >
        <Text numberOfLines={1} className="flex-shrink font-sans-medium text-sm text-text-onDark">
          {selected.label}
        </Text>
        <ChevronDown color={ink.fg2} size={16} strokeWidth={1.5} />
      </Pressable>

      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
        <Pressable onPress={() => setOpen(false)} className="flex-1 items-center justify-center bg-black/60 p-6">
          <Pressable className="max-h-[70%] w-full max-w-[360px] overflow-hidden rounded-xl border border-ink-line bg-ink-2">
            <Text className="border-b border-ink-line px-4 py-3 font-display-semibold text-sm uppercase tracking-wider text-ink-fg">
              {label}
            </Text>
            <FlatList
              data={options}
              keyExtractor={(o) => o.id}
              renderItem={({ item }) => {
                const active = item.id === selected.id;
                return (
                  <Pressable
                    onPress={() => {
                      setOpen(false);
                      if (!active) onChange(item.id);
                    }}
                    accessibilityRole="button"
                    className="flex-row items-center justify-between border-b border-ink-line px-4 py-3 active:bg-ink-3"
                  >
                    <Text className={`flex-shrink text-base ${active ? 'font-sans-semibold text-brand2' : 'font-sans text-text-onDark'}`}>
                      {item.label}
                    </Text>
                    {active ? <Check color={palette.brand2} size={18} strokeWidth={2} /> : null}
                  </Pressable>
                );
              }}
            />
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}
