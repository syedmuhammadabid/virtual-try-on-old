import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Virtual Try-On",
  description: "Assessment shell for mannequin garment rendering.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-stone-50 text-stone-900 antialiased">{children}</body>
    </html>
  );
}
