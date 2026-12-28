package net.saddlequest.app.ride;

import android.app.ActivityManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import androidx.core.content.ContextCompat;

import com.google.android.gms.location.ActivityTransition;
import com.google.android.gms.location.ActivityTransitionEvent;
import com.google.android.gms.location.ActivityTransitionResult;
import com.google.android.gms.location.DetectedActivity;

import java.util.List;

/**
 * Empfängt die Meldungen der Aktivitätserkennung („aufs Rad gestiegen“, „im Auto“) und
 * startet bzw. füttert die Aufzeichnung. Android liefert sie auch, wenn die App nicht
 * läuft, und erlaubt in genau diesem Moment den Start des Vordergrund-Dienstes.
 *
 * Außerdem: nach Neustart und App-Update die Meldungen neu anmelden.
 */
public class RideTransitionReceiver extends BroadcastReceiver {
    public static final String ACTION_TRANSITION = "net.saddlequest.app.ride.TRANSITION";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(action) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            RideDetection.sync(context);
            // Fahrt lief beim Ausschalten/Update? Abschließen und fragen.
            RideRecorderService.restoreOpenRide(context, false);
            return;
        }
        if (!ACTION_TRANSITION.equals(action) || !ActivityTransitionResult.hasResult(intent)) return;
        ActivityTransitionResult result = ActivityTransitionResult.extractResult(intent);
        if (result == null) return;

        for (ActivityTransitionEvent e : result.getTransitionEvents()) {
            boolean enter = e.getTransitionType() == ActivityTransition.ACTIVITY_TRANSITION_ENTER;
            String forward = null;
            if (e.getActivityType() == DetectedActivity.ON_BICYCLE) {
                forward = enter ? RideRecorderService.ACTION_CYCLING : RideRecorderService.ACTION_NOT_CYCLING;
            } else if (e.getActivityType() == DetectedActivity.IN_VEHICLE) {
                forward = enter ? RideRecorderService.ACTION_VEHICLE : RideRecorderService.ACTION_NOT_VEHICLE;
            }
            if (forward == null) continue;

            if (RideRecorderService.isRunning()) {
                context.startService(new Intent(context, RideRecorderService.class).setAction(forward));
            } else if (RideRecorderService.ACTION_CYCLING.equals(forward)
                    && RideDetection.ready(context) && !manualRecordingActive(context)
                    && !RideRecorderService.probeCoolingDown()) {
                try {
                    ContextCompat.startForegroundService(context,
                            new Intent(context, RideRecorderService.class).setAction(RideRecorderService.ACTION_CYCLING));
                } catch (RuntimeException ignored) {
                    // Android hat den Start abgelehnt (z. B. Akku-Sparmodus): diese Fahrt fällt aus.
                }
            }
        }
    }

    /**
     * Zeichnet der Nutzer gerade von Hand in der App auf (Knopf „Aufnahme“, Plugin
     * @capacitor-community/background-geolocation im Vordergrund-Modus)? Dann keine
     * zweite Aufzeichnung, sonst gäbe es die Fahrt doppelt.
     */
    @SuppressWarnings("deprecation") // getRunningServices liefert weiter die eigenen Dienste
    static boolean manualRecordingActive(Context context) {
        ActivityManager am = (ActivityManager) context.getSystemService(Context.ACTIVITY_SERVICE);
        if (am == null) return false;
        List<ActivityManager.RunningServiceInfo> services = am.getRunningServices(50);
        if (services == null) return false;
        for (ActivityManager.RunningServiceInfo s : services) {
            if (s.foreground && s.service.getClassName().endsWith("BackgroundGeolocationService")) return true;
        }
        return false;
    }
}
