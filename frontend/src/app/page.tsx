import Link from "next/link";
import Image from "next/image";
import { ArrowRight, ArrowUpRight, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { Author, Work, WorkSummary } from "@/lib/types";
import { WorkRow, More } from "@/components/shared";
import styles from "./home.module.css";

export default async function Home() {
  const { works, featured, authors, total } = await api<{
    works: WorkSummary[];
    featured: Work | null;
    authors: Author[];
    total: number;
  }>("home");
  return (
    <div className={styles.home}>
      <section className={styles.hero} aria-labelledby="home-title">
        <Image
          src="/art/landscape.webp"
          alt=""
          fill
          priority
          sizes="(max-width: 800px) 100vw, 1300px"
          className={styles.landscape}
        />
        <div className={styles.heroBody}>
          <p className={styles.eyebrow}>山河万里 · 诗意相逢</p>
          <h1 id="home-title">
            在字里行间，
            <br />
            见天地，<em>见自己。</em>
          </h1>
          <p className={styles.heroDescription}>
            把片刻留给诗文。
            <br />
            从一轮明月，读到千年前的心事。
          </p>
          <Link
            href={
              featured ? `/works/${encodeURIComponent(featured.id)}` : "/works"
            }
            className={styles.heroAction}
          >
            从一首诗开始 <ArrowUpRight size={20} />
          </Link>
        </div>
        <span className={styles.artNote}>青绿山水 · AI 意境插画</span>
        <div className={styles.heroFooter}>
          <span>诗文有境，阅读无界</span>
          <span>向下，遇见一首诗 ↓</span>
        </div>
      </section>
      <section className={styles.intro}>
        <div>
          <p className={styles.eyebrow}>循句寻人</p>
          <h2>你想起了哪一句？</h2>
        </div>
        <div className={styles.searchArea}>
          <form className={styles.search} action="/works" role="search">
            <Search size={20} aria-hidden="true" />
            <label htmlFor="home-q" className="sr-only">
              搜索篇名、作者或诗句
            </label>
            <input
              id="home-q"
              name="q"
              placeholder="篇名、作者，或记忆中的一句"
              maxLength={200}
            />
            <button type="submit">搜索</button>
          </form>
          <div className={styles.suggestions}>
            <span>从这里读起</span>
            {["苏轼", "明月", "山"].map((q) => (
              <Link key={q} href={`/works?q=${encodeURIComponent(q)}`}>
                {q}
                <ArrowUpRight size={12} aria-hidden="true" />
              </Link>
            ))}
          </div>
        </div>
      </section>
      <nav className={styles.categories} aria-label="按体裁阅读">
        {[
          ["poem", "诗与曲", "短长句里，自有天地"],
          ["ci", "词", "读一阕，懂一份心事"],
          ["prose", "古文", "文章千古，风骨长存"],
        ].map(([kind, name, desc]) => (
          <Link key={kind} href={`/works?kind=${kind}`}>
            <strong>{name}</strong>
            <span>{desc}</span>
            <ArrowRight size={18} aria-hidden="true" />
          </Link>
        ))}
      </nav>
      {/* 1344 = 864px reading + 24px gutter + 456px discovery at 1440. */}
      <div className={styles.discovery}>
        <section className={styles.featured}>
          <div className={styles.sectionHeading}>
            <h2>此间一首</h2>
            <span>留一点时间，读一点诗</span>
          </div>
          {featured ? (
            <>
              <h3>
                <Link href={`/works/${encodeURIComponent(featured.id)}`}>
                  {featured.display_title}
                </Link>
              </h3>
              <p className={styles.meta}>
                {featured.authors.map((a) => (
                  <span key={a.id}>
                    {a.dynasty} ·{" "}
                    <Link href={`/authors/${encodeURIComponent(a.id)}`}>
                      {a.display_name}
                    </Link>
                  </span>
                ))}
              </p>
              <div className={styles.verse}>
                {featured.paragraphs.map((p) => (
                  <p key={p.id}>
                    {(
                      p.text.match(/[^，。！？；]+[，。！？；]?/gu) || [p.text]
                    ).map((clause, i) => (
                      <span key={i}>{clause}</span>
                    ))}
                  </p>
                ))}
              </div>
              <More href={`/works/${encodeURIComponent(featured.id)}`}>
                读原文与译注
              </More>
            </>
          ) : (
            <p className="empty">暂无已发布作品。</p>
          )}
        </section>
        <aside className={styles.side}>
          <section className={styles.authors}>
            <div className={styles.sectionHeading}>
              <h2>纸上故人</h2>
              <More href="/authors">全部作者</More>
            </div>
            {authors.slice(0, 4).map((a) => (
              <Link
                className={styles.author}
                key={a.id}
                href={`/authors/${encodeURIComponent(a.id)}`}
              >
                <span>
                  <strong>{a.display_name}</strong>
                  <small>
                    {a.dynasty} · {a.work_count} 篇作品
                  </small>
                </span>
                <ArrowUpRight size={17} aria-hidden="true" />
              </Link>
            ))}
          </section>
          <Link className={styles.timeline} href="/timeline">
            <span>
              <strong>在同一段时光里，遇见他们</strong>
              <small>对照作者生平与创作，读懂诗文背后的时代。</small>
            </span>
            <ArrowUpRight size={20} aria-hidden="true" />
          </Link>
        </aside>
      </div>
      <section className={styles.collection}>
        <div className={styles.sectionHeading}>
          <h2>再读一篇</h2>
          <More href="/works">浏览全部 {total} 篇</More>
        </div>
        <div className={styles.selected}>
          {works.map((work) => (
            <WorkRow key={work.id} work={work} />
          ))}
        </div>
      </section>
    </div>
  );
}
