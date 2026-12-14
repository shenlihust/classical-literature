"use client";
import { useSyncExternalStore, useState } from "react";
import { Bookmark } from "lucide-react";
import Link from "next/link";

const KEY = "classical-literature:bookmarks:v1";
type Saved = { id: string; title: string };
function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener("bookmarks-changed", callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener("bookmarks-changed", callback);
  };
}
function snapshot() {
  try {
    return localStorage.getItem(KEY) || "[]";
  } catch {
    return "[]";
  }
}
function parse(value: string): Saved[] {
  try {
    const data = JSON.parse(value);
    return Array.isArray(data)
      ? data.filter(
          (x) =>
            x &&
            typeof x.id === "string" &&
            x.id.length > 0 &&
            x.id.length <= 200 &&
            typeof x.title === "string",
        )
      : [];
  } catch {
    return [];
  }
}
function save(items: Saved[]) {
  localStorage.setItem(KEY, JSON.stringify(items));
  window.dispatchEvent(new Event("bookmarks-changed"));
}
export function BookmarkButton({ id, title }: Saved) {
  const stored = useSyncExternalStore(subscribe, snapshot, () => "[]");
  const items = parse(stored),
    active = items.some((x) => x.id === id);
  const [error, setError] = useState("");
  function toggle() {
    try {
      save(
        active ? items.filter((x) => x.id !== id) : [...items, { id, title }],
      );
      setError("");
    } catch {
      setError("当前浏览器无法保存书签，请检查存储权限。");
    }
  }
  return (
    <>
      <button
        type="button"
        className="bookmark"
        title="仅保存在当前浏览器；账户收藏请使用旁边的收藏按钮"
        aria-pressed={active}
        onClick={toggle}
      >
        <Bookmark size={16} fill={active ? "currentColor" : "none"} />
        {active ? "已加入书签" : "加入书签"}
      </button>
      {error && <span role="alert">{error}</span>}
    </>
  );
}
export function SavedList() {
  const stored = useSyncExternalStore(subscribe, snapshot, () => "[]");
  const items = parse(stored);
  return (
    <div className="saved-list">
      {items.length ? (
        items.map((item) => (
          <article className="saved-row" key={item.id}>
            <Link href={`/works/${encodeURIComponent(item.id)}`}>
              {item.title}
            </Link>
            <BookmarkButton {...item} />
          </article>
        ))
      ) : (
        <div className="empty">
          <h2>还没有留下书签</h2>
          <p>在阅读页点击“加入书签”，把想重读的篇章留在这里。</p>
          <Link href="/works">去读一篇 →</Link>
        </div>
      )}
    </div>
  );
}
