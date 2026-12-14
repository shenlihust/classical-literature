import { apiBase } from "@/lib/api";
import { NextRequest } from "next/server";

async function proxy(
  request: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
) {
  const { path } = await params;
  const account = /^(auth|favorites|admin)$/.test(path[0]);
  if (
    !/^(works|authors|people|timeline|filters|meta|home|auth|favorites|admin)$/.test(
      path[0],
    )
  )
    return Response.json({ detail: "接口不存在" }, { status: 404 });
  if (request.method !== "GET" && !account)
    return Response.json({ detail: "不支持此操作" }, { status: 405 });
  try {
    const headers = new Headers();
    if (account) {
      for (const name of ["cookie", "origin", "x-classical-request"])
        if (request.headers.has(name))
          headers.set(name, request.headers.get(name)!);
    }
    const result = await fetch(
      `${apiBase()}/api/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`,
      {
        method: request.method,
        headers,
        redirect: "manual",
        cache: "no-store",
        signal: AbortSignal.timeout(35000),
      },
    );
    const responseHeaders = new Headers({
      "Content-Type": result.headers.get("content-type") || "application/json",
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
    });
    if (account) {
      for (const value of result.headers.getSetCookie())
        responseHeaders.append("Set-Cookie", value);
      if (result.headers.has("location"))
        responseHeaders.set("Location", result.headers.get("location")!);
    }
    return new Response(await result.text(), {
      status: result.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      { detail: "内容服务连接失败，请稍后重试。" },
      { status: 502 },
    );
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as DELETE };
