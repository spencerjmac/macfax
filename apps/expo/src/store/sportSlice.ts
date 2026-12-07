import AsyncStorage from '@react-native-async-storage/async-storage';
import { createAsyncThunk, createSlice, type PayloadAction } from '@reduxjs/toolkit';

import { DEFAULT_SPORT_ID, isSportId, type SportId } from '@macfax/core/config/sports';

const SELECTED_SPORT_KEY = 'macfax.selectedSport';

/**
 * Which sport the app is showing (NCAA or NBA). Only the id is stored; the
 * sport's details live in the registry (@macfax/core/config/sports). The choice
 * is kept in AsyncStorage: loadSport reads it once at launch, and the listener
 * in store/index.ts writes it after each change.
 */
export interface SportState {
  selectedId: SportId;
  /** True once the saved choice has been read (or the user picked a sport, which wins over it). */
  hasLoaded: boolean;
}

const initialState: SportState = {
  selectedId: DEFAULT_SPORT_ID,
  hasLoaded: false,
};

/** Read the saved sport id. Null when nothing valid is saved or storage fails: the default stays. */
export const loadSport = createAsyncThunk<SportId | null>('sport/load', async () => {
  try {
    const saved = await AsyncStorage.getItem(SELECTED_SPORT_KEY);
    return isSportId(saved) ? saved : null;
  } catch {
    return null;
  }
});

/** Remember the choice for the next launch. Best effort: a failed write is not worth bothering the user. */
export async function saveSelectedSport(id: SportId): Promise<void> {
  try {
    await AsyncStorage.setItem(SELECTED_SPORT_KEY, id);
  } catch {
    // The choice still applies for this session.
  }
}

const sportSlice = createSlice({
  name: 'sport',
  initialState,
  reducers: {
    setSport(state, action: PayloadAction<SportId>) {
      state.selectedId = action.payload;
      // A pick made while the saved value is still loading beats it.
      state.hasLoaded = true;
    },
  },
  extraReducers: (builder) => {
    builder.addCase(loadSport.fulfilled, (state, action) => {
      if (!state.hasLoaded && action.payload) state.selectedId = action.payload;
      state.hasLoaded = true;
    });
  },
});

export const { setSport } = sportSlice.actions;
export default sportSlice.reducer;
