import { useEffect, useState } from "react";
import { ChevronDown, LogOut, Menu, UserRound } from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { ApiStatus } from "@/app/ApiStatus";
import { Logo } from "@/app/Logo";
import { PageErrorBoundary } from "@/app/PageErrorBoundary";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import type { User } from "@/features/accounts/api";
import { useAuth } from "@/features/accounts/AuthProvider";
import { describeError } from "@/features/accounts/errorMessages";
import { NotificationBell } from "@/features/notifications/NotificationBell";
import { cn } from "@/lib/utils";
import { useToast } from "@/shared/ui/toaster";

export const MAIN_NAV = [
  { to: "/", label: "Home", end: true },
  { to: "/garages", label: "Garages", end: false },
  { to: "/community", label: "Community", end: false },
  { to: "/requests", label: "My Requests", end: false },
] as const;

type NavItem = { to: string; label: string; end: boolean };

/**
 * The main navigation for the current visitor. Garage staff and admins get
 * their own workspace instead of "My Requests" (a convenience: the API
 * checks every role on its own).
 */
export function useMainNav(): readonly NavItem[] {
  const { state } = useAuth();
  const role = state.status === "authenticated" ? state.user.role : null;
  return MAIN_NAV.map((item): NavItem => {
    if (item.to !== "/requests") return item;
    if (role === "GARAGE_STAFF") return { to: "/garage", label: "Garage workspace", end: false };
    if (role === "ADMIN") return { to: "/admin", label: "Admin", end: false };
    return item;
  });
}

/** Informational sections of the home page, linked from the footer. */
export const ABOUT_LINKS = [
  { to: "/#why", label: "Why Mufta.az" },
  { to: "/#how-it-works", label: "How it works" },
  { to: "/#compare", label: "Compare quotes" },
  { to: "/#garages", label: "For garages" },
] as const;

/** Header, navigation and footer around every page. */
export function AppShell() {
  useScrollOnNavigate();
  const { pathname } = useLocation();

  return (
    // Copy is English until i18n is approved; without lang="en" the document's
    // lang="az" makes CSS uppercase render "i" as the Azerbaijani dotted "İ".
    <div lang="en" className="flex min-h-screen flex-col bg-white text-slate-900">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-white px-3 py-2 text-sm font-medium text-slate-900 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" className="flex flex-1 flex-col">
        <PageErrorBoundary key={pathname}>
          <Outlet />
        </PageErrorBoundary>
      </main>
      <SiteFooter />
    </div>
  );
}

/** New pages start at the top; "/#section" links scroll to that section. */
function useScrollOnNavigate() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    if (hash) {
      document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView();
      return;
    }
    window.scrollTo({ top: 0 });
  }, [pathname, hash]);
}

function navLinkClass({ isActive }: { isActive: boolean }) {
  return cn(
    "rounded-md px-3 py-2 text-sm font-medium transition-colors",
    isActive ? "bg-white/10 text-white" : "text-slate-300 hover:text-white",
  );
}

function SiteHeader() {
  const nav = useMainNav();
  const { state } = useAuth();
  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-navy-950/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5">
        <Logo inverted />
        <nav aria-label="Main" className="hidden md:block">
          <ul className="flex items-center gap-1">
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={item.end} className={navLinkClass}>
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex items-center gap-2">
          {state.status === "authenticated" ? <NotificationBell /> : null}
          <div className="hidden md:block">
            <AccountControls />
          </div>
          <MobileMenu />
        </div>
      </div>
    </header>
  );
}

/** Log in / Sign up for visitors; the "My account" menu for logged-in users. */
function AccountControls() {
  const { state } = useAuth();

  if (state.status === "loading") return <div className="w-32" aria-hidden="true" />;
  if (state.status === "authenticated") return <AccountMenu user={state.user} />;
  return (
    <div className="flex items-center gap-2">
      <Button asChild variant="ghost" size="lg" className="text-slate-200 hover:bg-white/10 hover:text-white">
        <Link to="/login">Log in</Link>
      </Button>
      <Button asChild size="lg" className="bg-sky-400 px-3.5 text-navy-950 hover:bg-sky-300">
        <Link to="/register">Sign up</Link>
      </Button>
    </div>
  );
}

function useLogout() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  return async () => {
    try {
      await logout(() => void navigate("/", { replace: true }));
      toast({ title: "You have logged out." });
    } catch (error) {
      toast({ title: "Could not log out", description: describeError(error).text, tone: "error" });
    }
  };
}

