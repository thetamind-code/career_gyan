import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { api } from "./api";
import { useFilters } from "./filters";
import { useDebounced, ErrorBox, Loading } from "./ui";

/** Server-side filtered GET with debounced filter changes. `extra` is appended to the shared filter query string. */
export function useApi<T = any>(path: string, extra = "", opts: { enabled?: boolean; shared?: boolean } = {}): UseQueryResult<T> {
  const { q } = useFilters();
  const dq = useDebounced(q, 350);
  const url = `${path}?${opts.shared === false ? "" : dq}${extra ? (opts.shared === false ? "" : "&") + extra : ""}`;
  return useQuery<T>({ queryKey: [path, url], queryFn: () => api<T>(url), enabled: opts.enabled ?? true, placeholderData: (prev) => prev });
}

export function Async<T>({ q, children }: { q: UseQueryResult<T>; children: (d: T) => React.ReactNode }) {
  if (q.isLoading) return <Loading />;
  if (q.isError) return <ErrorBox error={q.error} />;
  if (!q.data) return null;
  return <div className={q.isFetching ? "opacity-70 transition-opacity" : ""}>{children(q.data)}</div>;
}

export function useLatest(ex: string) {
  return useQuery({ queryKey: ["latest", ex], queryFn: () => api<any>(`/api/exercises/${ex}/latest`) });
}
