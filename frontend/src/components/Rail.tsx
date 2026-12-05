const LINKS = [
  { href: "#/", route: "feed", icon: "◉", label: "Feed" },
  { href: "#/dashboard", route: "dashboard", icon: "▦", label: "Dashboard" },
  { href: "#/archive", route: "archive", icon: "⤓", label: "Archive" },
  { href: "#/settings", route: "settings", icon: "⚙", label: "Settings" },
];

/** Slim icon navigation: a left rail on desktop, a bottom bar on phones. */
export function Rail({ route }: { route: string }) {
  const active = (r: string) => (r === "feed" ? !/^(dashboard|archive|settings)/.test(route) : route.startsWith(r));
  return (
    <nav aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-line bg-panel py-1.5
        md:static md:w-14 md:flex-col md:justify-start md:gap-2 md:border-r md:border-t-0 md:py-3">
      {LINKS.map((l) => (
        <a key={l.route} href={l.href} title={l.label} aria-label={l.label}
          aria-current={active(l.route) ? "page" : undefined}
          className={`mx-auto flex h-10 w-10 items-center justify-center rounded-xl text-lg transition-colors ${
            active(l.route) ? "bg-accent/15 text-accent" : "text-muted hover:bg-line hover:text-ink"
          }`}>
          {l.icon}
        </a>
      ))}
    </nav>
  );
}
