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

import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { isOnboardingDone, useDash } from "../hooks/useDash";
import { useT } from "../i18n";
import ThemeToggle from "./ThemeToggle";
import { useTutorial } from "./Tutorial";
import UpdateBanner from "./UpdateBanner";
import VerifyEmailBanner from "./VerifyEmailBanner";
import WeightCheckinBanner from "./WeightCheckinBanner";

export interface NavItem {
  to: string;
  key: string; // i18n-Schlüssel unter nav.*
}

// Reihenfolge wie in der Sidebar der Entwuerfe. „Analyse" fuehrt auf die
// Progression — das ist der Screen, der die Formkurve traegt.
//
// Spiegel, Quests und Kampagne stehen BEWUSST nicht mehr im Menü: Die Karte ist
// das Zuhause, von dort erreicht man den Spiegel (Avatar) und die Quests
// (Quests-Knopf), die Kampagne wiederum aus den Quests. Diese drei Seiten tragen
// darum ein Schließen-X statt des Menüs (CLOSE_ROUTES).
export const NAV: NavItem[] = [
  { to: "/map", key: "map" },
  { to: "/erkundung", key: "explore" },
  { to: "/abzeichen", key: "badges" },
  { to: "/progression", key: "analysis" },
  { to: "/rides", key: "rides" },
  { to: "/freunde", key: "friends" },
  { to: "/ausfahrten", key: "plannedRides" },
  { to: "/profil", key: "profile" },
  { to: "/einstellungen", key: "settings" },
];

// Seiten, die statt des Menüs ein Schließen-X zeigen, samt Ziel des X: Spiegel und
// Quests schließen zur Karte (Zuhause), die Kampagne zurück zu den Quests, aus
// denen man sie geöffnet hat.
const CLOSE_ROUTES: Record<string, string> = {
  "/dashboard": "/map",
  "/quests": "/map",
  "/kampagne": "/quests",
};

export default function AppShell() {
  const user = useCurrentUser();
  const { logout } = useAuth();
  const { status } = useDash();
  const location = useLocation();
  const navigate = useNavigate();
  const t = useT();
  const { pinnedNavKey } = useTutorial();
  const [navOpen, setNavOpen] = useState(false);
  // Waehrend das Tutorial ein Ziel im Menue verlangt, darf es sich NICHT ueber
  // den Hamburger selbst wieder zuklappen lassen (Nutzerwunsch, 24.09.2026) —
  // nur das echte Antippen des verlangten Nav-Eintrags (→ Routenwechsel, siehe
  // Effekt unten) schliesst es dann noch.
  const navPinnedOpen = pinnedNavKey !== null;
  // Auf diesen Seiten zeigt die Kopfleiste ein Schließen-X (Ziel s. CLOSE_ROUTES)
  // statt des Menüs.
  const closeTo = CLOSE_ROUTES[location.pathname];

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
  const OFFEN_IM_ONBOARDING = new Set(["/map", "/quests", "/dashboard", "/einstellungen", "/rides"]);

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
      {NAV.map((item) =>
        locked && !OFFEN_IM_ONBOARDING.has(item.to) ? (
          <span
            key={item.to}
            className="sq-nav-pill locked"
            aria-disabled="true"
            data-tutorial={`tut-nav-${item.key}`}
          >
            🔒 {t(`nav.${item.key}`)}
          </span>
        ) : (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => `sq-nav-pill${isActive ? " active" : ""}`}
            data-tutorial={`tut-nav-${item.key}`}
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
            {/* Rechtstexte müssen von jeder Seite aus erreichbar sein. */}
            <div className="sq-legal-links">
              <NavLink to="/impressum">{t("nav.imprint")}</NavLink>
              <NavLink to="/datenschutz">{t("nav.privacy")}</NavLink>
              <NavLink to="/nutzungsbedingungen">{t("nav.terms")}</NavLink>
            </div>
          </div>
        </aside>

        <div className="sq-content">
          {/* Handy: Kopfleiste mit Hamburger. Am Desktop per CSS ausgeblendet.
              Auf Spiegel/Quests/Kampagne stattdessen ein Schließen-X (closeTo). */}
          <div className="sq-topbar">
            {closeTo ? (
              <button
                type="button"
                className="sq-hamburger"
                aria-label={t("nav.close")}
                onClick={() => navigate(closeTo)}
                data-tutorial="tut-close"
              >
                ✕
              </button>
            ) : (
              <button
                type="button"
                className="sq-hamburger"
                aria-label={t("nav.menu")}
                aria-expanded={navOpen}
                onClick={() => setNavOpen((open) => (navPinnedOpen ? true : !open))}
                data-tutorial="tut-menu"
              >
                {navOpen ? "✕" : "☰"}
              </button>
            )}
            <span className="sq-topbar-brand">🚴 Saddlequest</span>
            {!closeTo && navOpen && (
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

          {/* Nur in der nativen App sichtbar: Hinweis auf eine neuere Version. */}
          <UpdateBanner />
          {/* Sanfte Erinnerung, die E-Mail zu bestätigen (§17) — kein Gate. */}
          <VerifyEmailBanner />
          {/* Sanfte Erinnerung ans Gewicht (§16/§4) — kein Gate, überspringbar. */}
          <WeightCheckinBanner />

          <main className="sq-main">
            {/* Seiten werden einzeln nachgeladen (App.tsx, React.lazy): Nur der
                Inhalt zeigt kurz „Lade…", Kopf und Menü bleiben stehen. */}
            <Suspense fallback={<p className="tagline">Lade…</p>}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>
    </div>
  );
}
