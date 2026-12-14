import type { Metadata } from "next";
import Link from "next/link";
import { Search, BookOpen } from "lucide-react";
import { Suspense } from "react";
import { Appearance } from "@/components/appearance";
import { appearanceBootstrap } from "@/lib/appearance";
import { SiteNavigation } from "@/components/site-navigation";
import { AccountMenu, AccountProvider } from "@/components/account";
import { api } from "@/lib/api";
import "./globals.css";
import "./themes.css";

export const dynamic = "force-dynamic";
export async function generateMetadata(): Promise<Metadata> {
  const meta = await api<{ mode: string }>("meta").catch(() => null);
  return {
    title: {
      default: "古诗文 · 在字里行间，与古人相逢",
      template: "%s · 古诗文",
    },
    description: "读诗文、识作者，在字里行间，与古人相逢。",
    robots:
      meta?.mode === "published" ? undefined : { index: false, follow: false },
  };
}
export default async function Layout({
  children,
}: {
  children: React.ReactNode;
}) {
  const meta = await api<{ mode: string }>("meta").catch(() => null);
  return (
    // The head script sets only the root appearance attributes before hydration.
    <html lang="zh-CN" data-scroll-behavior="smooth" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: appearanceBootstrap }} />
      </head>
      {/* Browser extensions may add attributes to body before React hydrates.
          Ignore only this element's attributes; descendants remain checked. */}
      <body suppressHydrationWarning>
        <AccountProvider>
          <a className="skip-link" href="#main">
            跳到正文
          </a>
          <header className="site-header">
            <div className="header-inner">
              <Link className="brand" href="/">
                <BookOpen size={27} strokeWidth={1.6} aria-hidden="true" />
                <span>古诗文</span>
              </Link>
              <Suspense
                fallback={
                  <nav aria-label="主导航">
                    <Link href="/works">诗文</Link>
                    <Link href="/authors">作者</Link>
                  </nav>
                }
              >
                <SiteNavigation />
              </Suspense>
              <form className="header-search" action="/works" role="search">
                <label className="sr-only" htmlFor="header-q">
                  搜索诗文、作者或诗句
                </label>
                <input
                  id="header-q"
                  name="q"
                  placeholder="搜一首诗，一位故人"
                />
                <button aria-label="搜索">
                  <Search size={17} />
                </button>
              </form>
              <Appearance />
              <AccountMenu />
            </div>
          </header>
          {meta?.mode === "preview" && (
            <div className="preview-banner">
              内容预览{" "}
              <span>· 正文、注音与译注处于整理和校订阶段，未公开发布。</span>
            </div>
          )}
          <main id="main" className="site-main">
            {children}
          </main>
          <footer className="site-footer">
            <span className="serif">在字里行间，与古人相逢。</span>
            <span>简体阅读 · 出处可查 · 年代存疑处保留说明</span>
          </footer>
        </AccountProvider>
      </body>
    </html>
  );
}
