import { View } from 'react-native';

import { OptionPicker, type PickerOption } from '@/src/components/OptionPicker';
import { SegmentedControl } from '@/src/components/ui/SegmentedControl';
import type { FilterSpec } from '@/src/lib/chartFilter';

interface ChartFilterProps<T extends string> {
  value: T;
  options: { id: T; label: string }[];
  onChange: (id: T) => void;
  /** Present when the filter has a Conference choice: the picker shows while it is selected. */
  conference?: {
    options: PickerOption[];
    value: string;
    onChange: (code: string) => void;
    /** The filter id that shows the picker. */
    whenFilter: string;
  };
}

/** The strict team filter above a chart: a full-width segmented control, plus a conference picker when Conference is chosen. */
export function ChartFilter<T extends string>({ value, options, onChange, conference }: ChartFilterProps<T>) {
  return (
    <View className="gap-3">
      <SegmentedControl fill value={value} options={options} onChange={onChange} />
      {conference && value === conference.whenFilter && conference.options.length > 0 ? (
        <View className="flex-row">
          <OptionPicker label="Conference" options={conference.options} value={conference.value} onChange={conference.onChange} />
        </View>
      ) : null}
    </View>
  );
}

/** Segmented-control options from filter specs. */
export const filterOptions = (filters: FilterSpec[]) => filters.map((f) => ({ id: f.id, label: f.label }));
