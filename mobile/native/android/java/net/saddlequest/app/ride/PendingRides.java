package net.saddlequest.app.ride;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

/**
 * Ablage der erkannten Fahrten, die auf „Speichern?“ (oder den Upload) warten: eine
 * JSON-Datei je Fahrt im privaten App-Ordner. Verlässt das Gerät erst, wenn der Nutzer
 * „Speichern“ sagt. Gegenstück zu PendingRides in ios/Sources/SaddleQuest/RideLog.swift.
 */
public final class PendingRides {
    private PendingRides() {
    }

    /** Eine wartende Fahrt. */
    public static final class Ride {
        public final String id;
        public final List<AutoRide.Point> points;
        public final double distanceM;
        public final long detectedAt;
        /** „Speichern“ gesagt, Upload steht aber noch aus (offline, Login abgelaufen). */
        public boolean approved;

        Ride(String id, List<AutoRide.Point> points, double distanceM, long detectedAt, boolean approved) {
            this.id = id;
            this.points = points;
            this.distanceM = distanceM;
            this.detectedAt = detectedAt;
            this.approved = approved;
        }

        public long start() {
            return points.isEmpty() ? detectedAt : points.get(0).t;
        }

        public long durationMs() {
            return points.isEmpty() ? 0 : points.get(points.size() - 1).t - points.get(0).t;
        }

        public String summary() {
            return AutoRide.summary(durationMs(), distanceM);
        }

        public String startText() {
            return AutoRide.startText(start());
        }

        /** Stabile, positive Nummer für die Mitteilung zu dieser Fahrt. */
        public int notificationId() {
            return 1000 + (id.hashCode() & 0x7ffffff);
        }
    }

    public static Ride create(List<AutoRide.Point> points, double distanceM) {
        return new Ride(UUID.randomUUID().toString(), points, distanceM, System.currentTimeMillis(), false);
    }

    private static File dir(Context context) {
        File d = new File(context.getFilesDir(), "pending-rides");
        //noinspection ResultOfMethodCallIgnored
        d.mkdirs();
        return d;
    }

    private static File file(Context context, String id) {
        // Nur UUIDs als Dateinamen (die id kommt auch aus Mitteilungs-Extras).
        if (!id.matches("[0-9a-f-]{36}")) throw new IllegalArgumentException("ungültige id");
        return new File(dir(context), id + ".json");
    }

    public static synchronized void save(Context context, Ride ride) {
        try {
            JSONArray pts = toJson(ride.points);
            JSONObject o = new JSONObject()
                    .put("id", ride.id)
                    .put("distanceM", ride.distanceM)
                    .put("detectedAt", ride.detectedAt)
                    .put("approved", ride.approved)
                    .put("points", pts);
            File target = file(context, ride.id);
            File tmp = new File(target.getPath() + ".tmp");
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(o.toString().getBytes(StandardCharsets.UTF_8));
            }
            if (!tmp.renameTo(target)) //noinspection ResultOfMethodCallIgnored
                tmp.delete();
        } catch (Exception ignored) {
            // Voller Speicher o. Ä.: Die Fahrt geht verloren, die App läuft weiter.
        }
    }

    public static synchronized Ride load(Context context, String id) {
        try {
            return read(file(context, id));
        } catch (Exception e) {
            return null;
        }
    }

    public static synchronized void remove(Context context, String id) {
        try {
            //noinspection ResultOfMethodCallIgnored
            file(context, id).delete();
        } catch (IllegalArgumentException ignored) {
            // fremde id: nichts zu löschen
        }
    }

    /** Alle wartenden Fahrten, älteste zuerst. Räumt dabei Unbeantwortetes nach 7 Tagen weg. */
    public static synchronized List<Ride> all(Context context) {
        List<Ride> rides = new ArrayList<>();
        File[] files = dir(context).listFiles((d, name) -> name.endsWith(".json"));
        if (files == null) return rides;
        long cutoff = System.currentTimeMillis() - AutoRide.KEEP_PENDING_MS;
        for (File f : files) {
            Ride r;
            try {
                r = read(f);
            } catch (Exception e) {
                //noinspection ResultOfMethodCallIgnored
                f.delete();
                continue;
            }
            if (r.detectedAt < cutoff && !r.approved) {
                //noinspection ResultOfMethodCallIgnored
                f.delete();
            } else {
                rides.add(r);
            }
        }
        Collections.sort(rides, (a, b) -> Long.compare(a.start(), b.start()));
        return rides;
    }

    /** Die nächste Fahrt, über die der Nutzer noch entscheiden muss, oder null. */
    public static Ride nextUndecided(Context context) {
        for (Ride r : all(context)) if (!r.approved) return r;
        return null;
    }

    static JSONArray toJson(List<AutoRide.Point> points) throws org.json.JSONException {
        JSONArray pts = new JSONArray();
        for (AutoRide.Point p : points) {
            JSONArray a = new JSONArray();
            a.put(p.lat).put(p.lon).put(Double.isNaN(p.ele) ? JSONObject.NULL : p.ele).put(p.t)
                    .put(Double.isNaN(p.rel) ? JSONObject.NULL : p.rel);
            pts.put(a);
        }
        return pts;
    }

    static List<AutoRide.Point> fromJson(JSONArray pts) throws org.json.JSONException {
        List<AutoRide.Point> points = new ArrayList<>(pts.length());
        for (int i = 0; i < pts.length(); i++) {
            JSONArray a = pts.getJSONArray(i);
            double ele = a.isNull(2) ? Double.NaN : a.getDouble(2);
            double rel = a.length() > 4 && !a.isNull(4) ? a.getDouble(4) : Double.NaN;
            points.add(new AutoRide.Point(a.getDouble(0), a.getDouble(1), ele, a.getLong(3), rel));
        }
        return points;
    }

    static byte[] readAll(File f) throws java.io.IOException {
        byte[] buf;
        try (FileInputStream in = new FileInputStream(f)) {
            buf = new byte[(int) f.length()];
            int off = 0;
            while (off < buf.length) {
                int n = in.read(buf, off, buf.length - off);
                if (n < 0) break;
                off += n;
            }
        }
        return buf;
    }

    private static Ride read(File f) throws Exception {
        JSONObject o = new JSONObject(new String(readAll(f), StandardCharsets.UTF_8));
        List<AutoRide.Point> points = fromJson(o.getJSONArray("points"));
        return new Ride(o.getString("id"), points, o.getDouble("distanceM"), o.getLong("detectedAt"),
                o.optBoolean("approved"));
    }
}
