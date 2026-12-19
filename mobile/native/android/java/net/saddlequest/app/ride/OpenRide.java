package net.saddlequest.app.ride;

import android.content.Context;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * Laufende Aufzeichnung, alle 15 s auf dem Gerät zwischengespeichert (wie OpenRide in
 * der iOS-App, RideLog.swift). Beendet Android die App (Wegwischen, Absturz, Akku-
 * Sparen), ist die Fahrt so nicht verloren: Beim nächsten Öffnen setzt die App sie fort
 * oder schließt sie ab und fragt wie gewohnt „Fahrt speichern?“.
 */
final class OpenRide {
    final List<AutoRide.Point> points;
    final long startedAt;
    final long lastActive;
    /** 0 = nicht pausiert. */
    final long pausedAt;

    private OpenRide(List<AutoRide.Point> points, long startedAt, long lastActive, long pausedAt) {
        this.points = points;
        this.startedAt = startedAt;
        this.lastActive = lastActive;
        this.pausedAt = pausedAt;
    }

    /** Längst vorbei? Pausiert: nach 2 h Pause; sonst nach 30 min Stillstand (wie iOS). */
    boolean isOver(long now) {
        return pausedAt != 0 ? now - pausedAt >= AutoRide.MAX_PAUSE_MS
                : now - lastActive >= AutoRide.AUTO_END_AFTER_MS;
    }

    private static File file(Context context) {
        return new File(context.getFilesDir(), "open-ride.json");
    }

    static synchronized void save(Context context, List<AutoRide.Point> points, long startedAt, long lastActive,
                                  long pausedAt) {
        try {
            JSONObject o = new JSONObject()
                    .put("startedAt", startedAt)
                    .put("lastActive", lastActive)
                    .put("pausedAt", pausedAt)
                    .put("points", PendingRides.toJson(points));
            File target = file(context);
            File tmp = new File(target.getPath() + ".tmp");
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(o.toString().getBytes(StandardCharsets.UTF_8));
            }
            if (!tmp.renameTo(target)) //noinspection ResultOfMethodCallIgnored
                tmp.delete();
        } catch (Exception ignored) {
            // Voller Speicher o. Ä.: dann eben ohne Zwischenstand.
        }
    }

    static synchronized OpenRide load(Context context) {
        File f = file(context);
        if (!f.isFile()) return null;
        try {
            JSONObject o = new JSONObject(new String(PendingRides.readAll(f), StandardCharsets.UTF_8));
            return new OpenRide(PendingRides.fromJson(o.getJSONArray("points")),
                    o.getLong("startedAt"), o.getLong("lastActive"), o.optLong("pausedAt", 0));
        } catch (Exception e) {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
            return null;
        }
    }

    static synchronized void clear(Context context) {
        //noinspection ResultOfMethodCallIgnored
        file(context).delete();
    }
}
