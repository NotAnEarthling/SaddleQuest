package net.saddlequest.app.ride;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Grenzen und Rechenregeln der automatischen Fahrterkennung, gleich wie in der
 * iOS-App (ios/Sources/SaddleQuest/RideLog.swift, enum AutoRide). Fundierte
 * Startwerte, keine Endwahrheiten: Was sich im Alltag als zu streng oder zu locker
 * zeigt, hier UND dort drehen.
 *
 * Reines Java ohne Android-Abhängigkeit, damit es sich ohne Gerät prüfen lässt.
 */
public final class AutoRide {
    /** Kürzer zählt nicht als Fahrt (iOS: am 18.12.2026 von 10 auf 5 min gesenkt). */
    public static final long MIN_DURATION_MS = 5 * 60_000L;
    /** Mindeststrecke, damit langes Herumstehen mit Rad keine Fahrt wird. */
    public static final double MIN_DISTANCE_M = 1_000;
    /** Ab so viel Aufzeichnung gibt es den Hinweis „Fahrt zu kurz“, darunter war es ein Fehlalarm. */
    public static final long SHORT_NOTICE_AFTER_MS = 60_000L;
    /** Ø-Tempo: darunter eher Schieben/Gehen, darüber eher Auto/Bahn. */
    public static final double MIN_AVG_KMH = 8;
    public static final double MAX_AVG_KMH = 40;
    /** Ab diesem GPS-Tempo gilt man als „in Bewegung“ (7,2 km/h). */
    public static final double MOVING_SPEED_MPS = 2.0;
    /** Zweiter Weg zur Bewegung: Ortsveränderung gegenüber einem genauen Punkt, der so alt ist. */
    public static final long DISPLACEMENT_MS = 30_000L;
    /** Tempo zählt nur als Bewegung, wenn der Fix so genau ist (sonst täuscht springendes GPS in Gebäuden Bewegung vor). */
    public static final double TRUSTED_ACCURACY_M = 25;
    /** … und das Tempo selbst höchstens so ungenau (m/s). */
    public static final double TRUSTED_SPEED_ACCURACY_MPS = 2.5;
    /** Geräte, die keine Tempo-Genauigkeit melden: nur Fixes bis zu dieser Genauigkeit. */
    public static final double TRUSTED_ACCURACY_NO_SPEED_ACC_M = 15;
    /**
     * So lange ohne Bewegung (Ampel, Bäcker) läuft die Aufzeichnung still weiter.
     * Danach fragt eine Mitteilung: „Pausieren“ oder „Fahrt beenden“?
     */
    public static final long STOP_AFTER_MS = 5 * 60_000L;
    /** Keine Antwort auf die Frage und weiter keine Bewegung: Fahrt endet von selbst. */
    public static final long AUTO_END_AFTER_MS = 30 * 60_000L;
    /**
     * Pausierte Fahrt geht weiter, sobald man sich so weit vom Pausenort entfernt (oder die
     * Erkennung wieder Radfahren meldet). Größer als die Ungenauigkeit der sparsamen Ortung
     * in der Pause (~100 m).
     */
    public static final double RESUME_DISTANCE_M = 150;
    /** Fixes in der Pause, die ungenauer sind, zählen fürs Weiterfahren nicht. */
    public static final double PAUSE_ACCURACY_M = 100;
    /** Länger pausiert: Fahrt endet von selbst. */
    public static final long MAX_PAUSE_MS = 2 * 3600_000L;
    /** Lücken zwischen zwei Punkten über so viel zählen nicht als Fahrzeit (Pause). */
    public static final long GAP_MS = 60_000L;
    /** Ab diesem Segment-Tempo zählt ein Abschnitt als Fahrzeit (m/s). */
    public static final double SEGMENT_MOVING_MPS = 1.0;
    /** Sitzt man so lange im Auto/Zug, ist die Fahrt vorbei. */
    public static final long AUTOMOTIVE_STOP_MS = 3 * 60_000L;
    /** Ungenauere Fixes verwerfen (wie MAX_ACCURACY_M der Web-Aufzeichnung). */
    public static final double MAX_ACCURACY_M = 50;
    /**
     * Prüflauf (wie iOS, 28.12.2026: ein Fußweg zum Einkauf wurde als Fahrt aufgezeichnet):
     * Meldet die Erkennung „auf dem Rad“, muss das GPS binnen dieser Zeit Radtempo zeigen,
     * sonst wird still verworfen.
     */
    public static final long PROBE_WINDOW_MS = 3 * 60_000L;
    /** Radtempo für den Prüflauf (10,8 km/h): zügiges Gehen kommt auf ~6 km/h. */
    public static final double PROBE_SPEED_MPS = 3.0;
    /** So viele saubere Fixes mit Radtempo bestätigen die Fahrt (oder einmal die Ortsveränderung über ≥ 30 s). */
    public static final int PROBE_FIXES = 5;
    /** Nach einem verworfenen Prüflauf so lange keinen neuen starten (spart Akku beim Gehen). */
    public static final long PROBE_COOLDOWN_MS = 2 * 60_000L;
    /** Notbremse: länger zeichnet die App am Stück nicht auf. */
    public static final long MAX_DURATION_MS = 8 * 3600_000L;
    /** Anteil der Trackpunkte, die einen Pulswert in der Nähe haben müssen (wie iOS WatchData). */
    public static final double MIN_HR_COVERAGE = 0.5;
    /** So weit darf ein Pulswert zeitlich vom Trackpunkt weg sein. */
    public static final long HR_WINDOW_MS = 15_000L;
    /** … und ein Leistungswert. */
    public static final long POWER_WINDOW_MS = 5_000L;
    /** So oft wird die laufende Aufzeichnung zwischengespeichert (wie iOS). */
    public static final long PERSIST_EVERY_MS = 15_000L;
    /** Unbeantwortete Fahrten nach so vielen Tagen wegwerfen. */
    public static final long KEEP_PENDING_MS = 7 * 86_400_000L;

