import { WifiOff, RefreshCw } from "lucide-react";

interface OfflineBannerProps {
  visible: boolean;
  onRetry?: () => void;
}

export function OfflineBanner({ visible, onRetry }: OfflineBannerProps) {
  if (!visible) return null;

  return (
    <div
      role="alert"
      className="sticky top-0 z-50 flex items-center justify-between gap-3 border-b border-amber-500/30 bg-amber-50 px-4 py-2.5 text-sm text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
    >
      <div className="flex items-center gap-2 font-medium">
        <WifiOff className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
        <span>
          Server unavailable — reconnect to your MyMoney server to save or refresh data.
        </span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-amber-500/40 bg-white/80 px-2.5 py-1 text-xs font-semibold text-amber-900 hover:bg-white dark:bg-amber-900/50 dark:text-amber-100"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}
