import { api } from "@/lib/api";
import type { Author, Comparison } from "@/lib/types";
import { Heading } from "@/components/shared";
import { Timeline } from "@/components/timeline";
export const metadata = { title: "作者时光轴" };
export default async function TimelinePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const p = await searchParams;
  const authors = (await api<{ items: Author[] }>("authors")).items;
  const selected = [...new Set((p.authors ?? "P03,P01,P02").split(","))]
    .filter((id) => authors.some((a) => a.id === id))
    .slice(0, 5);
  const parsedYear = Number.parseInt(p.year ?? "1057", 10);
  const query = new URLSearchParams({
    authors: selected.join(","),
    mode: p.mode === "age" ? "age" : "year",
    year: String(
      Math.max(
        -1000,
        Math.min(3000, Number.isFinite(parsedYear) ? parsedYear : 1057),
      ),
    ),
    age: String(
      Math.max(0, Math.min(120, Number.parseInt(p.age || "20", 10) || 0)),
    ),
  });
  const comparison = await api<Comparison>(`timeline?${query}`);
  return (
    <>
      <Heading
        eyebrow="文学的另一种读法"
        title="他们，走过同一片时光。"
        description="对照作者的人生，看见诗文发生的年代。"
      />
      <Timeline authors={authors} initial={comparison} selected={selected} />
    </>
  );
}
