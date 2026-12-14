"use client";

import { useState } from "react";
import type { WorkSummary } from "@/lib/types";
import { WorkRow } from "./shared";

export function AuthorWorks({ works }: { works: WorkSummary[] }) {
  const [kind, setKind] = useState("");
  const [query, setQuery] = useState("");
  const categories = [
    ["", "全部"],
    ["poem", "诗与曲"],
    ["ci", "词"],
    ["prose", "古文"],
  ];
  const shown = works.filter(
    (w) =>
      (!kind || w.kind === kind) &&
      `${w.display_title} ${w.excerpt || ""}`.includes(query.trim()),
  );
  return (
    <section className="profile-section" id="author-works">
      <div className="section-heading">
        <h2>已收录作品</h2>
        <span>{works.length} 篇原文</span>
      </div>
      {!!works.length && (
        <>
          <div className="author-work-tools">
            <div
              className="browse-chips"
              role="group"
              aria-label="按作品类型筛选"
            >
              {categories.map(([value, label]) => {
                const count = value
                  ? works.filter((w) => w.kind === value).length
                  : works.length;
                return (
                  <button
                    type="button"
                    key={value}
                    aria-pressed={kind === value}
                    disabled={!count}
                    onClick={() => setKind(value)}
                  >
                    {label}
                    <span>{count}</span>
                  </button>
                );
              })}
            </div>
            <label className="author-work-search">
              <span className="sr-only">在这位作者的作品中搜索</span>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="在作品中找篇名、首句"
                maxLength={100}
              />
            </label>
          </div>
          <p className="quiet" aria-live="polite">
            当前显示 {shown.length} 篇
          </p>
        </>
      )}
      {shown.map((w) => (
        <WorkRow work={w} key={w.id} />
      ))}
      {!works.length ? (
        <p className="quiet">原文尚待补入，已核对的篇目可在下方目录查看。</p>
      ) : (
        !shown.length && (
          <div className="empty">
            这一分类中没有匹配的作品。
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setKind("");
              }}
            >
              查看全部作品
            </button>
          </div>
        )
      )}
    </section>
  );
}
