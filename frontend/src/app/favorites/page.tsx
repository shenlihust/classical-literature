import { FavoritesPanel } from "@/components/account";
export const metadata = {
  title: "我的收藏",
  robots: { index: false, follow: false },
};
export default function FavoritesPage() {
  return <FavoritesPanel />;
}
