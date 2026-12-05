import { ReactNode } from "react";

export function Skeleton({ className = "", children }: { className?: string; children?: ReactNode }) {
  return (
    <div className={`skeleton rounded-lg ${className}`} aria-hidden="true">
      {children}
    </div>
  );
}

export function FeedSkeleton({ count = 6 }: { count?: number }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="flex min-w-0 flex-col animate-fade-in" style={{ animationDelay: `${i * 50}ms` }}>
          <Skeleton className="aspect-video w-full" />
          <Skeleton className="mt-2 h-4 w-3/4" />
          <Skeleton className="mt-1 h-3 w-1/2" />
          <Skeleton className="mt-2 h-6 w-full" />
        </div>
      ))}
    </div>
  );
}

export function ArchiveSkeleton({ count = 6 }: { count?: number }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="flex min-w-0 flex-col animate-fade-in" style={{ animationDelay: `${i * 50}ms` }}>
          <Skeleton className="aspect-video w-full" />
          <Skeleton className="mt-2 h-4 w-3/4" />
          <Skeleton className="mt-1 h-3 w-1/2" />
          <Skeleton className="mt-2 h-6 w-full" />
        </div>
      ))}
    </div>
  );
}

export function SettingsSkeleton() {
  return (
    <div className="mx-auto max-w-3xl p-6 space-y-6">
      <Skeleton className="h-6 w-1/4" />
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="rounded-md border border-line p-5 space-y-4">
          <div className="flex items-center gap-3">
            <Skeleton className="h-5 w-5 rounded-full" />
            <Skeleton className="h-6 w-1/3" />
          </div>
          <Skeleton className="h-4 w-1/2" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-8 w-1/4" />
        </div>
      ))}
    </div>
  );
}