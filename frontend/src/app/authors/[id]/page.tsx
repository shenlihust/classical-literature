import { api, entityPath } from "@/lib/api";
import type { Person, Journey } from "@/lib/types";
import { PersonView } from "@/components/person";
export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return {
    title: (await api<Person>(entityPath("authors", id)))
      .display_name,
  };
}
export default async function AuthorPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const person = await api<Person>(entityPath("authors", id));
  if (id === "P01")
    person.journey = await api<Journey>(`authors/${id}/journey`);
  return <PersonView person={person} />;
}
