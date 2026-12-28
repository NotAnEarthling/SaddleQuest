package net.saddlequest.app.ride;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import net.saddlequest.app.R;

/**
 * Mitteilungen rund um erkannte Fahrten, wie in der iOS-App (RideInbox.swift):
 * „Fahrt speichern?“ mit drei Knöpfen direkt in der Mitteilung (Speichern /
 * Radcomputer lief mit / Verwerfen), dazu „Fahrt zu kurz“ und Rückmeldungen zum Upload.
 */
public final class RideNotifications {
    static final String CHANNEL_RIDES = "sq_rides";
    static final String CHANNEL_RECORDING = "sq_ride_recording";
    static final int RECORDING_ID = 7001;
    static final int PAUSE_ID = 7002;
    private static final int ACCENT = 0xFFB16BFF; // Neon-Lila wie im Spiel

    private RideNotifications() {
    }

    static void ensureChannels(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = context.getSystemService(NotificationManager.class);
        if (nm == null) return;
        NotificationChannel rides = new NotificationChannel(CHANNEL_RIDES, "Erkannte Fahrten",
                NotificationManager.IMPORTANCE_DEFAULT);
        rides.setDescription("Fragt nach einer erkannten Fahrt, ob sie gespeichert werden soll.");
        NotificationChannel rec = new NotificationChannel(CHANNEL_RECORDING, "Laufende Aufzeichnung",
                NotificationManager.IMPORTANCE_LOW);
        rec.setDescription("Zeigt an, solange eine erkannte Fahrt aufgezeichnet wird.");
        nm.createNotificationChannel(rides);
        nm.createNotificationChannel(rec);
    }