    private AutoRide() {
    }

    /**
     * Ein GPS-Punkt. ele = GPS-Höhe, rel = Barometer-Höhe (beide NaN, wenn unbekannt). Die
     * Barometer-Höhe ist viel ruhiger als die GPS-Höhe, die um 10–20 m springt (iOS 19.12.:
     * 318 Hm auf 5,3 km Flachland, Effort dadurch viel zu hoch).
     */
    public static final class Point {
        public final double lat;
        public final double lon;
        public final double ele;
        public final long t;
        public final double rel;

        public Point(double lat, double lon, double ele, long t) {
            this(lat, lon, ele, t, Double.NaN);
        }

        public Point(double lat, double lon, double ele, long t, double rel) {
            this.lat = lat;
            this.lon = lon;
            this.ele = ele;
            this.t = t;
            this.rel = rel;
        }
    }

    /**
     * Höhe je Punkt (wie iOS smoothedElevations): Barometer-Verlauf, auf GPS-Niveau gehoben
     * (Median des Abstands, damit einzelne GPS-Sprünge nichts verschieben). Ohne genug
     * Barometerwerte (unter 50 % der Punkte) die rohe GPS-Höhe.
     */
    public static double[] smoothedElevations(List<Point> points) {
        int n = points.size();
        double[] out = new double[n];
        int withRel = 0;
        List<Double> offsets = new ArrayList<>();
        for (Point p : points) {
            if (Double.isNaN(p.rel)) continue;
            withRel++;
            if (!Double.isNaN(p.ele)) offsets.add(p.ele - p.rel);
        }
        if (withRel == 0 || withRel < n * 0.5) {
            for (int i = 0; i < n; i++) out[i] = points.get(i).ele;
            return out;
        }
        java.util.Collections.sort(offsets);
        double base = offsets.isEmpty() ? 0 : offsets.get(offsets.size() / 2);
        for (int i = 0; i < n; i++) {
            double r = points.get(i).rel;
            out[i] = Double.isNaN(r) ? Double.NaN : base + r;
        }
        return out;
    }

    /** Ein Messwert (Puls in bpm oder Leistung in Watt) zur Zeit t (ms). */
    public static final class Sample {
        public final long t;
        public final double v;

        public Sample(long t, double v) {
            this.t = t;
            this.v = v;
        }
    }

