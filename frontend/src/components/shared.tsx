import Link from "next/link";
import { ArrowUpRight, ArrowRight } from "lucide-react";
import type { Source, WorkSummary } from "@/lib/types";

export function WorkRow({ work }: { work: WorkSummary }) {
  return (
    <article className="work-row">
      <div>
        <div className="eyebrow">
          {work.kind_label}
          {work.form && work.form !== work.kind_label && ` · ${work.form}`}
        </div>
        <h2>
          <Link href={`/works/${work.id}`}>{work.display_title}</Link>
        </h2>
        <div className="meta">
          {!work.authors.length && (
            <span>
              {work.dynasty_group} · {work.attribution_label}
            </span>
          )}
          {work.authors.map((a) => (
            <span key={a.id}>
              {a.dynasty} ·{" "}
              <Link href={`/authors/${a.id}`}>{a.display_name}</Link>
            </span>
          ))}
        </div>
        <p className="excerpt">{work.excerpt}</p>
      </div>
      <Link
        className="row-arrow"
        href={`/works/${work.id}`}
        aria-label={`阅读${work.display_title}`}
      >
        <ArrowUpRight size={21} />
      </Link>
    </article>
  );
}
export function Sources({ items }: { items: Source[] }) {
  return (
    <ul className="source-list">
      {items.map((s, i) => (
        <li key={i}>
          {s.url && /^https?:\/\//.test(s.url) ? (
            <a href={s.url} target="_blank" rel="noopener noreferrer">
              {s.title} ↗
            </a>
          ) : (
            <span>{s.title}</span>
          )}
          <small>{s.locator}</small>
          {s.license_note && (
            <small>
              {s.attribution && `${s.attribution} · `}
              {s.license_url && /^https?:\/\//.test(s.license_url) ? (
                <a
                  href={s.license_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {s.license_note}
                </a>
              ) : (
                s.license_note
              )}
              {s.version && ` · 版本 ${s.version.slice(0, 12)}`}
            </small>
          )}
        </li>
      ))}
    </ul>
  );
}
export function Heading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page-heading">
      <div className="eyebrow">{eyebrow}</div>
      <h1>{title}</h1>
      <p>{description}</p>
    </div>
  );
}
export function More({
  href,
  children,
}: {
  href: string;
  children: React.ReactNode;
}) {
  return (
    <Link className="text-link" href={href}>
      {children}
      <ArrowRight size={16} />
    </Link>
  );
}
