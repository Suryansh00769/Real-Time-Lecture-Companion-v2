import "./globals.css";

export const metadata = {
  title: "Real-Time Lecture Companion",
  description: "AI-powered lecture understanding and revision",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
