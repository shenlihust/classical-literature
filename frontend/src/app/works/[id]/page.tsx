import { api, entityPath } from "@/lib/api";
import type { Work } from "@/lib/types";
import { Reader } from "@/components/reader";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const work = await api<Work>(entityPath("works", id));
  return { title: work.display_title };
}
export default async function WorkPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const work = await api<Work>(entityPath("works", id));
  return <Reader key={work.id} work={work} />;
}
