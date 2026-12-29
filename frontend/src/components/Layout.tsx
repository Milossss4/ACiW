import React from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  ClipboardList,
  Dumbbell,
  Flame,
  LogIn,
  LogOut,
  Ruler,
  User,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";

const navItems = [
  { to: "/", label: "Wall", icon: Flame },
  { to: "/plans", label: "Plany", icon: ClipboardList },
  { to: "/workout", label: "Trening", icon: Dumbbell },
  { to: "/metrics", label: "Pomiary", icon: Ruler },
  { to: "/profile", label: "Profil", icon: User },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { authenticated, username, login, register, logout } = useAuth();

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-6">
            <NavLink to="/" className="flex items-center gap-2 text-lg font-bold text-emerald-400">
              <Activity className="h-6 w-6" />
              <span>IronCircle</span>
            </NavLink>
            <nav className="hidden items-center gap-1 md:flex">
              {navItems.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  className={({ isActive }) =>
                    `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                      isActive
                        ? "bg-emerald-500/15 text-emerald-400"
                        : "text-slate-300 hover:bg-slate-900 hover:text-white"
                    }`
                  }
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {authenticated ? (
              <>
                <span className="hidden text-sm text-slate-400 sm:inline">@{username}</span>
                <button
                  onClick={logout}
                  className="flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
                >
                  <LogOut className="h-4 w-4" />
                  Wyloguj
                </button>
              </>
            ) : (
              <>
                <button
                  onClick={login}
                  className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-1.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
                >
                  <LogIn className="h-4 w-4" />
                  Zaloguj
                </button>
                <button
                  onClick={register}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
                >
                  Rejestracja
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
};
