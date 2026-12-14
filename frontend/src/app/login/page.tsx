import { LoginPanel } from "@/components/account";

export const metadata = {
  title: "登录",
  robots: { index: false, follow: false },
};
export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ return_to?: string; error?: string }>;
}) {
  const query = await searchParams;
  return (
    <LoginPanel
      returnTo={
        typeof query.return_to === "string" ? query.return_to : "/favorites"
      }
      errorCode={typeof query.error === "string" ? query.error : ""}
    />
  );
}
