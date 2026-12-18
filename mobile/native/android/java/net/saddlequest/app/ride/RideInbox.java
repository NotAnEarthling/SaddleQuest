package net.saddlequest.app.ride;

import android.content.Context;

/**
 * Entscheidungen über erkannte Fahrten, gleich für Mitteilung und App-Dialog (wie
 * RideInbox in der iOS-App).
 */
public final class RideInbox {
    private RideInbox() {
    }

    public static void discard(Context context, String id) {
        PendingRides.Ride ride = PendingRides.load(context, id);
        PendingRides.remove(context, id);
        if (ride != null) RideNotifications.clear(context, ride);
    }

    /** Radcomputer/Uhr lief mit: Handy-Fahrt verwerfen, an die Datei erinnern. */
    public static void useComputerFile(Context context, String id) {
        discard(context, id);
        RideNotifications.info(context, "Lade die Datei deines Radcomputers hoch",
                "Mit Puls, Trittfrequenz und Watt ist sie genauer. In SaddleQuest unter „Fahrt hochladen“ (.fit, .gpx oder .tcx).");
    }

    /** „Speichern“: merken, dann hochladen (Netz, also NICHT auf dem Main-Thread). */
    public static void save(Context context, String id, String cookie) {
        PendingRides.Ride ride = approve(context, id);
        if (ride != null) RideUploader.upload(context, ride, cookie, false);
    }

    /** Nur merken (schnell, Main-Thread erlaubt); der Upload folgt mit save() bzw. retryApproved(). */
    public static PendingRides.Ride approve(Context context, String id) {
        PendingRides.Ride ride = PendingRides.load(context, id);
        if (ride == null) return null;
        if (!ride.approved) {
            ride.approved = true;
            PendingRides.save(context, ride);
        }
        RideNotifications.clear(context, ride);
        return ride;
    }

    /** Beim Öffnen der App: alles Freigegebene, das noch nicht oben ist (still). */
    public static void retryApproved(Context context, String cookie) {
        for (PendingRides.Ride ride : PendingRides.all(context)) {
            if (ride.approved) RideUploader.upload(context, ride, cookie, true);
        }
    }
}
