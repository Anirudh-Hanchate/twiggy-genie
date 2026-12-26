import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie — AI Food Ordering Over MCP",
  description:
    "Order food from any AI assistant over MCP. Browse restaurants, filter conservatively for allergens, manage your live cart, and confirm orders transparently.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
