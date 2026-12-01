import "./globals.css";
import PointerGlow from "./components/pointer-glow";
import SiteHeader from "./components/site-header";

export const metadata = {
  title: "Lecture Companion",
  description: "Understand, organize, and revisit your lectures.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body>
        <PointerGlow />
        <SiteHeader />
        {children}
      </body>
    </html>
  );
}
