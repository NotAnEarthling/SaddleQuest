package net.saddlequest.app;

import android.Manifest;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.webkit.CookieManager;

import androidx.activity.result.ActivityResultLauncher;
import androidx.annotation.NonNull;
import androidx.core.app.ActivityCompat;
import androidx.health.connect.client.PermissionController;

import com.getcapacitor.BridgeActivity;

import net.saddlequest.app.ride.HealthData;
import net.saddlequest.app.ride.PendingRides;
import net.saddlequest.app.ride.RideDetection;
import net.saddlequest.app.ride.RideInbox;
import net.saddlequest.app.ride.RideNotifications;
import net.saddlequest.app.ride.RideRecorderService;
import net.saddlequest.app.ride.RideUploader;
import net.saddlequest.app.widget.BaseWidgetProvider;
import net.saddlequest.app.workshop.WorkshopReminders;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * Wird von mobile/scripts/patch-android.sh über die von Capacitor erzeugte MainActivity
 * kopiert.
 *
 * - Verlässt man die App (z. B. nach dem Anmelden oder einer Fahrt): Cookies sichern und
 *   beide Widgets sofort neu laden.
 * - Automatische Fahrterkennung (wie die iOS-App, App.swift): einmal fragen, ob man sie
 *   will, dann die Berechtigungen der Reihe nach holen. Beim Öffnen „Fahrt erkannt –
 *   speichern?“ für wartende Fahrten zeigen und Freigegebenes nachträglich hochladen.
 */
