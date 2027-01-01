import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Archive, RotateCcw, Trash2, ArrowUp, ArrowDown, Tag } from "lucide-react";
import { ApiError, apiRequest } from "@/services/api";
import { invalidateFinanceQueries } from "@/lib/query";
import type { Category, CategoryGroup } from "@/types/finance";

export function CategoriesTab() {
  const qc = useQueryClient();
  const [group, setGroup] = useState<CategoryGroup>("expense");
  const [name, setName] = useState("");
  const [color, setColor] = useState("#10b981");
  const [aliasesText, setAliasesText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [newAliasMap, setNewAliasMap] = useState<Record<string, string>>({});

  const { data: categories = [] } = useQuery({
    queryKey: ["categories", group, "all"],
    queryFn: () =>
      apiRequest<Category[]>(`/api/v1/categories?group=${group}&include_archived=true`),
  });

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/api/v1/categories", {
        method: "POST",
        body: JSON.stringify({
          group_type: group,
          name,
          color,
          aliases: aliasesText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      setName("");
      setAliasesText("");
      invalidateFinanceQueries(qc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create category.");
    }
  };

  const handleMove = async (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= categories.length) return;
    const ids = categories.map((c) => c.id);
    [ids[idx], ids[target]] = [ids[target], ids[idx]];
    await apiRequest("/api/v1/categories/reorder", {
      method: "PATCH",
      body: JSON.stringify({ group_type: group, ordered_ids: ids }),
    });
    invalidateFinanceQueries(qc);
  };

  const handleDelete = async (cat: Category) => {
    setError(null);
    if (cat.usage_count > 0) {
      setError(
        `"${cat.name}" is used by ${cat.usage_count} record(s). Archive it to preserve historical reports.`,
      );
      return;
    }
    if (!window.confirm(`Delete category "${cat.name}"?`)) return;
    try {
      await apiRequest(`/api/v1/categories/${cat.id}`, { method: "DELETE" });
      invalidateFinanceQueries(qc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete category.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid max-w-sm grid-cols-3 gap-1 rounded-xl bg-muted p-1 text-xs font-semibold">
        {(["expense", "income", "investment"] as CategoryGroup[]).map((g) => (
          <button
            key={g}
            type="button"
            onClick={() => {
              setGroup(g);
              setError(null);
            }}
            className={`rounded-lg py-2 capitalize transition ${
              group === g ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
            }`}
          >
            {g}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          {error}
        </div>
      )}

      <form onSubmit={handleCreate} className="grid gap-2.5 rounded-2xl border bg-card p-4 shadow-sm sm:grid-cols-4">
        <input required placeholder={`New ${group} category`} value={name} onChange={(e) => setName(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
        <input placeholder="Aliases (comma-separated)" value={aliasesText} onChange={(e) => setAliasesText(e.target.value)} className="h-10 rounded-xl border bg-background px-3 text-sm" />
        <input type="color" aria-label="Category color" value={color} onChange={(e) => setColor(e.target.value)} className="h-10 w-full cursor-pointer rounded-xl border bg-background p-1" />
        <button type="submit" className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground">
          <Plus className="h-4 w-4" /> Add
        </button>
      </form>

      <div className="divide-y rounded-2xl border bg-card shadow-sm">
        {categories.map((cat, idx) => (
          <div key={cat.id} className="space-y-2 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="h-3.5 w-3.5 shrink-0 rounded-full" style={{ backgroundColor: cat.color }} />
                <span className="font-semibold">{cat.name}</span>
                {cat.is_archived && <span className="rounded-full bg-muted px-2 py-0.5 text-[10px]">Archived</span>}
                {cat.usage_count > 0 && (
                  <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-medium text-primary">
                    {cat.usage_count} used
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1">
                <button type="button" aria-label="Move up" onClick={() => void handleMove(idx, -1)} className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted">
                  <ArrowUp className="h-3.5 w-3.5" />
                </button>
                <button type="button" aria-label="Move down" onClick={() => void handleMove(idx, 1)} className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted">
                  <ArrowDown className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label={cat.is_archived ? "Restore category" : "Archive category"}
                  onClick={async () => {
                    await apiRequest(`/api/v1/categories/${cat.id}/${cat.is_archived ? "restore" : "archive"}`, { method: "POST" });
                    invalidateFinanceQueries(qc);
                  }}
                  className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
                >
                  {cat.is_archived ? <RotateCcw className="h-3.5 w-3.5" /> : <Archive className="h-3.5 w-3.5" />}
                </button>
                <button type="button" aria-label="Delete category" onClick={() => void handleDelete(cat)} className="rounded-lg p-1.5 text-muted-foreground hover:text-red-600">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 pl-6">
              <Tag className="h-3 w-3 text-muted-foreground" />
              {cat.aliases.map((al) => (
                <button
                  key={al.id}
                  type="button"
                  title="Click to remove alias"
                  onClick={async () => {
                    await apiRequest(`/api/v1/categories/${cat.id}/aliases/${al.id}`, { method: "DELETE" });
                    invalidateFinanceQueries(qc);
                  }}
                  className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground hover:bg-red-100 hover:text-red-700"
                >
                  {al.alias} ×
                </button>
              ))}
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const val = (newAliasMap[cat.id] ?? "").trim();
                  if (!val) return;
                  await apiRequest(`/api/v1/categories/${cat.id}/aliases`, {
                    method: "POST",
                    body: JSON.stringify({ alias: val }),
                  });
                  setNewAliasMap({ ...newAliasMap, [cat.id]: "" });
                  invalidateFinanceQueries(qc);
                }}
                className="inline-flex items-center gap-1"
              >
                <input
                  placeholder="+ alias"
                  value={newAliasMap[cat.id] ?? ""}
                  onChange={(e) => setNewAliasMap({ ...newAliasMap, [cat.id]: e.target.value })}
                  className="h-6 w-24 rounded-full border bg-background px-2 text-[11px]"
                />
              </form>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
