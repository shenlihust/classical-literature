import Link from "next/link";
import {
  type LifeContext,
  type Person,
  type RelatedWork,
  yearLabel,
} from "@/lib/types";
import { Sources } from "./shared";

export function RelatedWorks({ works }: { works: RelatedWork[] }) {
  return (
    <div className="life-work-links">
      {works.map((w) => (
        <div key={w.id}>
          <Link className="tag" href={`/works/${w.id}#life-context`}>
            {w.relation === "composition" ? "创作" : "关联阅读"} ·{" "}
            {w.display_title} ↗
          </Link>
          <p className="quiet">{w.note}</p>
        </div>
      ))}
    </div>
  );
}

export function Creation({ context: c }: { context: LifeContext }) {
  return (
    <div className="creation-entry" id={`work-${c.work_id}`}>
      <span className="section-kicker">
        {c.year_min == null ? "系年待考" : "作品创作"}
      </span>
      <h3>
        <Link href={`/works/${c.work_id}#life-context`}>
          {c.display_title} ↗
        </Link>
      </h3>
      <p className="quiet">
        {c.date_label} · {c.stage_label}
      </p>
      <p>{c.summary}</p>
      <details>
        <summary>系年与阶段依据</summary>
        <Sources items={c.sources} />
      </details>
    </div>
  );
}

export function LifeTimeline({ person: p }: { person: Person }) {
  const linked = new Set(
    p.events.flatMap((e) =>
      e.works.filter((w) => w.relation === "composition").map((w) => w.id),
    ),
  );
  const entries = [
    ...p.events.map((e) => ({
      year: e.year_min,
      key: e.id,
      event: e,
      creation: null,
    })),
    ...p.creations
      .filter((c) => c.year_min != null && !linked.has(c.work_id))
      .map((c) => ({
        year: c.year_min!,
        key: c.work_id,
        event: null,
        creation: c,
      })),
  ].sort((a, b) => a.year - b.year || a.key.localeCompare(b.key));
  const undated = p.creations.filter((c) => c.year_min == null);
  return (
    <>
      <p className="quiet">
        创作条目按采用系年排列；“关联阅读”说明人生背景，不表示作品写于该事件当年。
      </p>
      <ol className="life-events">
        {entries.map(({ key, event: e, creation: c }) => (
          <li key={key} id={e ? `event-${e.id}` : undefined}>
            <div className="event-year">
              {c ? (
                c.date_label
              ) : (
                <>
                  {yearLabel(e!.year_min)}
                  {e!.year_min !== e!.year_max && `—${yearLabel(e!.year_max)}`}
                </>
              )}
            </div>
            {c ? (
              <Creation context={c} />
            ) : (
              <div>
                {e!.works
                  .filter((w) => w.relation === "composition")
                  .map((w) => (
                    <span
                      className="life-anchor"
                      id={`work-${w.id}`}
                      key={w.id}
                    />
                  ))}
                <h3>{e!.title}</h3>
                {e!.description && <p>{e!.description}</p>}
                {!!e!.places?.length && (
                  <p className="quiet">
                    地点：{e!.places.map((x) => x.historical_name).join(" · ")}
                  </p>
                )}
                <RelatedWorks works={e!.works} />
                <details>
                  <summary>事件依据</summary>
                  <Sources items={e!.sources} />
                </details>
              </div>
            )}
          </li>
        ))}
      </ol>
      {!!undated.length && (
        <div className="undated-works">
          <h3>尚不能排入具体年份的作品</h3>
          <p className="quiet">保留已知创作处境，待有进一步证据再确定年份。</p>
          {undated.map((c) => (
            <Creation key={c.work_id} context={c} />
          ))}
        </div>
      )}
      {!entries.length && !undated.length && (
        <p className="quiet">暂无收录年表事件。</p>
      )}
    </>
  );
}

export function WorkLifeContext({ context: c }: { context: LifeContext }) {
  return (
    <section className="reading-extra work-life-context" id="life-context">
      <div className="section-heading">
        <h2>写作时的他</h2>
        <span className="tag">生平联读</span>
      </div>
      <p className="life-date">{c.date_label}</p>
      <h3>{c.stage_label}</h3>
      <p>{c.summary}</p>
      {!!c.events.length && (
        <ol className="context-events">
          {c.events.map((e) => (
            <li key={e.id}>
              <span className="quiet">
                {yearLabel(e.year_min)}
                {e.year_min !== e.year_max && `—${yearLabel(e.year_max)}`}
              </span>
              <div>
                <Link href={`/authors/${c.person_id}#event-${e.id}`}>
                  {e.title} ↗
                </Link>
                <p className="quiet">
                  {e.relation === "composition" ? "创作事件" : "生平背景"} ·{" "}
                  {e.note}
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
      <div className="life-actions">
        <Link
          className="outline-button"
          href={`/authors/${c.person_id}#work-${c.work_id}`}
        >
          在{c.author_name}年表中查看 ↗
        </Link>
        {c.year_min != null && (
          <Link href={`/timeline?authors=${c.person_id}&year=${c.year_min}`}>
            查看{yearLabel(c.year_min)}的时光轴 →
          </Link>
        )}
      </div>
      <details>
        <summary>系年与阶段依据</summary>
        <Sources items={c.sources} />
      </details>
    </section>
  );
}
