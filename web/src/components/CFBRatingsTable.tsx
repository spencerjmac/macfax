'use client';

import { useMemo, useState } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  ColumnDef,
  flexRender,
  SortingState,
} from '@tanstack/react-table';
import clsx from 'clsx';
import HeaderWithTooltip from './HeaderWithTooltip';
import GroupedTableHead, { cellClass, withMeta } from './table/GroupedTableHead';
import MetricValue from './table/MetricValue';
import MetricDefinitionsCard from './MetricDefinitionsCard';
import HeatLegend from './HeatLegend';
import { computeRanks, heatStyleFromPercentile, RankData } from '@macfax/core/lib/rankingUtils';
import { withNullsLast } from '@/lib/nullsLast';
import {
  CFB_DEFINITIONS, CFB_METRICS, conferenceList, formatValue, winShare,
  type CfbMetric, type CfbMetricKey, type CfbTeamRow,
} from '@/lib/cfbRatings';

interface CFBRatingsTableProps {
  data: CfbTeamRow[];
}

const METRIC_KEYS: CfbMetricKey[] = ['rating', 'adj_points_for', 'adj_points_against', 'sos_played'];

/** FBS ratings table (L1 v0): the NCAA ratings table's head, value cells and heat map on CFB rows. */
export default function CFBRatingsTable({ data }: CFBRatingsTableProps) {
  const [sorting, setSorting] = useState<SortingState>([{ id: 'rank', desc: false }]);
  const [globalFilter, setGlobalFilter] = useState('');
  const [conferenceFilter, setConferenceFilter] = useState('all');

  const conferences = useMemo(() => conferenceList(data), [data]);
  const filteredData = useMemo(
    () => (conferenceFilter === 'all' ? data : data.filter((t) => t.conference === conferenceFilter)),
    [data, conferenceFilter],
  );

  // Ranks and heat come from every FBS team, so colours don't change with the conference filter.
  const metricRanks = useMemo(() => {
    const ranks = new Map<CfbMetricKey, Map<string, RankData>>();
    METRIC_KEYS.forEach((key) => {
      const meta = CFB_METRICS[key];
      ranks.set(key, computeRanks(data.map((t) => ({ id: String(t.team_id), value: t[key] })), meta.better));
    });
    return ranks;
  }, [data]);

  const columns = useMemo(() => {
    const metricColumn = (meta: CfbMetric): ColumnDef<CfbTeamRow> => ({
      accessorKey: meta.key,
      header: () => <HeaderWithTooltip label={meta.label} better={meta.better} tooltip={meta.tooltip} />,
      cell: (info) => {
        const value = info.getValue<number | null>();
        const rankData = metricRanks.get(meta.key)?.get(String(info.row.original.team_id));
        const heat = value != null ? heatStyleFromPercentile(rankData?.percentile ?? null, meta.better) : {};
        return (
          <MetricValue
            text={formatValue(value, meta.signed)}
            heat={heat}
            rank={rankData?.rank}
            showRank={meta.showRank}
            column={info.column}
          />
        );
      },
      size: 100,
      sortDescFirst: meta.better !== 'lower',
    });

    const cols: ColumnDef<CfbTeamRow>[] = [
      {
        accessorKey: 'rank',
        header: 'Rk',
        meta: { align: 'left' },
        sortDescFirst: false,
        cell: (info) => <span className="font-mono font-semibold">{info.getValue<number>()}</span>,
        size: 50,
      },
      {
        accessorKey: 'name',
        header: 'Team',
        meta: { align: 'left' },
        cell: (info) => {
          const team = info.row.original;
          return (
            <div className="flex items-center space-x-2">
              {team.logo_url ? (
                <img
                  src={team.logo_url}
                  alt={team.name}
                  className="w-6 h-6 object-contain"
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.display = 'none';
                  }}
                />
              ) : (
                <div className="w-6 h-6 bg-ui-surface rounded-full flex items-center justify-center text-xs font-bold text-text-muted">
                  {team.name.charAt(0)}
                </div>
              )}
              <span className="font-medium">{team.name}</span>
            </div>
          );
        },
        size: 220,
      },
      {
        accessorKey: 'conference',
        header: 'Conf',
        meta: { align: 'left' },
        cell: (info) => <span className="text-text-muted text-xs uppercase">{info.getValue<string>()}</span>,
        size: 130,
      },
      {
        id: 'record',
        header: 'Record',
        accessorFn: (row) => winShare(row),
        cell: (info) => <span className="font-mono text-sm">{info.row.original.record || '-'}</span>,
        sortDescFirst: true,
        size: 70,
      },
      withMeta(metricColumn(CFB_METRICS.rating), { emphasis: true }),
      metricColumn(CFB_METRICS.adj_points_for),
      metricColumn(CFB_METRICS.adj_points_against),
      metricColumn(CFB_METRICS.sos_played),
    ];
    return withNullsLast(cols);
  }, [metricRanks]);

  const table = useReactTable({
    data: filteredData,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4 items-center">
        <div className="flex-1 min-w-[200px]">
          <input
            type="text"
            value={globalFilter ?? ''}
            onChange={(e) => setGlobalFilter(e.target.value)}
            placeholder="Search teams..."
            className="w-full px-3 py-2 bg-ui-surface border border-ui-border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brand/50"
          />
        </div>
        <select
          value={conferenceFilter}
          onChange={(e) => setConferenceFilter(e.target.value)}
          className="px-3 py-2 bg-ui-surface border border-ui-border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brand/50"
        >
          <option value="all">All Conferences</option>
          {conferences.map((conf) => (
            <option key={conf} value={conf}>{conf}</option>
          ))}
        </select>
        <div className="text-sm text-text-muted">
          Showing {table.getFilteredRowModel().rows.length} teams
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-2">
        <HeatLegend basis="all FBS teams" note="SOS: teal = harder schedule" />
      </div>

      <div className="overflow-x-auto border border-ui-border rounded-lg">
        <table className="w-full">
          <GroupedTableHead headerGroups={table.getHeaderGroups()} tone="ink" />
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="border-b border-ui-border hover:bg-ui-hover transition-colors">
                {row.getVisibleCells().map((cell) => (
                  <td
                    key={cell.id}
                    className={clsx('py-2 text-sm px-3', cellClass(cell.column))}
                    style={{ width: cell.column.getSize() }}
                  >
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {table.getFilteredRowModel().rows.length === 0 && (
        <div className="text-center py-8 text-text-muted">No teams found matching your search.</div>
      )}

      <MetricDefinitionsCard definitions={CFB_DEFINITIONS} />
    </div>
  );
}