public class MainActivity extends BridgeActivity {
    private static final int REQ_BASE = 7101;
    private static final int REQ_BACKGROUND = 7102;
    private static final int REQ_NOTIFY = 7103;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private AlertDialog dialog;
    /** Während Android nach Berechtigungen fragt, keine eigenen Dialoge. */
    private boolean askingPermissions;
    private boolean baseRetried;
    /** Health Connect: Lesezugriff auf Puls/Leistung (wie Apple Health auf iOS). */
    private ActivityResultLauncher<Set<String>> healthPermissions;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            healthPermissions = registerForActivityResult(
                    PermissionController.createRequestPermissionResultContract(HealthData.PROVIDER), granted -> { });
        } catch (Throwable t) {
            healthPermissions = null; // Health Connect fehlt: ohne Puls weiter
        }
    }

    @Override
    public void onResume() {
        super.onResume();
        RideDetection.sync(this);
        // App wurde beendet, während eine Fahrt lief? Fortsetzen oder abschließen.
        RideRecorderService.restoreOpenRide(this, true);
        // Ist eine laufende Aufzeichnung längst vorbei? (wie iOS checkEndNow)
        if (RideRecorderService.isRunning()) {
            startService(new Intent(this, RideRecorderService.class).setAction(RideRecorderService.ACTION_CHECK));
        }
        final String cookie = RideUploader.sessionCookie();
        if (cookie != null) {
            new Thread(() -> RideInbox.retryApproved(getApplicationContext(), cookie), "sq-ride-retry").start();
        }
        // Auf die Aufzeichnungs-Mitteilung getippt: „Fahrt läuft“ zeigen (wie iOS PR 187).
        Intent start = getIntent();
        // Auf eine Werkstatt-Erinnerung getippt: gleich in die Werkstatt des Rads.
        String path = start != null ? start.getStringExtra(WorkshopReminders.EXTRA_PATH) : null;
        if (path != null && path.startsWith("/") && getBridge() != null) {
            start.removeExtra(WorkshopReminders.EXTRA_PATH);
            final String url = net.saddlequest.app.widget.WidgetData.ORIGIN + path;
            handler.post(() -> getBridge().getWebView().loadUrl(url));
        }
        if (start != null && start.getBooleanExtra(RideNotifications.EXTRA_RIDE_DIALOG, false)) {
            start.removeExtra(RideNotifications.EXTRA_RIDE_DIALOG);
            handler.postDelayed(this::showRideRunning, 400);
            return;
        }
        // Kurz warten, bis die Seite steht, dann erst fragen.
        handler.postDelayed(this::maybeAsk, 1200);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
    }

    /** Dialog „Fahrt läuft“: Beenden / Pausieren (bzw. Weiterfahren) / Weiter. */
    private void showRideRunning() {
        if (isFinishing() || !RideRecorderService.isRecording()) {
            maybeAsk();
            return;
        }
        if (dialog != null && dialog.isShowing()) dialog.dismiss();
        boolean paused = RideRecorderService.isPaused();
        dialog = new AlertDialog.Builder(this)
                .setTitle(paused ? "Fahrt pausiert ⏸" : "Fahrt läuft 🚲")
                .setMessage(paused
                        ? "Die Fahrt geht von selbst weiter, sobald du losfährst."
                        : "SaddleQuest zeichnet gerade deine Fahrt auf. Beim Beenden wird sie ausgewertet: Passt sie zu einer Radfahrt, fragt die App, ob sie gespeichert werden soll, sonst kommt eine kurze Mitteilung.")
                .setPositiveButton("Weiter", null)
                .setNegativeButton("Beenden", (d, w) -> startService(new Intent(this, RideRecorderService.class)
                        .setAction(RideRecorderService.ACTION_STOP)))
                .setNeutralButton(paused ? "Weiterfahren" : "Pausieren", (d, w) -> startService(
                        new Intent(this, RideRecorderService.class).setAction(
                                paused ? RideRecorderService.ACTION_RESUME : RideRecorderService.ACTION_PAUSE)))
                .show();
    }

    @Override
    public void onPause() {
        super.onPause();
        handler.removeCallbacksAndMessages(null);
        CookieManager.getInstance().flush();
        BaseWidgetProvider.refreshAll(this);
        // Werkstatt: regelmäßigen Abruf anmelden und gleich einmal nachsehen.
        WorkshopReminders.schedule(this);
        WorkshopReminders.checkAsync(this);
    }

    private void maybeAsk() {
        if (isFinishing() || askingPermissions || (dialog != null && dialog.isShowing())) return;
        if (!RideDetection.asked(this) && RideDetection.available(this)) {
            askAutoRide();
            return;
        }
        PendingRides.Ride ride = PendingRides.nextUndecided(this);
        if (ride != null) {
            askSaveRide(ride);
            return;
        }
        // Werkstatt-Erinnerung wartet, Mitteilungen sind aber aus: einmal fragen.
        if (Build.VERSION.SDK_INT >= 33 && WorkshopReminders.takePermissionRequest(this)) {
            askingPermissions = true;
            ActivityCompat.requestPermissions(this,
                    new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
            return;
        }
        maybeAskHealth();
    }

    /**
     * Erkennung an: einmal nach Puls/Leistung aus Health Connect fragen, damit erkannte
     * Fahrten die Werte der Uhr mitbekommen. Android zeigt den Dialog bei jedem Aufruf,
     * darum nur einmal (danach in Health Connect selbst änderbar).
     */
    private void maybeAskHealth() {
        if (healthPermissions == null || !RideDetection.enabled(this)) return;
        SharedPreferences prefs = getSharedPreferences("sq_auto_ride", MODE_PRIVATE);
        if (prefs.getBoolean("health_asked", false) || !HealthData.available(this)) return;
        prefs.edit().putBoolean("health_asked", true).apply();
        try {
            healthPermissions.launch(HealthData.permissions());
        } catch (Throwable ignored) {
            // Health Connect lehnt ab (z. B. veraltet): ohne Puls weiter
        }
    }

    // ---- Einschalten ---------------------------------------------------------------

    private void askAutoRide() {
        dialog = new AlertDialog.Builder(this)
                .setTitle("Fahrten automatisch erkennen?")
                .setMessage("Fährst du Rad, zeichnet SaddleQuest die Fahrt im Hintergrund auf und fragt "
                        + "danach, ob sie gespeichert werden soll. Ideal für den Weg zur Arbeit oder Uni. "
                        + "Dafür braucht die App „Körperliche Aktivitäten“, Mitteilungen und den Standort "
                        + "„Immer zulassen“. Hochgeladen wird nur, was du bestätigst.")
                .setPositiveButton("Einschalten", (d, w) -> {
                    RideDetection.setChoice(this, true);
                    requestBasePermissions();
                })
                .setNegativeButton("Nicht jetzt", (d, w) -> RideDetection.setChoice(this, false))
                .setCancelable(false)
                .show();
    }

    private void requestBasePermissions() {
        List<String> perms = new ArrayList<>();
        perms.add(Manifest.permission.ACCESS_FINE_LOCATION);
        perms.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) perms.add(Manifest.permission.ACTIVITY_RECOGNITION);
        if (Build.VERSION.SDK_INT >= 33) perms.add(Manifest.permission.POST_NOTIFICATIONS);
        askingPermissions = true;
        ActivityCompat.requestPermissions(this, perms.toArray(new String[0]), REQ_BASE);
    }

    private void requestBackground() {
        if (RideDetection.hasBackgroundLocation(this)) {
            finishSetup();
            return;
        }
        // Android 11+ zeigt „Immer zulassen“ nur in den Einstellungen; vorher erklären.
        dialog = new AlertDialog.Builder(this)
                .setTitle("Standort „Immer zulassen“")
                .setMessage("Damit SaddleQuest eine Fahrt auch bei gesperrtem Handy aufzeichnen kann, "
                        + "wähle auf der nächsten Seite „Immer zulassen“.")
                .setPositiveButton("Weiter", (d, w) -> {
                    askingPermissions = true;
                    ActivityCompat.requestPermissions(this,
                            new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, REQ_BACKGROUND);
                })
                .setNegativeButton("Abbrechen", (d, w) -> finishSetup())
                .setCancelable(false)
                .show();
    }

    private void finishSetup() {
        askingPermissions = false;
        RideDetection.sync(this);
        if (RideDetection.ready(this)) return;
        dialog = new AlertDialog.Builder(this)
                .setTitle("Fahrterkennung noch aus")
                .setMessage("Es fehlt eine Berechtigung (Körperliche Aktivitäten oder Standort „Immer zulassen“). "
                        + "Du kannst sie in den App-Einstellungen nachholen.")
                .setPositiveButton("Einstellungen", (d, w) -> startActivity(new Intent(
                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null))))
                .setNegativeButton("Später", null)
                .show();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_BASE) {
            if (grantResults.length == 0 && !baseRetried) {
                // Lief gerade eine andere Abfrage (z. B. Standort für die Karte)? Dann gleich nochmal.
                baseRetried = true;
                handler.postDelayed(this::requestBasePermissions, 1500);
                return;
            }
            askingPermissions = false;
            if (RideDetection.hasForegroundLocation(this) && RideDetection.hasActivityPermission(this)) {
                requestBackground();
            } else {
                finishSetup();
            }
        } else if (requestCode == REQ_BACKGROUND) {
            finishSetup();
        } else if (requestCode == REQ_NOTIFY) {
            askingPermissions = false;
            WorkshopReminders.checkAsync(this);
        }
    }

    // ---- Wartende Fahrt ------------------------------------------------------------

    private void askSaveRide(PendingRides.Ride ride) {
        dialog = new AlertDialog.Builder(this)
                .setTitle("Fahrt erkannt 🚲")
                .setMessage(ride.startText() + ": " + ride.summary() + "\n\nLief ein Radcomputer oder eine Uhr mit? "
                        + "Dann nimm lieber deren Datei, sie hat Puls, Trittfrequenz und Watt.")
                .setPositiveButton("Speichern", (d, w) -> {
                    RideInbox.approve(this, ride.id);
                    final String cookie = RideUploader.sessionCookie();
                    new Thread(() -> RideInbox.save(getApplicationContext(), ride.id, cookie), "sq-ride-upload").start();
                    handler.postDelayed(this::maybeAsk, 500);
                })
                .setNeutralButton("Radcomputer lief mit", (d, w) -> {
                    RideInbox.useComputerFile(this, ride.id);
                    handler.postDelayed(this::maybeAsk, 500);
                })
                .setNegativeButton("Verwerfen", (d, w) -> {
                    RideInbox.discard(this, ride.id);
                    handler.postDelayed(this::maybeAsk, 500);
                })
                .setCancelable(false)
                .show();
    }
}
