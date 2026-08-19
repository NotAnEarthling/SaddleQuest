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
import { useT } from "../i18n";
import ThemeToggle from "./ThemeToggle";

interface NavItem {
  to: string;
  key: string; // i18n-Schlüssel unter nav.*
}

// Reihenfolge wie in der Sidebar der Entwuerfe. „Analyse" fuehrt auf die
// Progression — das ist der Screen, der die Formkurve traegt.
const NAV: NavItem[] = [
  { to: "/map", key: "map" },
  { to: "/dashboard", key: "dashboard" },
  { to: "/quests", key: "quests" },
  { to: "/kampagne", key: "campaign" },
  { to: "/entdecken", key: "explore" },
  { to: "/abzeichen", key: "badges" },
  { to: "/progression", key: "analysis" },
  { to: "/aufzeichnen", key: "record" },
  { to: "/rides", key: "rides" },
  { to: "/profil", key: "profile" },
  { to: "/einstellungen", key: "settings" },
];

export default function AppShell() {
  const user = useCurrentUser();
  const { logout } = useAuth();
  const { status } = useDash();
  const location = useLocation();
  const t = useT();
  const [navOpen, setNavOpen] = useState(false);

  // Nach jedem Seitenwechsel das Overlay schliessen — sonst verdeckt es die
  // Seite, auf die man gerade gesprungen ist.
  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname]);

  const onboardingDone = isOnboardingDone(status);
  // Solange der Status laedt (null), nicht vorschnell aufsperren.
  const locked = onboardingDone !== true;
  // Schon waehrend der Aufnahmepruefung erreichbar (§7): der Spiegel und die
  // Einstellungen (u. a. fuer den E-Bike-Schalter VOR der ersten Fahrt). Muss
  // mit den ungesperrten Routen in App.tsx uebereinstimmen.
  const OFFEN_IM_ONBOARDING = new Set([
    "/map",
    "/quests",
    "/dashboard",
    "/einstellungen",
    "/aufzeichnen",
    "/rides",
  ]);

  // Das separate „Aufzeichnen" ist nach dem Onboarding redundant: Die Home-Karte
  // nimmt Fahrten direkt auf. WÄHREND der Aufnahmeprüfung ist die Karte aber noch
  // gesperrt — dann bleibt es der einzige Aufnahme-Weg, also nur dort zeigen.
  const visibleNav = NAV.filter((item) => item.key !== "record" || locked);

  const links = (
    <>
      {locked && (
        <NavLink
          to="/onboarding"
          className={({ isActive }) => `sq-nav-pill${isActive ? " active" : ""}`}
        >
          {t("nav.onboarding")}
        </NavLink>
      )}
      {visibleNav.map((item) =>
        locked && !OFFEN_IM_ONBOARDING.has(item.to) ? (
          <span key={item.to} className="sq-nav-pill locked" aria-disabled="true">
            🔒 {t(`nav.${item.key}`)}
          </span>
        ) : (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `sq-nav-pill${isActive ? " active" : ""}`}
          >
            {t(`nav.${item.key}`)}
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
            <span className="sq-brand-tag">cyber cycling</span>
          </span>
          <nav className="sq-nav">{links}</nav>
          <div className="sq-sidebar-foot">
            {locked && <span>{t("nav.lockedHint")}</span>}
            <button type="button" className="btn btn-ghost" onClick={() => void logout()}>
              {t("nav.logout")}
            </button>
            {/* Impressum muss von jeder Seite aus erreichbar sein. */}
            <NavLink to="/impressum" style={{ fontSize: 13 }}>
              {t("nav.imprint")}
            </NavLink>
          </div>
        </aside>

        <div className="sq-content">
          {/* Handy: Kopfleiste mit Hamburger. Am Desktop per CSS ausgeblendet. */}
          <div className="sq-topbar">
            <button
              type="button"
              className="sq-hamburger"
              aria-label={t("nav.menu")}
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
                  {t("nav.logout")}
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
