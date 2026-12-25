package net.saddlequest.app;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;

/**
 * Health Connect verlangt eine Seite, die erklärt, wozu die App Puls und Leistung liest
 * (Knopf „Datenschutzerklärung“ im Berechtigungsdialog). Wir öffnen die Datenschutz-
 * erklärung auf saddlequest.de und schließen uns sofort wieder.
 */
public class HealthRationaleActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://saddlequest.de/datenschutz"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception ignored) {
            // kein Browser: nichts zu zeigen
        }
        finish();
    }
}
