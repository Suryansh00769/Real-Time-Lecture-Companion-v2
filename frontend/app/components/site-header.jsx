"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearAuthToken, getAuthToken } from "../lib/api";

const navigation = [
  { href: "/", label: "Library" },
  { href: "/upload", label: "Upload" },
  { href: "/performance", label: "Insights" },
];

export default function SiteHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const headerRef = useRef(null);
  const [signedIn, setSignedIn] = useState(false);
  const isLoginPage = pathname === "/login";

  useEffect(() => {
    setSignedIn(Boolean(getAuthToken()));
  }, [pathname]);

  useEffect(() => {
    const header = headerRef.current;
    if (!isLoginPage || !header) return undefined;

    const frameId = window.requestAnimationFrame(() => {
      header.classList.add("header-enter-active");
    });
    return () => {
      window.cancelAnimationFrame(frameId);
      header.classList.remove("header-enter-active");
    };
  }, [isLoginPage, pathname]);

  function signOut() {
    clearAuthToken();
    setSignedIn(false);
    router.replace("/login");
  }

  return (
    <header
      className={`site-header${isLoginPage ? " login-header" : ""}`}
      ref={headerRef}
    >
      <div className="site-header-inner">
        <Link className="brand" href={signedIn ? "/" : "/login"}>
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none">
              <defs>
                <linearGradient id="book-page-left" x1="5" y1="8" x2="16" y2="25" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#F5F1FF" stopOpacity="0.96" />
                  <stop offset="1" stopColor="#B9A5FF" stopOpacity="0.62" />
                </linearGradient>
                <linearGradient id="book-page-right" x1="16" y1="9" x2="27" y2="25" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#D8FFF5" stopOpacity="0.92" />
                  <stop offset="1" stopColor="#65E5C1" stopOpacity="0.58" />
                </linearGradient>
                <linearGradient id="book-outline" x1="5" y1="8" x2="27" y2="24" gradientUnits="userSpaceOnUse">
                  <stop stopColor="#F3EFFF" />
                  <stop offset="1" stopColor="#8CF0D5" />
                </linearGradient>
              </defs>
              <path
                d="M5 8.5c4-1.4 7.6-.7 11 2v13.8c-3.4-2.1-7-2.7-11-1.5V8.5Z"
                fill="url(#book-page-left)"
              />
              <path
                d="M27 8.5c-4-1.4-7.6-.7-11 2v13.8c3.4-2.1 7-2.7 11-1.5V8.5Z"
                fill="url(#book-page-right)"
              />
              <path
                d="M5 8.5c4-1.4 7.6-.7 11 2 3.4-2.7 7-3.4 11-2v14.3c-4-1.2-7.6-.6-11 1.5-3.4-2.1-7-2.7-11-1.5V8.5Z"
                stroke="url(#book-outline)"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M16 10.5v13.8M8.2 12.2c2.3-.5 4.4-.2 6.2.9m9.4-.9c-2.3-.5-4.4-.2-6.2.9"
                stroke="#FFF"
                strokeOpacity="0.78"
                strokeWidth="1"
                strokeLinecap="round"
              />
              <path
                d="m24.5 3.4.75 1.9 1.9.75-1.9.75-.75 1.9-.75-1.9-1.9-.75 1.9-.75.75-1.9Z"
                fill="#FFF6D6"
              />
              <circle cx="7" cy="5.9" r="1" fill="#65E5C1" />
            </svg>
          </span>
          <span className="brand-copy">
            <strong>Lecture <span>Companion</span></strong>
            <small>LEARN WITH CONTEXT</small>
          </span>
        </Link>

        {signedIn && !isLoginPage ? (
          <nav className="site-nav" aria-label="Main navigation">
            {navigation.map((item) => {
              const isActive = item.href === "/"
                ? pathname === "/" || pathname.startsWith("/lectures/")
                : pathname.startsWith(item.href);
              return (
                <Link
                  className={`nav-link${isActive ? " active" : ""}`}
                  href={item.href}
                  key={item.href}
                  aria-current={isActive ? "page" : undefined}
                >
                  {item.label}
                </Link>
              );
            })}
            <button className="button-quiet" type="button" onClick={signOut}>
              Sign out
            </button>
          </nav>
        ) : (
          <span className="header-note">
            <span className="status-dot" />
            Private learning workspace
          </span>
        )}
      </div>
    </header>
  );
}
