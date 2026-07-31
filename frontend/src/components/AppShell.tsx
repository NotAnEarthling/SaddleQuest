// Die Schale um alle angemeldeten Seiten: Sidebar am Desktop, Hamburger-Overlay
// am Handy.
//
// Die Entwuerfe zeigen beides nebeneinander („Web-Ansicht" / „Handy-Ansicht"),
// weil eine Design-Datei nicht responsive sein kann. Hier ist es EINE Ansicht:
// unterhalb von 900 px klappt die Sidebar zum Overlay (Umschaltung in
// styles.css, nicht per JS — sonst haette man zwei Wahrheiten).
//
// Waehrend der Aufnahmepruefung (§7) ist die Navigation gesperrt: sichtbar mit
// Schloss, aber nicht anklickbar. Der Nutzer soll sehen, was ihn erwartet,
// ohne in leere Screens zu laufen, deren Zahlen es noch nicht gibt.

import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { isOnboardingDone, useDash } from "../hooks/useDash";
import ThemeToggle from "./ThemeToggle";

interface NavItem {
  to: string;
  label: string;
}

// Reihenfolge wie in der Sidebar der Entwuerfe. „Analyse" fuehrt auf die
// Progression — das ist der Screen, der die Formkurve traegt.
const NAV: NavItem[] = [
  { to: "/dashboard", label: "Spiegel" },
  { to: "/quests", label: "Quests" },
  { to: "/kampagne", label: "Kampagne" },
  { to: "/entdecken", label: "Entdecken" },
  { to: "/abzeichen", label: "Abzeichen" },
  { to: "/progression", label: "Analyse" },
  { to: "/aufzeichnen", label: "Aufzeichnen" },
  { to: "/rides", label: "Fahrten" },
  { to: "/profil", label: "Profil" },
  { to: "/einstellungen", label: "Einstellungen" },
];

export default function AppShell() {
  const user = useCurrentUser();
  const { logout } = useAuth();
  const { status } = useDash();
  const location = useLocation();
  const [navOpen, setNavOpen] = useState(false);

  // Nach jedem Seitenwechsel das Overlay schliessen — sonst verdeckt es die
  // Seite, auf die man gerade gesprungen ist.
  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname]);

  const onboardingDone = isOnboardingDone(status);
  // Solange der Status laedt (null), nicht vorschnell aufsperren.
  const locked = onboardingDone !== true;

  const links = (
    <>
      {locked && (
        <NavLink
          to="/onboarding"
          className={({ isActive }) => `sq-nav-pill${isActive ? " active" : ""}`}
        >
          Aufnahmeprüfung
        </NavLink>
      )}
      {NAV.map((item) =>
        locked ? (
          <span key={item.to} className="sq-nav-pill locked" aria-disabled="true">
            🔒 {item.label}
          </span>
        ) : (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `sq-nav-pill${isActive ? " active" : ""}`}
          >
            {item.label}
          </NavLink>
        ),
      )}
    </>
  );

  return (
    <div className="sq-shell">
      <div className="sq-shell-inner">
        <aside className="sq-sidebar">
          <span className="sq-brand">
            <span aria-hidden>🚴</span> Saddlequest
          </span>
          <nav className="sq-nav">{links}</nav>
          <div className="sq-sidebar-foot">
            {locked && <span>Nach der Prüfung schaltet sich dein ganzer Sattelhof frei.</span>}
            <button type="button" className="btn btn-ghost" onClick={() => void logout()}>
              Abmelden
            </button>
            {/* Impressum muss von jeder Seite aus erreichbar sein. */}
            <NavLink to="/impressum" style={{ fontSize: 13 }}>
              Impressum &amp; Datenschutz
            </NavLink>
          </div>
        </aside>

        <div className="sq-content">
          {/* Handy: Kopfleiste mit Hamburger. Am Desktop per CSS ausgeblendet. */}
          <div className="sq-topbar">
            <button
              type="button"
              className="sq-hamburger"
              aria-label="Menü"
              aria-expanded={navOpen}
              onClick={() => setNavOpen((open) => !open)}
            >
              {navOpen ? "✕" : "☰"}
            </button>
            <span className="sq-topbar-brand">🚴 Saddlequest</span>
            {navOpen && (
              <nav className="sq-navdrop" style={{ display: "flex" }}>
                {links}
                <button type="button" className="sq-nav-pill" onClick={() => void logout()}>
                  Abmelden
                </button>
              </nav>
            )}
          </div>

          {/* Desktop: Avatar + Theme-Schalter ueber dem Inhalt. */}
          <div className="sq-content-head">
            <ThemeToggle />
            <span className="sq-avatar" title={user.name}>
              {user.name.slice(0, 1).toUpperCase()}
            </span>
          </div>

          <main className="sq-main">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}
