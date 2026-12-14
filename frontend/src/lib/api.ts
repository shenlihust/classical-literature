import "server-only";
import { notFound } from "next/navigation";

export const apiBase = () =>
  process.env.API_BASE_URL || "http://127.0.0.1:3210";
export function entityPath(
  resource: "authors" | "people" | "works",
  routeId: string,
) {
  // Client navigation can deliver an encoded dynamic segment; encode exactly once.
  try {
    return `${resource}/${encodeURIComponent(decodeURIComponent(routeId))}`;
  } catch {
    notFound();
  }
}
export async function api<T>(path: string): Promise<T> {
  const response = await fetch(`${apiBase()}/api/${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(10000),
  });
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error(`内容服务暂不可用（${response.status}）`);
  return response.json() as Promise<T>;
}
