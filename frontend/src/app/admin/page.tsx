import { AdminPanel } from "@/components/account";
export const metadata = {
  title: "管理后台",
  robots: { index: false, follow: false },
};
export default function AdminPage() {
  return <AdminPanel />;
}
