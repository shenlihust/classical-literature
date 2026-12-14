"use client";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

const links = [
  ["/", "发现"],
  ["/works?kind=poetry", "诗词"],
  ["/works?kind=prose", "古文"],
  ["/authors", "作者"],
  ["/timeline", "时光轴"],
  ["/saved", "书签"],
] as const;
export function SiteNavigation() {
  const path = usePathname();
  const params = useSearchParams();
  return (
    <nav aria-label="主导航">
      {links.map(([href, label]) => {
        const target = href.split("?")[0];
        const active =
          target === "/"
            ? path === "/"
            : target === "/works"
              ? path === "/works" &&
                (params.get("kind") === "prose"
                  ? label === "古文"
                  : ["poetry", "poem", "ci"].includes(
                      params.get("kind") || "",
                    ) && label === "诗词")
              : path === target || path.startsWith(target + "/");
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
