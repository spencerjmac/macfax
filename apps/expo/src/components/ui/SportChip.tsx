import { SPORTS } from '@macfax/core/config/sports';
import { useState } from 'react';
import { Modal, Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Check, ChevronDown } from '@/src/components/ui/icons';
import { useAppDispatch, useSelectedSport } from '@/src/store/hooks';
import { setSport } from '@/src/store/sportSlice';
import { palette } from '@/src/theme/tokens';

/**
 * The header's sport picker: a chip showing the selected sport ("NCAA ▾")
 * that opens a bottom sheet listing the registry's sports. Tapping one selects it.
 */
export function SportChip() {
  const sport = useSelectedSport();
  const dispatch = useAppDispatch();
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState(false);

  return (
    <>
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel={`Sport: ${sport.label}. Change sport`}
        hitSlop={8}
        className="flex-row items-center gap-1 rounded-full border border-ink-line bg-ink-2 py-1 pl-3 pr-2 active:border-brand"
      >
        <Text className="font-display-medium text-sm uppercase tracking-wider text-text-onDark">{sport.label}</Text>
        <ChevronDown color={palette.textOnDark} size={16} strokeWidth={1.5} />
      </Pressable>

      <Modal transparent animationType="slide" visible={open} onRequestClose={() => setOpen(false)}>
        {/* Tapping the dimmed area closes the sheet. */}
        <Pressable
          onPress={() => setOpen(false)}
          accessibilityLabel="Close sport picker"
          className="flex-1 justify-end bg-black/60"
        >
          {/* Absorbs taps so touching the sheet itself does not close it. */}
          <Pressable
            onPress={() => {}}
            style={{ paddingBottom: insets.bottom + 16 }}
            className="w-full max-w-[560px] self-center rounded-t-2xl border border-b-0 border-ink-line bg-ink-2 px-4 pt-4"
          >
            <Text className="mb-2 px-2 font-sans-medium text-xs uppercase tracking-widest text-ink-fg2">Sport</Text>
            {SPORTS.map((item) => {
              const selected = item.id === sport.id;
              return (
                <Pressable
                  key={item.id}
                  onPress={() => {
                    dispatch(setSport(item.id));
                    setOpen(false);
                  }}
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  className="flex-row items-center justify-between rounded-lg px-2 py-3.5 active:bg-ink"
                >
                  <View>
                    <Text
                      className={
                        selected
                          ? 'font-display-semibold text-lg uppercase tracking-wide text-brand2'
                          : 'font-display-semibold text-lg uppercase tracking-wide text-text-onDark'
                      }
                    >
                      {item.label}
                    </Text>
                  </View>
                  {selected ? <Check color={palette.brand2} size={20} strokeWidth={2} /> : null}
                </Pressable>
              );
            })}
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}
