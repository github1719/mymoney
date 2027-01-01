import { useQuery } from "@tanstack/react-query";
import { Globe, ShieldCheck, Smartphone, Wifi } from "lucide-react";
import { apiRequest } from "@/services/api";

export function NetworkTab() {
  const { data } = useQuery({
    queryKey: ["network-info"],
    queryFn: () =>
      apiRequest<{
        local_url: string;
        lan_ips: string[];
        lan_urls: string[];
        tailscale_command: string;
        lan_start_command: string;
      }>("/api/v1/settings/network-info"),
  });

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border bg-card p-5 shadow-sm space-y-2">
        <div className="flex items-center gap-2 font-semibold"><Globe className="h-4 w-4 text-primary" /> Local Laptop Access</div>
        <code className="block rounded-xl bg-muted px-3 py-2 text-sm">{data?.local_url ?? "http://127.0.0.1:8000"}</code>
      </section>

      <section className="rounded-2xl border bg-card p-5 shadow-sm space-y-2">
        <div className="flex items-center gap-2 font-semibold"><Wifi className="h-4 w-4 text-primary" /> Home Wi-Fi Access (iPhone Safari)</div>
        <p className="text-xs text-muted-foreground">Start the server with LAN mode enabled, then open one of these URLs on your iPhone on the same Wi-Fi:</p>
        <code className="block rounded-xl bg-muted px-3 py-2 text-sm">{data?.lan_start_command ?? "scripts\\start.bat --lan"}</code>
        {(data?.lan_urls ?? []).map((u) => (
          <code key={u} className="block rounded-xl border px-3 py-2 text-sm">{u}</code>
        ))}
      </section>

      <section className="rounded-2xl border bg-card p-5 shadow-sm space-y-2">
        <div className="flex items-center gap-2 font-semibold"><Smartphone className="h-4 w-4 text-primary" /> Secure Remote Access (Tailscale HTTPS)</div>
        <p className="text-xs text-muted-foreground">Install Tailscale on both Windows and your iPhone, keep MyMoney bound to <code>127.0.0.1:8000</code>, and run:</p>
        <code className="block rounded-xl bg-muted px-3 py-2 text-sm">{data?.tailscale_command ?? "tailscale serve --bg http://127.0.0.1:8000"}</code>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground pt-1">
          <ShieldCheck className="h-4 w-4 text-primary" />
          Never use public router port forwarding. Always require login for remote access.
        </p>
      </section>
    </div>
  );
}
