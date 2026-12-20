import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pourboire",
  description: "Laissez un pourboire à l'équipe",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
