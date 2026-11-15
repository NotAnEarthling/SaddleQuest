// „Melden"-Link für Inhalte anderer Nutzer (Digital Services Act Art. 16):
// öffnet eine vorbefüllte E-Mail an die Kontaktadresse. Der Text fragt genau die
// Angaben ab, die eine Meldung braucht (wo, warum, wer meldet, Richtigkeit) —
// siehe Nutzungsbedingungen §7. Bewusst ohne eigenes Backend: für die
// Nutzerzahlen genügt das Postfach, und es entsteht keine weitere Datensammlung.

import { useT } from "../i18n";
import { reportMailto } from "../legal/meta";

export default function ReportLink({ what }: { what: string }) {
  const t = useT();
  const href = reportMailto(
    t("report.subject", { what }),
    t("report.body", { what, url: window.location.href }),
  );
  return (
    <a className="sq-report-link" href={href} title={t("report.title")}>
      ⚑ {t("report.link")}
    </a>
  );
}
