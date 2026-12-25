package net.saddlequest.app.ride;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import android.app.PendingIntent;

import androidx.core.content.ContextCompat;

import com.google.android.gms.common.ConnectionResult;
import com.google.android.gms.common.GoogleApiAvailability;
import com.google.android.gms.location.ActivityRecognition;
import com.google.android.gms.location.ActivityTransition;
import com.google.android.gms.location.ActivityTransitionRequest;
import com.google.android.gms.location.DetectedActivity;

import java.util.ArrayList;
import java.util.List;

/**
 * Schalter und Anmeldung der automatischen Fahrterkennung (Android-Gegenstück zu
 * RideDetector.swift in der iOS-App).
 *
 * Android meldet über die Aktivitätserkennung der Google-Play-Dienste, wenn man auf
 * dem Rad sitzt (DetectedActivity.ON_BICYCLE), auch wenn die App gar nicht läuft. Dann
 * startet RideTransitionReceiver die GPS-Aufzeichnung (RideRecorderService). Die
 * Erkennung läuft auf dem Gerät; Sensordaten verlassen es nie.
 *
 * Ausschalten: in den Android-Einstellungen bei SaddleQuest „Körperliche Aktivitäten“
 * entziehen oder den Standort nicht mehr „Immer“ erlauben (so steht es in der
 * Datenschutzerklärung). Fehlt eine der Berechtigungen, wird nichts aufgezeichnet.
 */
public final class RideDetection {
    private static final String PREFS = "sq_auto_ride";
    private static final String KEY_ENABLED = "enabled";
    private static final String KEY_ASKED = "asked";

    private RideDetection() {
    }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public static boolean enabled(Context context) {
        return prefs(context).getBoolean(KEY_ENABLED, false);
    }

    /** Wurde der Nutzer schon einmal gefragt, ob er das will? */
    public static boolean asked(Context context) {
        return prefs(context).getBoolean(KEY_ASKED, false);
    }

    public static void setChoice(Context context, boolean enabled) {
        prefs(context).edit().putBoolean(KEY_ASKED, true).putBoolean(KEY_ENABLED, enabled).apply();
    }

    /** Ohne Google-Play-Dienste (z. B. Huawei, LineageOS ohne GApps) keine Erkennung. */
    public static boolean available(Context context) {
        try {
            return GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(context)
                    == ConnectionResult.SUCCESS;
        } catch (Throwable t) {
            return false;
        }
    }

    private static boolean granted(Context context, String permission) {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED;
    }

    public static boolean hasActivityPermission(Context context) {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.Q
                || granted(context, Manifest.permission.ACTIVITY_RECOGNITION);
    }

    public static boolean hasForegroundLocation(Context context) {
        return granted(context, Manifest.permission.ACCESS_FINE_LOCATION);
    }

    public static boolean hasBackgroundLocation(Context context) {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.Q
                || granted(context, Manifest.permission.ACCESS_BACKGROUND_LOCATION);
    }

    /** Alles da, was die Erkennung im Hintergrund braucht? */
    public static boolean ready(Context context) {
        return enabled(context) && hasActivityPermission(context)
                && hasForegroundLocation(context) && hasBackgroundLocation(context);
    }

    /**
     * Beim App-Start, nach dem Einschalten, nach Neustart und App-Update: Meldungen
     * „aufs Rad gestiegen“ (wieder) anmelden. Android vergisst sie bei Neustart und Update.
     */
    @SuppressLint("MissingPermission") // ready() prüft die Berechtigungen
    public static void sync(Context context) {
        Context app = context.getApplicationContext();
        if (!available(app)) return;
        if (!ready(app)) {
            stop(app);
            return;
        }
        List<ActivityTransition> transitions = new ArrayList<>();
        int[][] wanted = {
                {DetectedActivity.ON_BICYCLE, ActivityTransition.ACTIVITY_TRANSITION_ENTER},
                {DetectedActivity.ON_BICYCLE, ActivityTransition.ACTIVITY_TRANSITION_EXIT},
                {DetectedActivity.IN_VEHICLE, ActivityTransition.ACTIVITY_TRANSITION_ENTER},
                {DetectedActivity.IN_VEHICLE, ActivityTransition.ACTIVITY_TRANSITION_EXIT},
        };
        for (int[] w : wanted) {
            transitions.add(new ActivityTransition.Builder()
                    .setActivityType(w[0])
                    .setActivityTransition(w[1])
                    .build());
        }
        try {
            ActivityRecognition.getClient(app)
                    .requestActivityTransitionUpdates(new ActivityTransitionRequest(transitions), transitionIntent(app));
        } catch (SecurityException ignored) {
            // Berechtigung gerade entzogen: beim nächsten Start erneut versuchen.
        }
    }

    @SuppressLint("MissingPermission")
    private static void stop(Context app) {
        try {
            ActivityRecognition.getClient(app).removeActivityTransitionUpdates(transitionIntent(app));
        } catch (SecurityException ignored) {
            // ohne Berechtigung ist ohnehin nichts angemeldet
        }
        if (RideRecorderService.isRunning()) {
            app.startService(new Intent(app, RideRecorderService.class).setAction(RideRecorderService.ACTION_STOP)
                    .putExtra(RideRecorderService.EXTRA_MANUAL, false));
        }
    }

    private static PendingIntent transitionIntent(Context app) {
        Intent intent = new Intent(app, RideTransitionReceiver.class).setAction(RideTransitionReceiver.ACTION_TRANSITION);
        // MUTABLE: Die Play-Dienste hängen das Ergebnis als Extra an (explizites Ziel, also erlaubt).
        int flags = PendingIntent.FLAG_UPDATE_CURRENT
                | (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ? PendingIntent.FLAG_MUTABLE : 0);
        return PendingIntent.getBroadcast(app, 7, intent, flags);
    }
}
