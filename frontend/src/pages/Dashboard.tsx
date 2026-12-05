import { useEffect, useState } from "react";
import { getSources, getSettings, listItems, type Item, type SettingsMap, type SourceInfo, type SourcesResponse } from "../api";
import { formatDuration, relativeTime } from "../lib/format";
import { sourceMeta, SOURCE_ORDER } from "../lib/sources";
import { Section, inputCls } from "./settings/common";

interface Stats {
  totalItems: number;
  archivedItems: number;
  archivedSizeGB: number;
  itemsBySource: Record<string, number>;
  itemsByDay: { date: string; count: number }[];
  sourceHealth: SourceInfo[];
  quotaUsage: { projected: number; limit: number };
}

export function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [settings, setSettings] = useState<SettingsMap | null>(null);

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const [sources, settingsRes, itemsPage] = await Promise.all([
          getSources(),
          getSettings(),
          listItems({ limit: 5000 }),
        ]);
        setSettings(settingsRes);

        const items = itemsPage.items;
        const totalItems = items.length;
        const archivedItems = items.filter((i) => i.archive_status === "done").length;
        const archivedSizeGB = items
          .filter((i) => i.archive_status === "done" && i.duration_s)
          .reduce((sum, i) => sum + (i.duration_s || 0), 0) * 0.001;

        const itemsBySource: Record<string, number> = {};
        SOURCE_ORDER.forEach((s) => { itemsBySource[s] = 0; });
        items.forEach((i) => { itemsBySource[i.source] = (itemsBySource[i.source] || 0) + 1; });

        const now = new Date();
        const itemsByDay: { date: string; count: number }[] = [];
        for (let d = 13; d >= 0; d--) {
          const date = new Date(now);
          date.setDate(date.getDate() - d);
          date.setHours(0, 0, 0, 0);
          const nextDate = new Date(date);
          nextDate.setDate(nextDate.getDate() + 1);
          const count = items.filter((i) => {
            const found = new Date(i.found_at);
            return found >= date && found < nextDate;
          }).length;
          itemsByDay.push({ date: date.toISOString().split("T")[0], count });
        }

        setStats({
          totalItems,
          archivedItems,
          archivedSizeGB,
          itemsBySource,
          itemsByDay,
          sourceHealth: sources.sources,
          quotaUsage: sources.youtube_quota,
        });
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load dashboard");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) return <DashboardSkeleton />;

  return (
    <div className="mx-auto max-w-6xl p-6 space-y-6">
      <h1 className="text-2xl font-bold">Dashboard</h1>
      {error && (
        <div role="alert" className="rounded-md border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-bad">
          {error}
        </div>
      )}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Total Items" value={stats?.totalItems ?? 0} icon="📦" />
        <StatCard title="Archived" value={stats?.archivedItems ?? 0} icon="💾" subtitle={`${((stats?.archivedItems ?? 0) / (stats?.totalItems || 1) * 100).toFixed(1)}%`} />
        <StatCard title="Est. Storage" value={`${(stats?.archivedSizeGB ?? 0).toFixed(2)} GB`} icon="💿" />
        <StatCard
          title="YouTube Quota"
          value={`${(stats?.quotaUsage.projected ?? 0).toLocaleString()} / ${(stats?.quotaUsage.limit ?? 0).toLocaleString()}`}
          icon="▶"
          subtitle={`${((stats?.quotaUsage.projected ?? 0) / (stats?.quotaUsage.limit || 1) * 100).toFixed(1)}% used`}
          warn={stats && stats.quotaUsage.projected > stats.quotaUsage.limit * 0.8}
        />
      </div>
      <Section title="Source Health">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-muted border-b border-line">
                <th className="pb-2 pr-4">Source</th>
                <th className="pb-2 pr-4">Status</th>
                <th className="pb-2 pr-4">Items</th>
                <th className="pb-2 pr-4">Enabled</th>
                <th className="pb-2 pr-4">Interval</th>
                <th className="pb-2 pr-4">Last Success</th>
                <th className="pb-2">Last Error</th>
              </tr>
            </thead>
            <tbody>
              {SOURCE_ORDER.map((name) => {
                const health = stats?.sourceHealth.find((s) => s.name === name);
                const meta = sourceMeta(name);
                const itemCount = stats?.itemsBySource[name] ?? 0;
                return (
                  <tr key={name} className="border-b border-line/50 hover:bg-panel/50">
                    <td className="py-2 pr-4">
                      <span className={`inline-flex items-center gap-1.5 ${meta.bg} rounded px-2 py-0.5 text-[11px] font-semibold text-black`}>
                        {meta.short}
                      </span>
                    </td>
                    <td className="py-2 pr-4">
                      <span className="inline-flex items-center gap-1.5">
                        <span className={`w-2 h-2 rounded-full ${statusColor(health?.status ?? "off")}`} />
                        <span className="capitalize">{health?.status ?? "off"}</span>
                      </span>
                    </td>
                    <td className="py-2 pr-4 tabular-nums">{itemCount.toLocaleString()}</td>
                    <td className="py-2 pr-4">
                      <span className={health?.enabled ? "text-ok" : "text-muted"}>
                        {health?.enabled ? "✓" : "✗"}
                      </span>
                    </td>
                    <td className="py-2 pr-4 text-muted">{health?.interval_min ?? 0} min</td>
                    <td className="py-2 pr-4 text-muted">
                      {health?.last_success_at
                        ? `${relativeTime(health.last_success_at)} (${new Date(health.last_success_at).toLocaleString()})`
                        : "never"}
                    </td>
                    <td className="py-2 pr-4">
                      {health?.last_error ? (
                        <span className="text-bad truncate block max-w-xs" title={health.last_error}>
                          {health.last_error}
                        </span>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>
      <Section title="Items Found (Last 14 Days)">
        <div className="h-48 flex items-end gap-2">
          {stats?.itemsByDay.map((day, i) => {
            const maxCount = Math.max(...stats.itemsByDay.map((d) => d.count), 1);
            const height = Math.max((day.count / maxCount) * 100, day.count > 0 ? 8 : 0);
            return (
              <div key={day.date} className="flex-1 flex flex-col items-center" style={{ minWidth: 0 }}>
                <div
                  className="w-full bg-accent/60 hover:bg-accent rounded-t transition-colors"
                  style={{ height: `${height}%`, minHeight: day.count > 0 ? "8px" : 0 }}
                  title={`${day.count} items on ${day.date}`}
                />
                <span className="mt-1 text-[10px] text-muted">{day.date.split("-")[1]}/{day.date.split("-")[2]}</span>
              </div>
            );
          })}
        </div>
        <p className="mt-2 text-xs text-muted">
          Total: {stats?.itemsByDay.reduce((sum, d) => sum + d.count, 0).toLocaleString()} items
        </p>
      </Section>
      <Section title="Items by Source">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {SOURCE_ORDER.map((name) => {
            const count = stats?.itemsBySource[name] ?? 0;
            const meta = sourceMeta(name);
            const percentage = stats && stats.totalItems > 0 ? (count / stats.totalItems * 100).toFixed(1) : "0";
            return (
              <div key={name} className="rounded-md border border-line p-3 text-center">
                <div className={`text-2xl font-bold ${meta.bg} text-black`}>{count.toLocaleString()}</div>
                <div className="mt-1 text-sm text-muted">{meta.label}</div>
                <div className="mt-1 h-1.5 bg-line rounded-full overflow-hidden">
                  <div className={`${meta.bg}`} style={{ width: `${percentage}%` }} />
                </div>
                <div className="mt-1 text-xs text-muted">{percentage}%</div>
              </div>
            );
          })}
        </div>
      </Section>
      <Section title="Recent Items">
        <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
          <p className="col-span-full text-center text-muted py-8">
            Recent items feed would go here. See the Feed page for the full list.
          </p>
        </div>
      </Section>
    </div>
  );
}

function StatCard({ title, value, icon, subtitle, warn }: {
  title: string; value: string | number; icon: string; subtitle?: string; warn?: boolean;
}) {
  return (
    <div className={`rounded-lg border border-line p-4 ${warn ? "border-bad/40 bg-bad/5" : ""}`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs text-muted">{title}</p>
          <p className="mt-1 text-2xl font-bold tabular-nums">{value}</p>
          {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
        </div>
        <span className="text-3xl opacity-50">{icon}</span>
      </div>
    </div>
  );
}

function statusColor(status: string) {
  switch (status) {
    case "green": return "bg-ok";
    case "yellow": return "bg-warn";
    case "red": return "bg-bad";
    case "setup": return "bg-accent";
    default: return "bg-muted";
  }
}

function DashboardSkeleton() {
  return (
    <div className="mx-auto max-w-6xl p-6 space-y-6 animate-fade-in">
      <div className="h-8 w-1/4 bg-line rounded skeleton" />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[1,2,3,4].map(i => <div key={i} className="h-24 bg-line rounded skeleton" />)}
      </div>
      <div className="h-6 w-1/3 bg-line rounded skeleton" />
      <div className="h-48 bg-line rounded skeleton" />
      <div className="h-6 w-1/3 bg-line rounded skeleton" />
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[1,2,3,4,5].map(i => <div key={i} className="h-28 bg-line rounded skeleton" />)}
      </div>
    </div>
  );
}