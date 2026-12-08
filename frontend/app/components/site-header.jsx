"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearAuthToken, getAuthToken } from "../lib/api";

const navigation = [
  { href: "/", label: "Library" },
  { href: "/upload", label: "Upload" },
  { href: "/performance", label: "Insights" },
  { href: "/about", label: "About" },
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
            <span className="book-spine" />
          </span>
          <span className="brand-copy">
            <strong>Lecture <span>Companion</span></strong>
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
          <div className="site-nav">
            {!isLoginPage && (
              <Link className={`nav-link${pathname === "/about" ? " active" : ""}`} href="/about">About</Link>
            )}
            <span className="header-note">
            <span className="status-dot" />
            Lecture notebook
            </span>
          </div>
        )}
      </div>
    </header>
  );
}
