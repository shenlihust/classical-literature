import { api, entityPath } from "@/lib/api";
import type { Person } from "@/lib/types";
import { PersonView } from "@/components/person";
export default async function PersonPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <PersonView
      person={await api<Person>(entityPath("people", id))}
    />
  );
}
