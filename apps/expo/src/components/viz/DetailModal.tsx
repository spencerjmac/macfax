import { Modal, Pressable, ScrollView, Text, View } from 'react-native';

interface DetailModalProps {
  visible: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  /** Label and handler of the "open team" button. */
  openLabel: string;
  onOpen: () => void;
  children: React.ReactNode;
}

/** A bottom-of-screen card for one row's details (Crystal Ball checks, Cinderella scores). Tap the backdrop to close. */
export function DetailModal({ visible, title, subtitle, onClose, openLabel, onOpen, children }: DetailModalProps) {
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable onPress={onClose} className="flex-1 items-center justify-center bg-black/60 p-4">
        {/* Inner Pressable swallows taps so only the backdrop closes the modal. */}
        <Pressable className="max-h-[85%] w-full max-w-[560px] overflow-hidden rounded-xl border border-ink-line bg-ink-2">
          <View className="border-b border-ink-line px-4 py-3">
            <Text className="font-display-semibold text-base uppercase tracking-wider text-text-onDark">{title}</Text>
            {subtitle ? <Text className="font-sans text-xs text-ink-fg2">{subtitle}</Text> : null}
          </View>
          <ScrollView contentContainerClassName="gap-3 p-4">{children}</ScrollView>
          <View className="flex-row gap-3 border-t border-ink-line p-3">
            <Pressable onPress={onOpen} accessibilityRole="link" className="h-10 flex-1 items-center justify-center rounded-lg bg-brand active:opacity-80">
              <Text className="font-sans-semibold text-sm text-white">{openLabel}</Text>
            </Pressable>
            <Pressable onPress={onClose} accessibilityRole="button" className="h-10 items-center justify-center rounded-lg border border-ink-line px-4 active:bg-ink-3">
              <Text className="font-sans-medium text-sm text-ink-fg">Close</Text>
            </Pressable>
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}
