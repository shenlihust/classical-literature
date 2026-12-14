"use client";

import Link from "next/link";
import { Bookmark, Github, UserRound } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import styles from "./account.module.css";

type User = {
  id: string;
  display_name: string;
  role: "user" | "admin";
  github_login: string;
  github_id: string;
};
type Account = { user: User | null; github_enabled: boolean };
const AccountContext = createContext<{
  data: Account | null;
  error: string;
  refresh: () => Promise<void>;
}>({ data: null, error: "", refresh: async () => {} });

export async function accountRequest<T>(
  path: string,
  method = "GET",
): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method,
    cache: "no-store",
    headers: { "X-Classical-Request": "1" },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string" ? body.detail : "请求失败，请稍后重试",
    );
  }
  return response.json();
}

export function AccountProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<Account | null>(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setData(await accountRequest<Account>("auth/me"));
      setError("");
    } catch {
      setData(null);
      setError("账户服务暂不可用，仍可正常阅读。");
    }
  }, []);
  useEffect(() => {
    let active = true;
    accountRequest<Account>("auth/me")
      .then((value) => {
        if (active) {
          setData(value);
          setError("");
        }
      })
      .catch(() => {
        if (active) setError("账户服务暂不可用，仍可正常阅读。");
      });
    const onFocus = () => {
      void refresh();
    };
    window.addEventListener("focus", onFocus);
    return () => {
      active = false;
      window.removeEventListener("focus", onFocus);
    };
  }, [refresh]);
  return (
    <AccountContext.Provider value={{ data, error, refresh }}>
      {children}
    </AccountContext.Provider>
  );
}

export function AccountMenu() {
  const { data } = useContext(AccountContext);
  return (
    <Link className={styles.menu} href={data?.user ? "/favorites" : "/login"}>
      <UserRound size={18} aria-hidden="true" />
      <span>{data?.user ? "我的收藏" : "登录"}</span>
    </Link>
  );
}

export function LoginPanel({
  returnTo,
  errorCode,
}: {
  returnTo: string;
  errorCode: string;
}) {
  const { data, error, refresh } = useContext(AccountContext);
  const errors: Record<string, string> = {
    expired: "登录请求已过期，请重新开始。",
    cancelled: "你已取消 GitHub 授权，可以重新登录或继续阅读。",
    github: "暂时无法完成 GitHub 登录，请稍后重试。",
    unavailable: "GitHub 登录尚未开放。",
  };
  return (
    <section className={styles.login}>
      <div className="eyebrow">留住喜欢的文字</div>
      <h1>读到喜欢，便收藏。</h1>
      <p>登录后，收藏诗文与作者，在不同设备上继续阅读。</p>
      {errorCode && (
        <p role="alert">{errors[errorCode] || "登录未完成，请重试。"}</p>
      )}
      {error ? (
        <p role="alert">
          {error} <button onClick={() => void refresh()}>重试</button>
        </p>
      ) : !data ? (
        <p role="status">正在读取登录状态…</p>
      ) : data.user ? (
        <Link className="solid-button" href="/favorites">
          进入我的收藏
        </Link>
      ) : data.github_enabled ? (
        <a
          className={styles.github}
          href={`/api/auth/github/start?return_to=${encodeURIComponent(returnTo)}`}
        >
          <Github size={20} aria-hidden="true" />
          使用 GitHub 登录
        </a>
      ) : (
        <p className={styles.notice}>
          GitHub 登录正在准备中，你可以先自由阅读。
        </p>
      )}
      <p className={styles.hint}>
        首次登录将创建本站账户。仅使用 GitHub 公开身份，不请求仓库或邮箱权限。
      </p>
      <Link className="text-link" href="/works">
        暂不登录，继续读诗文 →
      </Link>
    </section>
  );
}

export function FavoriteButton({
  kind,
  id,
}: {
  kind: "works" | "authors";
  id: string;
}) {
  const { data } = useContext(AccountContext);
  return (
    <FavoriteControl
      key={`${data?.user?.id || "guest"}:${kind}:${id}`}
      kind={kind}
      id={id}
    />
  );
}