    /** Die stille Dauer-Mitteilung des Vordergrund-Dienstes, mit Knopf „Fahrt beenden“. */
    static Notification recording(Context context, boolean paused) {
        String title = paused ? "Fahrt pausiert ⏸" : "Fahrt wird aufgezeichnet 🚲";
        String text = paused
                ? "Geht von selbst weiter, sobald du losfährst. Nach " + AutoRide.MAX_PAUSE_MS / 3_600_000 + " Stunden Pause endet sie."
                : "Fragt nach " + AutoRide.STOP_AFTER_MS / 60_000 + " Minuten Stillstand, ob pausiert oder beendet werden soll. Hier jederzeit beenden.";
        return new NotificationCompat.Builder(context, CHANNEL_RECORDING)
                .setSmallIcon(R.drawable.sq_ride_notify)
                .setColor(ACCENT)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(text))
                .setOngoing(true)
                .setSilent(true)
                // Antippen öffnet die App mit dem Dialog „Fahrt läuft“ (wie iOS PR 187).
                .setContentIntent(openRideDialog(context))
                // Falls die App das Ende einmal nicht von selbst erkennt (wie iOS, 18.12.2026).
                .addAction(0, "Fahrt beenden", serviceAction(context, RideRecorderService.ACTION_STOP, 72))
                .build();
    }

    /** Stille Mitteilung im Prüflauf (Android verlangt eine): noch keine Fahrt, keine Knöpfe. */
    static Notification probing(Context context) {
        return new NotificationCompat.Builder(context, CHANNEL_RECORDING)
                .setSmallIcon(R.drawable.sq_ride_notify)
                .setColor(ACCENT)
                .setContentTitle("Prüfe, ob du Rad fährst …")
                .setContentText("Erst bei Radtempo wird daraus eine Fahrt, sonst verschwindet das hier von selbst.")
                .setOngoing(true)
                .setSilent(true)
                .build();
    }

    static void updateRecording(Context context, boolean paused) {
        notify(context, RECORDING_ID, recording(context, paused));
    }

    /** Nach 5 min Stillstand: pausieren oder beenden? Ohne Antwort Ende nach 30 min. */
    static void askPause(Context context) {
        ensureChannels(context);
        String text = "Fahrt pausieren oder beenden? Ohne Antwort endet sie nach "
                + AutoRide.AUTO_END_AFTER_MS / 60_000 + " Minuten Stillstand.";
        Notification n = new NotificationCompat.Builder(context, CHANNEL_RIDES)
                .setSmallIcon(R.drawable.sq_ride_notify)
                .setColor(ACCENT)
                .setContentTitle("Du stehst seit " + AutoRide.STOP_AFTER_MS / 60_000 + " Minuten")
                .setContentText(text)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(text))
                .setAutoCancel(true)
                .setContentIntent(openApp(context, 73))
                .addAction(0, "Pausieren", serviceAction(context, RideRecorderService.ACTION_PAUSE, 74))
                .addAction(0, "Fahrt beenden", serviceAction(context, RideRecorderService.ACTION_STOP, 75))
                .build();
        notify(context, PAUSE_ID, n);
    }

    static void clearPauseQuestion(Context context) {
        NotificationManagerCompat.from(context).cancel(PAUSE_ID);
    }

    private static PendingIntent serviceAction(Context context, String action, int requestCode) {
        return PendingIntent.getService(context, requestCode,
                new Intent(context, RideRecorderService.class).setAction(action),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static void announce(Context context, PendingRides.Ride ride) {
        ensureChannels(context);
        int id = ride.notificationId();
        NotificationCompat.Builder b = new NotificationCompat.Builder(context, CHANNEL_RIDES)
                .setSmallIcon(R.drawable.sq_ride_notify)
                .setColor(ACCENT)
                .setContentTitle("Fahrt erkannt 🚲")
                .setContentText(ride.startText() + ": " + ride.summary() + ". Speichern?")
                .setStyle(new NotificationCompat.BigTextStyle().bigText(ride.startText() + ": " + ride.summary()
                        + ". Speichern?\nLief ein Radcomputer oder eine Uhr mit? Dann nimm lieber deren Datei."))
                .setAutoCancel(true)
                .setContentIntent(openApp(context, id))
                .addAction(0, "Speichern", action(context, RideActionReceiver.ACTION_SAVE, ride.id, id))
                // Lief ein Radcomputer/eine Uhr mit, ist dessen Datei besser (Puls, Trittfrequenz,
                // Watt). Beide hochladen ergäbe eine Doppelfahrt: Die Handy-Aufzeichnung startet
                // 1–2 min später, der Server erkennt Dubletten nur an gleicher Startzeit.
                .addAction(0, "Radcomputer lief mit", action(context, RideActionReceiver.ACTION_COMPUTER, ride.id, id + 1))
                .addAction(0, "Verwerfen", action(context, RideActionReceiver.ACTION_DISCARD, ride.id, id + 2));
        notify(context, id, b.build());
    }

    /** Aufzeichnung lief, war aber zu kurz für eine Fahrt: lieber sagen als schweigen. */
    static void tooShort(Context context, long durationMs, double distanceM) {
        info(context, "Fahrt zu kurz", "Aufgezeichnet: " + Math.round(durationMs / 60_000.0) + " min, "
                + AutoRide.km(distanceM) + " km. Gespeichert wird ab " + AutoRide.MIN_DURATION_MS / 60_000 + " min und "
                + Math.round(AutoRide.MIN_DISTANCE_M / 1000) + " km.");
    }

    static void info(Context context, String title, String body) {
        ensureChannels(context);
        Notification n = new NotificationCompat.Builder(context, CHANNEL_RIDES)
                .setSmallIcon(R.drawable.sq_ride_notify)
                .setColor(ACCENT)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
                .setAutoCancel(true)
                .setContentIntent(openApp(context, 71))
                .build();
        notify(context, (int) (System.nanoTime() & 0xffffff) + 100_000, n);
    }

    static void clear(Context context, PendingRides.Ride ride) {
        NotificationManagerCompat.from(context).cancel(ride.notificationId());
    }

    static void clear(Context context, int id) {
        NotificationManagerCompat.from(context).cancel(id);
    }

    private static void notify(Context context, int id, Notification n) {
        try {
            NotificationManagerCompat.from(context).notify(id, n);
        } catch (SecurityException ignored) {
            // Mitteilungen verboten (Android 13+): Die App fragt beim nächsten Öffnen nach.
        }
    }

    private static PendingIntent action(Context context, String action, String rideId, int requestCode) {
        Intent intent = new Intent(context, RideActionReceiver.class)
                .setAction(action)
                .putExtra(RideActionReceiver.EXTRA_RIDE, rideId);
        return PendingIntent.getBroadcast(context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Extra am Start-Intent: MainActivity zeigt dann „Fahrt läuft“. */
    public static final String EXTRA_RIDE_DIALOG = "net.saddlequest.app.ride.DIALOG";

    private static PendingIntent openRideDialog(Context context) {
        Intent intent = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (intent == null) intent = new Intent();
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .putExtra(EXTRA_RIDE_DIALOG, true);
        return PendingIntent.getActivity(context, 76, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static PendingIntent openApp(Context context, int requestCode) {
        Intent intent = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (intent == null) intent = new Intent();
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