function AccountMenu({ user }: { user: User }) {
  const handleLogout = useLogout();
  const { pathname } = useLocation();
  const active = pathname.startsWith("/account");

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="lg"
          className={cn(
            "text-slate-200 hover:bg-white/10 hover:text-white",
            active && "bg-white/10 text-white",
          )}
        >
          <UserRound data-icon="inline-start" aria-hidden="true" />
          My Account
          <ChevronDown data-icon="inline-end" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="font-normal">
          <p className="truncate font-semibold text-slate-900">{user.full_name}</p>
          <p className="truncate text-xs text-slate-500">{user.email}</p>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/account">Account details</Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/requests">My requests</Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/messages">Messages</Link>
        </DropdownMenuItem>
        {user.role === "CUSTOMER" ? (
          <DropdownMenuItem asChild>
            <Link to="/cars">My cars</Link>
          </DropdownMenuItem>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void handleLogout()}>
          <LogOut aria-hidden="true" />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function MobileMenu() {
  const { state } = useAuth();
  const nav = useMainNav();
  const handleLogout = useLogout();
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);

  const mobileLink = ({ isActive }: { isActive: boolean }) =>
    cn(
      "block rounded-lg px-3 py-2.5 text-base font-medium",
      isActive ? "bg-sky-50 text-sky-800" : "text-slate-700 hover:bg-slate-50",
    );

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button
          variant="ghost"
          size="icon-lg"
          aria-label="Open menu"
          className="text-slate-200 hover:bg-white/10 hover:text-white md:hidden"
        >
          <Menu aria-hidden="true" />
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="w-72" lang="en">
        <SheetHeader>
          <SheetTitle>Menu</SheetTitle>
          <SheetDescription className="sr-only">Site navigation</SheetDescription>
        </SheetHeader>
        <nav aria-label="Mobile" className="px-4">
          <ul className="grid gap-1">
            {nav.map((item) => (
              <li key={item.to}>
                {/* Closed by onClick: SheetClose's asChild would flatten NavLink's
                    function className into a string and lose the active style. */}
                <NavLink to={item.to} end={item.end} className={mobileLink} onClick={close}>
                  {item.label}
                </NavLink>
              </li>
            ))}
            {state.status === "authenticated" && state.user.role === "CUSTOMER" ? (
              <li>
                <NavLink to="/cars" className={mobileLink} onClick={close}>
                  My cars
                </NavLink>
              </li>
            ) : null}
            {state.status === "authenticated" ? (
              <li>
                <NavLink to="/messages" className={mobileLink} onClick={close}>
                  Messages
                </NavLink>
              </li>
            ) : null}
            {state.status === "authenticated" ? (
              <li>
                <NavLink to="/account" className={mobileLink} onClick={close}>
                  My Account
                </NavLink>
              </li>
            ) : null}
          </ul>
        </nav>
        <div className="mt-auto grid gap-2 border-t border-slate-200 p-4">
          {state.status === "authenticated" ? (
            <>
              <p className="truncate text-sm text-slate-500">Logged in as {state.user.full_name}</p>
              <Button
                variant="outline"
                size="lg"
                onClick={() => {
                  setOpen(false);
                  void handleLogout();
                }}
              >
                <LogOut data-icon="inline-start" aria-hidden="true" />
                Log out
              </Button>
            </>
          ) : (
            <>
              <SheetClose asChild>
                <Button asChild size="lg">
                  <Link to="/register">Sign up</Link>
                </Button>
              </SheetClose>
              <SheetClose asChild>
                <Button asChild variant="outline" size="lg">
                  <Link to="/login">Log in</Link>
                </Button>
              </SheetClose>
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}

function SiteFooter() {
  const nav = useMainNav();
  return (
    <footer className="border-t border-white/10 bg-navy-950 text-slate-400">
      <div className="mx-auto grid max-w-6xl gap-8 px-5 py-12 sm:grid-cols-2 md:grid-cols-[1.5fr_1fr_1fr]">
        <div>
          <Logo inverted />
          <p className="mt-3 max-w-xs text-sm">
            Find garages, compare itemized repair quotes and follow your repair, in Azerbaijan.
          </p>
        </div>
        <FooterLinks
          title="Explore"
          links={nav.filter((item) => item.to !== "/")}
        />
        <FooterLinks title="About Mufta.az" links={ABOUT_LINKS} />
      </div>
      <div className="border-t border-white/10">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-5 text-sm sm:flex-row sm:items-center sm:justify-between">
          <p>© {new Date().getFullYear()} Mufta.az</p>
          <ApiStatus />
        </div>
      </div>
    </footer>
  );
}

function FooterLinks({
  title,
  links,
}: {
  title: string;
  links: readonly { to: string; label: string }[];
}) {
  return (
    <nav aria-label={title}>
      <p className="text-sm font-semibold text-white">{title}</p>
      <ul className="mt-3 grid gap-2 text-sm">
        {links.map((link) => (
          <li key={link.to}>
            <Link to={link.to} className="rounded-sm transition-colors hover:text-white">
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
