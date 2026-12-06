import { useDispatch, useSelector } from 'react-redux';

import { getSport, type SportConfig } from '@macfax/core/config/sports';

import type { AppDispatch, RootState } from './index';

/** Typed versions of useDispatch / useSelector. Use these instead of the plain react-redux hooks. */
export const useAppDispatch = useDispatch.withTypes<AppDispatch>();
export const useAppSelector = useSelector.withTypes<RootState>();

/** The registry entry for the sport the user has selected. */
export function useSelectedSport(): SportConfig {
  return getSport(useAppSelector((state) => state.sport.selectedId));
}