    /** Nächster Wert innerhalb des Fensters, sonst NaN. samples sind nach Zeit sortiert. */
    public static double nearest(List<Sample> samples, long t, long window) {
        if (samples == null || samples.isEmpty()) return Double.NaN;
        int lo = 0;
        int hi = samples.size() - 1;
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (samples.get(mid).t < t) lo = mid + 1;
            else hi = mid;
        }
        double best = Double.NaN;
        long bestD = Long.MAX_VALUE;
        for (int i = lo - 1; i <= lo; i++) {
            if (i < 0 || i >= samples.size()) continue;
            long d = Math.abs(samples.get(i).t - t);
            if (d <= window && d < bestD) {
                bestD = d;
                best = samples.get(i).v;
            }
        }
        return best;
    }

    /** Puls zur Fahrt: keiner, zu selten gemessen (Uhr ohne Training) oder dicht genug. */
    public enum HrStatus { NONE, SPARSE, OK }

    public static HrStatus hrStatus(List<Point> points, List<Sample> hrSamples) {
        if (hrSamples == null || hrSamples.isEmpty() || points.isEmpty()) return HrStatus.NONE;
        int covered = 0;
        for (Point p : points) if (!Double.isNaN(nearest(hrSamples, p.t, HR_WINDOW_MS))) covered++;
        return covered / (double) points.size() >= MIN_HR_COVERAGE ? HrStatus.OK : HrStatus.SPARSE;
    }

    /** Ergebnis der Prüfung einer Aufzeichnung. */
    /** NOT_CYCLING: Bewegung aufgezeichnet, aber das Tempo passt nicht zu Radfahren. */
    public enum Kind { RIDE, TOO_SHORT, NOT_CYCLING, NONE }

    public static final class Verdict {
        public final Kind kind;
        public final long durationMs;
        public final double distanceM;
        public final double avgKmh;

        Verdict(Kind kind, long durationMs, double distanceM) {
            this(kind, durationMs, distanceM, 0);
        }

        Verdict(Kind kind, long durationMs, double distanceM, double avgKmh) {
            this.kind = kind;
            this.durationMs = durationMs;
            this.distanceM = distanceM;
            this.avgKmh = avgKmh;
        }
    }

    /**
     * Prüft eine Aufzeichnung gegen die Grenzen oben (wie PendingRide.evaluate auf iOS).
     * Fahrzeit = Zeit in Bewegung: Pausen (Lücken über GAP_MS) und Herumstehen zählen nicht,
     * sonst drückt eine Kaffeepause den Schnitt unter 8 km/h.
     */
    public static Verdict evaluate(List<Point> points) {
        if (points == null || points.size() < 2) return new Verdict(Kind.NONE, 0, 0);
        long span = points.get(points.size() - 1).t - points.get(0).t;
        if (span > MAX_DURATION_MS + MAX_PAUSE_MS + 600_000L) return new Verdict(Kind.NONE, span, 0);
        double distance = 0;
        long moving = 0;
        for (int i = 1; i < points.size(); i++) {
            Point a = points.get(i - 1);
            Point b = points.get(i);
            long dt = b.t - a.t;
            if (dt <= 0 || dt > GAP_MS) continue;
            double d = haversineM(a, b);
            distance += d;
            if (d / (dt / 1000.0) >= SEGMENT_MOVING_MPS) moving += dt;
        }
        if (moving <= 0) return new Verdict(Kind.NONE, 0, distance);
        double avg = distance / (moving / 1000.0) * 3.6;
        if (avg < MIN_AVG_KMH || avg > MAX_AVG_KMH) {
            return new Verdict(moving >= SHORT_NOTICE_AFTER_MS ? Kind.NOT_CYCLING : Kind.NONE, moving, distance, avg);
        }
        if (moving < MIN_DURATION_MS || distance < MIN_DISTANCE_M) {
            return new Verdict(moving >= SHORT_NOTICE_AFTER_MS ? Kind.TOO_SHORT : Kind.NONE, moving, distance);
        }
        return new Verdict(Kind.RIDE, moving, distance);
    }

    /** Nur die Punkte bis zur letzten Bewegung: Warten am Ende (Stehen, Auto) fällt weg. */
    public static List<Point> trimAfter(List<Point> points, long end) {
        List<Point> out = new ArrayList<>(points.size());
        for (Point p : points) if (p.t <= end) out.add(p);
        return out;
    }

    public static double distanceM(List<Point> points) {
        double d = 0;
        for (int i = 1; i < points.size(); i++) d += haversineM(points.get(i - 1), points.get(i));
        return d;
    }

    public static double haversineM(Point a, Point b) {
        double r = 6_371_008.8;
        double p1 = Math.toRadians(a.lat);
        double p2 = Math.toRadians(b.lat);
        double dp = p2 - p1;
        double dl = Math.toRadians(b.lon - a.lon);
        double h = Math.sin(dp / 2) * Math.sin(dp / 2)
                + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
        return 2 * r * Math.asin(Math.min(1, Math.sqrt(h)));
    }

    /**
     * GPX 1.1 mit &lt;type&gt;cycling&lt;/type&gt;: Der Server (core/activity.py) nimmt die
     * Datei damit ohne Tempo-Rätselraten als Radfahrt an.
     */
    public static String gpx(List<Point> points) {
        return gpx(points, null, null);
    }

    /**
     * Wie oben, mit Puls/Leistung aus Health Connect als &lt;extensions&gt; (der Server,
     * core/parsers.py, liest die lokalen Tag-Namen hr und power). Puls nur, wenn er dicht
     * genug ist (MIN_HR_COVERAGE), sonst lieber gar keiner. Gleich wie iOS (RideLog.swift).
     */
    public static String gpx(List<Point> points, List<Sample> hrSamples, List<Sample> powerSamples) {
        int n = points.size();
        double[] hr = new double[n];
        double[] power = new double[n];
        for (int i = 0; i < n; i++) {
            hr[i] = nearest(hrSamples, points.get(i).t, HR_WINDOW_MS);
            power[i] = nearest(powerSamples, points.get(i).t, POWER_WINDOW_MS);
        }
        boolean useHr = hrStatus(points, hrSamples) == HrStatus.OK;
        double[] ele = smoothedElevations(points);

        SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        iso.setTimeZone(TimeZone.getTimeZone("UTC"));
        StringBuilder s = new StringBuilder(n * 130 + 300);
        s.append("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n")
                .append("<gpx version=\"1.1\" creator=\"SaddleQuest Android (automatisch erkannt)\" ")
                .append("xmlns=\"http://www.topografix.com/GPX/1/1\" ")
                .append("xmlns:gpxtpx=\"http://www.garmin.com/xmlschemas/TrackPointExtension/v1\">\n")
                .append("<trk><name>Alltagsfahrt</name><type>cycling</type><trkseg>\n");
        for (int i = 0; i < n; i++) {
            Point p = points.get(i);
            s.append("<trkpt lat=\"").append(p.lat).append("\" lon=\"").append(p.lon).append("\">");
            if (!Double.isNaN(ele[i])) s.append("<ele>").append(String.format(Locale.US, "%.1f", ele[i])).append("</ele>");
            s.append("<time>").append(iso.format(new Date(p.t))).append("</time>");
            boolean h = useHr && !Double.isNaN(hr[i]);
            boolean w = !Double.isNaN(power[i]);
            if (h || w) {
                s.append("<extensions>");
                if (h) s.append("<gpxtpx:TrackPointExtension><gpxtpx:hr>").append(Math.round(hr[i]))
                        .append("</gpxtpx:hr></gpxtpx:TrackPointExtension>");
                if (w) s.append("<power>").append(Math.round(power[i])).append("</power>");
                s.append("</extensions>");
            }
            s.append("</trkpt>\n");
        }
        s.append("</trkseg></trk></gpx>\n");
        return s.toString();
    }

    /** „8,4 km in 24 min (Ø 21 km/h)“ */
    public static String summary(long durationMs, double distanceM) {
        double avg = durationMs > 0 ? distanceM / (durationMs / 1000.0) * 3.6 : 0;
        return km(distanceM) + " km in " + Math.round(durationMs / 60_000.0) + " min (Ø " + Math.round(avg) + " km/h)";
    }

    /** „Donnerstag, 07:42“ */
    public static String startText(long t) {
        return new SimpleDateFormat("EEEE, HH:mm", Locale.GERMANY).format(new Date(t));
    }

    public static String filename(long start) {
        return "alltag_" + new SimpleDateFormat("yyyy-MM-dd_HHmm", Locale.US).format(new Date(start)) + ".gpx";
    }

    public static String km(double m) {
        return String.format(Locale.GERMANY, "%.1f", m / 1000);
    }
}
