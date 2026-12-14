import Link from "next/link";
import Image from "next/image";
import { type Person, yearLabel } from "@/lib/types";
import { Sources } from "./shared";
import { AuthorWorks } from "./author-works";
import { LifeTimeline } from "./life-context";
import { JourneyMap } from "./journey-map";
import { FavoriteButton } from "./account";
const nameLabels: Record<string, string> = {
  courtesy: "字",
  art: "号",
  alias: "别名",
};
const factLabels: Record<string, string> = {
  birth_year: "出生年",
  death_year: "去世年",
  birth: "出生年",
  death: "去世年",
};
export function PersonView({ person: p }: { person: Person }) {
  const portrait = p.media?.find((m) => m.role === "portrait_primary" && m.url);
  const hero = p.media?.find((m) => m.role === "illustration" && m.url);
  return (
    <>
      <div className="breadcrumbs">
        {p.is_author === false ? (
          <span>人物</span>
        ) : (
          <Link href="/authors">作者</Link>
        )}
        <span>/</span>
        {p.display_name}
      </div>
      <header className="person-heading">
        {portrait?.url && (
          <Image
            unoptimized
            className="person-portrait"
            src={portrait.url}
            alt={portrait.alt_text}
            width={108}
            height={108}
          />
        )}
        <div>
          <div className="eyebrow">{p.dynasty} · 人物档案</div>
          <h1>{p.display_name}</h1>
          <p className="dates">
            {yearLabel(p.birth?.year_min)}—{yearLabel(p.death?.year_max)}
            {p.facts.length > 0 && (
              <span className="tag">部分生卒资料存异说</span>
            )}
          </p>
          <p>
            {p.names.map((n, i) => (
              <span className="name-alias" key={i}>
                {nameLabels[n.kind] || "别名"}：{n.name}
              </span>
            ))}
          </p>
        </div>
        {p.biography && p.is_author !== false && (
          <div className="account-author-actions">
            <FavoriteButton kind="authors" id={p.id} />
            <Link className="outline-button" href={`/timeline?authors=${p.id}`}>
              放入时光轴 →
            </Link>
          </div>
        )}
      </header>
      {hero?.url && (
        <figure className="person-art">
          <Image
            unoptimized
            src={hero.url}
            alt={hero.alt_text}
            width={1800}
            height={760}
            sizes="(max-width: 900px) 100vw, 1400px"
          />
          <figcaption>
            {hero.caption} · AI 意境插画，人物形象为艺术想象
          </figcaption>
        </figure>
      )}
      <nav className="section-tabs" aria-label="人物页面章节">
        <a href="#overview">概览</a>
        {p.is_author !== false && (
          <a href="#author-works">作品 {p.works.length}</a>
        )}
        {!!p.related_works?.length && (
          <a href="#related-works">相关文献 {p.related_works.length}</a>
        )}
        {!!p.catalog_entries?.length && (
          <a href="#author-catalog">诗词目录 {p.catalog_entries.length}</a>
        )}
        <a href="#life">生平年表 {p.events.length}</a>
        {!!p.journey?.stops.length && <a href="#journey">行迹地图</a>}
        <a href="#person-sources">资料出处</a>
      </nav>
      {!!p.journey?.stops.length && <JourneyMap journey={p.journey} />}
      <div className="person-layout">
        <div>
          <section className="profile-section" id="overview">
            <div className="section-kicker">生平概述</div>
            <p className="quiet">
              AI 参考中文资料整理，来源见页末；存疑史实保留不同说法。
            </p>
            {(p.biography || "暂无独立传记资料。")
              .split("\n\n")
              .map((paragraph, i) => (
                <p className="biography" key={i}>
                  {paragraph}
                </p>
              ))}
            {p.style_summary && (
              <>
                <h2>创作风格</h2>
                <p>{p.style_summary}</p>
                <p className="quiet">编者综合整理，不作为底本原文。</p>
              </>
            )}
          </section>
          {p.is_author !== false && <AuthorWorks key={p.id} works={p.works} />}
          {!!p.related_works?.length && (
            <section className="profile-section" id="related-works">
              <h2>相关文献</h2>
              <p className="quiet">
                以下说明人物与文献的关系，具体归属见各条说明。
              </p>
              {p.related_works.map((work) => (
                <div className="relation" key={work.id}>
                  <h3>
                    <Link href={`/works/${encodeURIComponent(work.id)}`}>
                      {work.display_title}
                    </Link>
                  </h3>
                  <p>{work.note}</p>
                  <Sources items={[work]} />
                </div>
              ))}
            </section>
          )}
          {!!p.catalog_entries?.length && (
            <section className="profile-section" id="author-catalog">
              <div className="section-heading">
                <h2>诗词目录</h2>
                <span>{p.catalog_entries.length} 首</span>
              </div>
              <p className="quiet">
                按所列版本逐篇核对，组诗分首列出。标注“原文待补”的篇目暂不计入已收录正文。
              </p>
              <ol className="author-catalog-list">
                {p.catalog_entries.map((entry) => (
                  <li key={entry.id}>
                    <span className="tag">{entry.section}</span>{" "}
                    {entry.work_id ? (
                      <Link href={`/works/${entry.work_id}`}>
                        {entry.title}
                      </Link>
                    ) : (
                      <strong>{entry.title}</strong>
                    )}
                    <span className="quiet">
                      {" "}
                      ·{" "}
                      {entry.text_state === "available" ? "已收录" : "原文待补"}
                    </span>
                    {entry.url && (
                      <a
                        href={entry.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        aria-label={`${entry.title}目录来源`}
                      >
                        {" "}
                        来源 ↗
                      </a>
                    )}
                  </li>
                ))}
              </ol>
            </section>
          )}
          <section className="profile-section" id="life">
            <div className="section-heading">
              <h2>生平年表</h2>
              <span className="quiet">{p.events.length} 条有据可查的经历</span>
            </div>
            {p.is_author === false && !p.events.length ? (
              <p className="quiet">暂无收录年表事件。</p>
            ) : (
              <LifeTimeline person={p} />
            )}
          </section>
        </div>
        <aside className="person-aside">
          {p.facts.length > 0 && (
            <section className="evidence-box">
              <h2>年代与异说</h2>
              <p className="quiet">
                时光轴使用主记录年份；不同说法保留并列，约龄不等于精确周岁。
              </p>
              {p.facts.map((f, i) => (
                <div className="fact" key={i}>
                  <span className="tag">
                    {f.stance === "adopted" ? "采用说法" : "另一说法"}
                  </span>
                  <strong>
                    {factLabels[f.field_key] || f.field_key}：{f.display_value}
                  </strong>
                  <p>{f.editor_note}</p>
                  <Sources items={[f]} />
                </div>
              ))}
            </section>
          )}
          <section className="evidence-box">
            <h2>人物关系</h2>
            {p.relations.map((r) => (
              <div className="relation" key={r.id}>
                <p>
                  <Link href={`/people/${r.from_person_id}`}>
                    {r.from_name}
                  </Link>
                  <span className="relation-label">
                    {r.name} {r.directed ? "→" : "↔"}
                  </span>
                  <Link href={`/people/${r.to_person_id}`}>{r.to_name}</Link>
                </p>
                <details>
                  <summary>关系依据</summary>
                  <Sources items={r.sources} />
                </details>
              </div>
            ))}
            {!p.relations.length && (
              <p className="quiet">暂无已收录的关系证据。</p>
            )}
          </section>
          <section className="evidence-box" id="person-sources">
            <h2>资料出处</h2>
            <Sources items={p.sources} />
          </section>
        </aside>
      </div>
    </>
  );
}