function FavoriteControl({
  kind,
  id,
}: {
  kind: "works" | "authors";
  id: string;
}) {
  const { data, error: accountError } = useContext(AccountContext);
  const [saved, setSaved] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const path = `favorites/${kind}/${encodeURIComponent(id)}`;
  const uid = data?.user?.id;
  useEffect(() => {
    let active = true;
    if (uid)
      accountRequest<{ saved: boolean }>(path)
        .then((result) => {
          if (active) {
            setSaved(result.saved);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [uid, path]);
  async function toggle() {
    setBusy(true);
    setError("");
    try {
      if (saved === null)
        setSaved((await accountRequest<{ saved: boolean }>(path)).saved);
      else
        setSaved(
          (
            await accountRequest<{ saved: boolean }>(
              path,
              saved ? "DELETE" : "PUT",
            )
          ).saved,
        );
    } catch (e) {
      setError(e instanceof Error ? e.message : "收藏失败，请重试");
    } finally {
      setBusy(false);
    }
  }
  const label = kind === "works" ? "收藏作品" : "收藏作者";
  return (
    <span className={styles.favorite}>
      {data && !data.user ? (
        <Link
          className="outline-button"
          href={`/login?return_to=${encodeURIComponent(`/${kind}/${encodeURIComponent(id)}`)}`}
        >
          <Bookmark size={17} aria-hidden="true" />
          {label}
        </Link>
      ) : (
        <button
          className="outline-button"
          onClick={toggle}
          disabled={busy || !uid || (saved === null && !error)}
          aria-pressed={!!uid && !!saved}
        >
          <Bookmark
            size={17}
            fill={uid && saved ? "currentColor" : "none"}
            aria-hidden="true"
          />
          {busy ? "保存中…" : uid && saved ? "已收藏" : label}
        </button>
      )}
      {(error || accountError) && (
        <small role="alert">
          {error || accountError}
          {error && "（点击按钮重试）"}
        </small>
      )}
    </span>
  );
}

type Favorite = { id: string; title: string; subtitle: string };
export function FavoritesPanel() {
  const { data } = useContext(AccountContext);
  return <FavoritesContent key={data?.user?.id || "guest"} />;
}

function FavoritesContent() {
  const { data, error: accountError, refresh } = useContext(AccountContext);
  const [kind, setKind] = useState<"works" | "authors">("works");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<{
    items: Favorite[];
    total: number;
  } | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState("");
  const uid = data?.user?.id;
  useEffect(() => {
    let active = true;
    if (uid)
      accountRequest<{ items: Favorite[]; total: number }>(
        `favorites/${kind}?page=${page}`,
      )
        .then((r) => {
          if (active) {
            setResult(r);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [uid, kind, page, revision]);
  async function remove(id: string) {
    setBusy(id);
    setError("");
    try {
      await accountRequest(
        `favorites/${kind}/${encodeURIComponent(id)}`,
        "DELETE",
      );
      setResult(null);
      if (result?.items.length === 1 && page > 1) setPage(page - 1);
      else setRevision((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "取消失败，请重试");
    } finally {
      setBusy("");
    }
  }
  async function logout() {
    setBusy("logout");
    try {
      await accountRequest("auth/logout", "POST");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "退出失败，请重试");
    } finally {
      setBusy("");
    }
  }
  if (accountError)
    return (
      <section className={styles.page}>
        <p role="alert">{accountError}</p>
        <button onClick={() => void refresh()}>重试</button>
      </section>
    );
  if (!data) return <p role="status">正在读取账户…</p>;
  if (!data.user) return <LoginPanel returnTo="/favorites" errorCode="" />;
  return (
    <section className={styles.page}>
      <header className={styles.heading}>
        <div>
          <div className="eyebrow">自己的小小藏书阁</div>
          <h1>我的收藏</h1>
          <p>
            {data.user.display_name} ·{" "}
            {data.user.role === "admin" ? "管理员" : "读者"}
          </p>
        </div>
        <div className={styles.actions}>
          {data.user.role === "admin" && (
            <Link className="outline-button" href="/admin">
              管理后台
            </Link>
          )}
          <button onClick={logout} disabled={!!busy}>
            退出登录
          </button>
        </div>
      </header>
      <div className={styles.tabs} aria-label="收藏分类">
        {(
          [
            ["works", "作品"],
            ["authors", "作者"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            aria-pressed={kind === value}
            onClick={() => {
              setKind(value);
              setPage(1);
              setResult(null);
              setError("");
            }}
            disabled={kind === value}
          >
            {label}
          </button>
        ))}
      </div>
      {error && (
        <p role="alert">
          {error}{" "}
          <button onClick={() => setRevision((v) => v + 1)}>重试</button>
        </p>
      )}
      {!result && !error && <p role="status">正在翻开收藏…</p>}
      {result && (
        <>
          <p className="quiet">
            共 {result.total} {kind === "works" ? "篇作品" : "位作者"}
          </p>
          {!result.items.length && (
            <div className={styles.empty}>
              <Bookmark size={30} aria-hidden="true" />
              <h2>把喜欢的{kind === "works" ? "诗文" : "作者"}留在这里</h2>
              <p>在详情页点击收藏，便能在这里再次相逢。</p>
              <Link className="text-link" href={`/${kind}`}>
                去看看 →
              </Link>
            </div>
          )}
          <ul className={styles.list}>
            {result.items.map((item) => (
              <li key={item.id}>
                <Link href={`/${kind}/${encodeURIComponent(item.id)}`}>
                  <strong>{item.title}</strong>
                  <small>
                    {(
                      { poem: "诗", ci: "词", prose: "古文" } as Record<
                        string,
                        string
                      >
                    )[item.subtitle] || item.subtitle}
                  </small>
                </Link>
                <button
                  aria-label={`取消收藏${item.title}`}
                  onClick={() => void remove(item.id)}
                  disabled={!!busy}
                >
                  <Bookmark size={17} fill="currentColor" aria-hidden="true" />
                  {busy === item.id ? "处理中…" : "取消收藏"}
                </button>
              </li>
            ))}
          </ul>
          <div className={styles.actions}>
            <button
              disabled={page === 1}
              onClick={() => {
                setPage(page - 1);
                setResult(null);
              }}
            >
              上一页
            </button>
            <span>第 {page} 页</span>
            <button
              disabled={page * 20 >= result.total}
              onClick={() => {
                setPage(page + 1);
                setResult(null);
              }}
            >
              下一页
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export function AdminPanel() {
  const { data } = useContext(AccountContext);
  return (
    <AdminContent
      key={`${data?.user?.id || "guest"}:${data?.user?.role || "guest"}`}
    />
  );
}

function AdminContent() {
  const { data, error: accountError, refresh } = useContext(AccountContext);
  const [users, setUsers] = useState<{ items: User[]; total: number } | null>(
    null,
  );
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    if (data?.user?.role === "admin")
      accountRequest<{ items: User[]; total: number }>(
        `admin/users?page=${page}`,
      )
        .then((r) => {
          if (active) {
            setUsers(r);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    return () => {
      active = false;
    };
  }, [data, page, revision]);
  if (accountError)
    return (
      <p role="alert">
        {accountError} <button onClick={() => void refresh()}>重试</button>
      </p>
    );
  if (!data) return <p role="status">正在验证权限…</p>;
  if (!data.user) return <LoginPanel returnTo="/admin" errorCode="" />;
  if (data.user.role !== "admin")
    return (
      <section className={styles.page}>
        <h1>此页仅对管理员开放</h1>
        <Link href="/favorites">返回我的收藏</Link>
      </section>
    );
  return (
    <section className={styles.page}>
      <div className="eyebrow">管理后台</div>
      <h1>用户与角色</h1>
      <p className="quiet">查看本站读者及其角色。</p>
      {error && (
        <p role="alert">
          {error}{" "}
          <button onClick={() => setRevision((v) => v + 1)}>重试</button>
        </p>
      )}
      {!users && !error && <p role="status">正在读取用户…</p>}
      {users && (
        <>
          <p>共 {users.total} 位用户</p>
          <ul className={styles.list}>
            {users.items.map((u) => (
              <li key={u.id}>
                <div>
                  <strong>{u.display_name}</strong>
                  <small>
                    @{u.github_login} · GitHub ID {u.github_id}
                  </small>
                </div>
                <span className="tag">
                  {u.role === "admin" ? "管理员" : "普通用户"}
                </span>
              </li>
            ))}
          </ul>
          <div className={styles.actions}>
            <button
              disabled={page === 1}
              onClick={() => {
                setPage(page - 1);
                setUsers(null);
              }}
            >
              上一页
            </button>
            <span>第 {page} 页</span>
            <button
              disabled={page * 20 >= users.total}
              onClick={() => {
                setPage(page + 1);
                setUsers(null);
              }}
            >
              下一页
            </button>
          </div>
        </>
      )}
      <Link className="text-link" href="/favorites">
        返回我的收藏 →
      </Link>
    </section>
  );
}
