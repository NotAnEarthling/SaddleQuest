// Saddlequest als Website: nur Router, Guards und die Layout-Schale.
//
// Alles Inhaltliche liegt in pages/, alles Geteilte in components/ und hooks/.
// Diese Datei soll auf einen Blick beantworten, welche Adresse was zeigt und
// wer sie sehen darf — mehr nicht.
//
// Drei Zustaende, drei Guards:
//   PublicOnly        — nur fuer Nichtangemeldete (die Landingpage)
//   RequireAuth       — angemeldet? sonst zurueck auf /
//   RequireOnboarding — Aufnahmepruefung durch? sonst nach /onboarding (§7)
//
// Wichtig ist die Reihenfolge der Faelle: `user === undefined` heisst „/auth/me
// laeuft noch". Wuerde man das mit „nicht angemeldet" zusammenwerfen, saehe
// jeder eingeloggte Nutzer beim Laden kurz die Landingpage aufblitzen.

import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell";
import { TutorialProvider } from "./components/Tutorial";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { DashProvider, isOnboardingDone, useDash } from "./hooks/useDash";
import { ThemeProvider } from "./hooks/useTheme";
import { I18nProvider } from "./i18n";
import { UnitsProvider } from "./units";

// Bundle-Splitting (18.11.2026): Jede Seite ist ein eigener Chunk und wird erst
// geladen, wenn man sie öffnet. Vorher holte schon die Landingpage den Code
// ALLER Seiten — inklusive three.js (3D-Figur) und MapLibre (Karte), zusammen
// ~3 MB. Login, Rechtstexte & Co. brauchen davon nichts.
// Ladeanzeige: <Suspense> hier um alle Routen (für Seiten außerhalb der
// AppShell) und in AppShell um den <Outlet>, damit Kopf und Menü beim
// Seitenwechsel stehen bleiben. Veraltete Chunks nach einem Deploy fängt
// main.tsx ab (vite:preloadError → einmal neu laden).
const Abzeichen = lazy(() => import("./pages/Abzeichen"));
const Ausfahrten = lazy(() => import("./pages/Ausfahrten"));
const CharacterEditor = lazy(() => import("./pages/CharacterEditor"));
const ConsentRequired = lazy(() => import("./pages/ConsentRequired"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Door = lazy(() => import("./pages/Door"));
const Einstellungen = lazy(() => import("./pages/Einstellungen"));
const EmailBestaetigen = lazy(() => import("./pages/EmailBestaetigen"));
const Erkundung = lazy(() => import("./pages/Erkundung"));
const Freunde = lazy(() => import("./pages/Freunde"));
const FreundProfil = lazy(() => import("./pages/FreundProfil"));
const Kampagne = lazy(() => import("./pages/Kampagne"));
const Landing = lazy(() => import("./pages/Landing"));
const MapHome = lazy(() => import("./pages/MapHome"));
const Onboarding = lazy(() => import("./pages/Onboarding"));
const PasswortZuruecksetzen = lazy(() => import("./pages/PasswortZuruecksetzen"));
const Profil = lazy(() => import("./pages/Profil"));
const Progression = lazy(() => import("./pages/Progression"));
const Quests = lazy(() => import("./pages/Quests"));
const Rechtliches = lazy(() => import("./pages/Rechtliches"));
const RideAnalysis = lazy(() => import("./pages/RideAnalysis"));
const Rides = lazy(() => import("./pages/Rides"));
const Rueckblick = lazy(() => import("./pages/Rueckblick"));
const Shop = lazy(() => import("./pages/Shop"));
const VerifyRequired = lazy(() => import("./pages/VerifyRequired"));
const Werkstatt = lazy(() => import("./pages/Werkstatt"));

export default function App() {
  return (
    <I18nProvider>
      <UnitsProvider>
      <ThemeProvider>
        <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<Splash />}>
          <Routes>
            <Route element={<PublicOnly />}>
              <Route path="/" element={<Landing />} />
            </Route>

            {/* Impressum, Datenschutz und Nutzungsbedingungen muessen ohne Anmeldung erreichbar
                sein — darum ausserhalb beider Guards, nicht unter PublicOnly
                (Angemeldete sollen ebenfalls hinkommen). */}
            <Route path="/impressum" element={<Rechtliches kind="imprint" />} />
            <Route path="/datenschutz" element={<Rechtliches kind="privacy" />} />
            <Route path="/nutzungsbedingungen" element={<Rechtliches kind="terms" />} />

            {/* Ziele der Mail-Links (§17): kommen oft in einem frischen Tab
                ohne Session-Cookie an, darum ebenfalls ausserhalb beider
                Guards statt unter PublicOnly. */}
            <Route path="/email-bestaetigen" element={<EmailBestaetigen />} />
            <Route path="/passwort-zuruecksetzen" element={<PasswortZuruecksetzen />} />

            <Route element={<RequireAuth />}>
              <Route path="/onboarding" element={<Onboarding />} />

              {/* Schon WÄHREND der Aufnahmeprüfung offen (§7): der Spiegel (der
                  Held wächst ja ab Fahrt 1), die Einstellungen (u. a. der E-Bike-
                  Schalter VOR der ersten Fahrt) UND die eigenen Fahrten — die
                  Prüfung besteht man ja gerade durch Fahren, also muss man
                  aufzeichnen (auf der Karte) UND sehen können, was gezählt hat.
                  Die Karte IST das Zuhause — immer erreichbar, auch während der
                  Prüfung. Sie zeigt dann Charakter + Aufnahme, aber noch keine
                  POIs (die schaltet die bestandene Prüfung frei). Die Prüfung
                  selbst erreicht man über die Quests. */}
              <Route path="/map" element={<MapHome />} />
              <Route path="/quests" element={<Quests />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/einstellungen" element={<Einstellungen />} />
              <Route path="/rides" element={<Rides />} />
              <Route path="/rides/:id" element={<RideAnalysis />} />
              {/* Werkstatt je Rad (Konzept 06.12.2026): schon vor der Aufnahme-
                  prüfung offen — das Rad pflegt man ab dem ersten Kilometer. Die
                  Wartungs-Quests auf der Quest-Seite kommen erst danach. */}
              <Route path="/werkstatt/:bikeId" element={<Werkstatt />} />
              {/* EIN mobiler Editor für Identität + Ausrüstung (05.10.2026). Schon während
                  der Prüfung offen: Neue gestalten ihre Figur direkt nach der Registrierung
                  im Assistenten (06.10.2026). Die frühere Umkleide-Adresse führt hierher. */}
              <Route path="/charakter" element={<CharacterEditor />} />
              <Route path="/umkleide" element={<Navigate to="/charakter" replace />} />

              {/* Interne Verwaltung — bewusst NICHT im Menü verlinkt und nicht
                  unter /admin. Angemeldet erreichbar, ohne Onboarding-Zwang; die
                  Seite selbst leitet Nicht-Admins weg, und der Server prüft die
                  Berechtigung bei jedem /door-Aufruf (require_admin). */}
              <Route path="/door" element={<Door />} />

              <Route element={<RequireOnboarding />}>
                <Route path="/erkundung" element={<Erkundung />} />
                <Route path="/freunde" element={<Freunde />} />
                <Route path="/freunde/:id" element={<FreundProfil />} />
                <Route path="/ausfahrten" element={<Ausfahrten />} />
                <Route path="/kampagne" element={<Kampagne />} />
                <Route path="/abzeichen" element={<Abzeichen />} />
                <Route path="/progression" element={<Progression />} />
                <Route path="/rueckblick" element={<Rueckblick />} />
                <Route path="/profil" element={<Profil />} />
                <Route path="/shop" element={<Shop />} />
              </Route>
            </Route>

            {/* Unbekannte Adresse: nach vorn. Der PublicOnly-Guard schickt
                Angemeldete von dort direkt weiter auf den Spiegel. */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </Suspense>
        </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
      </UnitsProvider>
    </I18nProvider>
  );
}

function PublicOnly() {
  const { user } = useAuth();
  if (user === undefined) return <Splash />;
  if (user) return <Navigate to="/map" replace />;
  return <Outlet />;
}

function RequireAuth() {
  const { user } = useAuth();
  if (user === undefined) return <Splash />;
  if (user === null) return <Navigate to="/" replace />;
  // Pflicht-Verifizierung (§17): VOR DashProvider/AppShell abfangen, sonst
  // würden deren Unterrouten sofort gegen die geschützten /me/*-Endpunkte
  // laufen und 403 kassieren. `verification_required`, nicht `email_verified`
  // allein — ein ausgenommenes Bestandskonto bleibt auch kurz unbestätigt
  // (z. B. nach E-Mail-Wechsel) nutzbar.
  if (user.verification_required) return <VerifyRequired />;
  // Zustimmung zu den Rechtstexten (inkl. Gesundheitsdaten-Einwilligung) fehlt
  // oder gilt einer alten Fassung → einmal nachholen, bevor die App lädt.
  if (user.consent_required) return <ConsentRequired />;
  // Erst hier die gemeinsamen Daten laden: vorher gibt es keinen Nutzer, zu
  // dem sie gehoeren koennten. AppShell rendert den Outlet der Unterrouten.
  return (
    <DashProvider>
      {/* Ausserhalb von AppShell, damit AppShell selbst useTutorial() lesen kann
          (fuers Offenhalten des Hamburger-Menues waehrend einer Nav-Etappe) —
          ein Component kann den Context nicht konsumieren, den es im selben
          Render selbst erzeugt. */}
      <TutorialProvider>
        <AppShell />
      </TutorialProvider>
    </DashProvider>
  );
}

function RequireOnboarding() {
  const { status, loading } = useDash();
  // Solange der Status fehlt, nichts entscheiden — sonst wuerde ein langsamer
  // Server jeden Nutzer einmal durchs Onboarding schicken.
  if (loading || status === null) return <p>Lade…</p>;
  if (!isOnboardingDone(status)) return <Navigate to="/onboarding" replace />;
  return <Outlet />;
}

function Splash() {
  return (
    <main className="onboarding">
      <h1>🚴 Saddlequest</h1>
      <p className="tagline">Lade…</p>
    </main>
  );
}
