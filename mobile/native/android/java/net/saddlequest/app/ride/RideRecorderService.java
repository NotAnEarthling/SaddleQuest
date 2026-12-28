package net.saddlequest.app.ride;

import android.annotation.SuppressLint;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.location.Location;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import androidx.core.content.ContextCompat;

import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationCallback;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;

import java.util.ArrayList;
import java.util.List;

/**
 * Zeichnet eine erkannte Fahrt per GPS auf (Vordergrund-Dienst mit stiller Mitteilung
 * „Fahrt wird aufgezeichnet“ und Knopf „Fahrt beenden“). Gleiche Logik wie die iOS-App
 * (RideDetector.swift):
 *
 * - 5 min ohne Bewegung: Mitteilung „Du stehst seit 5 Minuten“ mit Pausieren / Fahrt
 *   beenden. Ohne Antwort endet die Fahrt nach 30 min Stillstand.
 * - Pause: sparsame Ortung, keine Punkte. Weiter ab 150 m Abstand zum Pausenort oder
 *   wenn die Erkennung wieder Radfahren meldet. Nach 2 h Pause endet die Fahrt.
 * - 3 min im Auto/Zug: Ende.
 * - Bewegung zählt nur bei sauberem Tempo (springendes GPS in der Wohnung hielt die
 *   Fahrt sonst endlos offen).
 * - Alle 15 s wird die laufende Fahrt zwischengespeichert (OpenRide); nach dem Beenden
 *   der App geht sie weiter oder wird abgeschlossen.
 *
 * Am Ende prüft AutoRide die Spur: „Fahrt speichern?“ oder „Fahrt zu kurz“. Hochgeladen
 * wird erst nach dem Ja (RideActionReceiver / MainActivity).
 */
public class RideRecorderService extends Service {
    public static final String ACTION_CYCLING = "net.saddlequest.app.ride.CYCLING";
    public static final String ACTION_NOT_CYCLING = "net.saddlequest.app.ride.NOT_CYCLING";
    public static final String ACTION_VEHICLE = "net.saddlequest.app.ride.VEHICLE";
    public static final String ACTION_NOT_VEHICLE = "net.saddlequest.app.ride.NOT_VEHICLE";
    public static final String ACTION_STOP = "net.saddlequest.app.ride.STOP";
    public static final String ACTION_PAUSE = "net.saddlequest.app.ride.PAUSE";
    /** Am ACTION_STOP: vom Nutzer beendet (Standard) → Spur nicht kappen, nie schweigen. */
    public static final String EXTRA_MANUAL = "manual";
    /** Pause von Hand beenden (Dialog „Fahrt läuft“). */
    public static final String ACTION_RESUME = "net.saddlequest.app.ride.RESUME";
    /** Nur aufs Ende prüfen (beim Öffnen der App). */
    public static final String ACTION_CHECK = "net.saddlequest.app.ride.CHECK";

    private static final long WATCHDOG_MS = 30_000L;
    private static volatile boolean running;
    private static volatile boolean paused;
    /** Stiller Prüflauf: Erkennung meldet Radfahren, das GPS muss es noch bestätigen. */
    private static volatile boolean probing;
    /** Letzter verworfener Prüflauf (Sperre gegen ständiges Neustarten beim Gehen). */
    private static volatile long probeFailedAt;
    private int probeHits;

    private final List<AutoRide.Point> points = new ArrayList<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private FusedLocationProviderClient fused;
    private long startedAt;
    /** Zuletzt Rad gefahren laut Erkennung oder in Bewegung laut GPS (nicht im Auto). */
    private long lastActive;
    private long vehicleSince;
    private boolean inVehicle;
    private boolean finished;
    private long lastPersist;
    /** 0 = nicht pausiert. */
    private long pausedAt;
    private AutoRide.Point pauseAnchor;
    private long askedPauseAt;
    /** Bezugspunkt, um Bewegung aus der Ortsveränderung zu erkennen. */
    private AutoRide.Point moveRef;
    /** Höhe laut Barometer (Standardatmosphäre, geglättet), NaN ohne Sensor. */
    private double baroAlt = Double.NaN;
    private SensorManager sensors;
    private final SensorEventListener baroListener = new SensorEventListener() {
        @Override
        public void onSensorChanged(SensorEvent e) {
            double alt = SensorManager.getAltitude(SensorManager.PRESSURE_STANDARD_ATMOSPHERE, e.values[0]);
            // Leicht glätten: Der Sensor rauscht um ±0,5 m.
            baroAlt = Double.isNaN(baroAlt) ? alt : baroAlt + 0.2 * (alt - baroAlt);
        }

        @Override
        public void onAccuracyChanged(Sensor sensor, int accuracy) {
        }
    };

    private final LocationCallback callback = new LocationCallback() {
        @Override
        public void onLocationResult(LocationResult result) {
            record(result.getLocations());
        }
    };

    private final Runnable watchdog = new Runnable() {
        @Override
        public void run() {
            if (finished) return;
            // Hat der Nutzer inzwischen von Hand die Aufnahme gestartet? Dann gilt die.
            if (RideTransitionReceiver.manualRecordingActive(RideRecorderService.this)) {
                finish(false);
                return;
            }
            checkEnd(System.currentTimeMillis());
            if (!finished) handler.postDelayed(this, WATCHDOG_MS);
        }
    };

    public static boolean isRunning() {
        return running;
    }

    public static boolean isPaused() {
        return running && paused;
    }

    /** Läuft eine bestätigte Fahrt (nicht nur der stille Prüflauf)? */
    public static boolean isRecording() {
        return running && !probing;
    }

    /** Gerade erst ist ein Prüflauf gescheitert: noch keinen neuen starten. */
    static boolean probeCoolingDown() {
        return System.currentTimeMillis() - probeFailedAt < AutoRide.PROBE_COOLDOWN_MS;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        long now = System.currentTimeMillis();
        startedAt = now;
        lastActive = now;
        // Zwischengespeicherte Fahrt (App beendet, Absturz)? Noch nicht vorbei → fortsetzen.
        OpenRide open = OpenRide.load(this);
        long resumePause = 0;
        // Neu erkannt (nichts fortzusetzen): erst still prüfen, ob es wirklich Radtempo ist.
        probing = open == null || open.isOver(now);
        probeHits = 0;
        if (open != null && !open.isOver(now)) {
            points.addAll(open.points);
            startedAt = open.startedAt;
            lastActive = open.lastActive;
            resumePause = open.pausedAt;
        } else if (open != null) {
            conclude(this, open.points, open.lastActive);
            OpenRide.clear(this);
        }
        goForeground();
        startLocation(false);
        startBarometer();
        if (resumePause != 0) enterPause(resumePause);
        handler.postDelayed(watchdog, WATCHDOG_MS);
    }

    private void goForeground() {
        RideNotifications.ensureChannels(this);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(RideNotifications.RECORDING_ID, foregroundNotification(),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
        } else {
            startForeground(RideNotifications.RECORDING_ID, foregroundNotification());
        }
    }

    /** Android verlangt beim Vordergrund-Dienst eine Mitteilung, auch im Prüflauf (dort still, ohne Knöpfe). */
    private android.app.Notification foregroundNotification() {
        return probing ? RideNotifications.probing(this) : RideNotifications.recording(this, false);
    }

    /**
     * Barometer (wie CMAltimeter auf iOS). Die Druckhöhe ist absolut genug, dass sie nach
     * einem Neustart der App ohne Versatz anschließt; aufs GPS-Niveau hebt sie
     * AutoRide.smoothedElevations. Ohne Sensor bleibt die GPS-Höhe.
     */
    private void startBarometer() {
        sensors = (SensorManager) getSystemService(SENSOR_SERVICE);
        Sensor baro = sensors != null ? sensors.getDefaultSensor(Sensor.TYPE_PRESSURE) : null;
        if (baro != null) sensors.registerListener(baroListener, baro, SensorManager.SENSOR_DELAY_NORMAL, 5_000_000);
    }

    private void stopBarometer() {
        if (sensors != null) sensors.unregisterListener(baroListener);
    }

    /** Genau (1 s) beim Fahren, sparsam (~100 m) in der Pause. */
    @SuppressLint("MissingPermission") // nur gestartet, wenn RideDetection.ready() stimmt
    private void startLocation(boolean sparse) {
        if (fused == null) fused = LocationServices.getFusedLocationProviderClient(this);
        fused.removeLocationUpdates(callback);
        LocationRequest request = sparse
                ? new LocationRequest.Builder(Priority.PRIORITY_BALANCED_POWER_ACCURACY, 30_000)
                        .setMinUpdateIntervalMillis(10_000)
                        .setMinUpdateDistanceMeters(50)
                        .build()
                : new LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, 1000)
                        .setMinUpdateIntervalMillis(1000)
                        .setMinUpdateDistanceMeters(0) // auch im Stand Fixes, damit das Ende erkannt wird
                        .build();
        try {
            fused.requestLocationUpdates(request, callback, Looper.getMainLooper());
        } catch (SecurityException e) {
            finish(false);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : null;
        long now = System.currentTimeMillis();
        if (ACTION_STOP.equals(action)) {
            // Im Prüflauf gibt es noch keine Fahrt: still verwerfen.
            if (probing) abandonProbe();
            else finish(true, intent.getBooleanExtra(EXTRA_MANUAL, true));
        } else if (ACTION_PAUSE.equals(action)) {
            if (!finished && pausedAt == 0) {
                enterPause(now);
                persistNow();
            }
        } else if (ACTION_RESUME.equals(action)) {
            if (pausedAt != 0) resumeFromPause();
        } else if (ACTION_CYCLING.equals(action)) {
            lastActive = now;
            if (pausedAt != 0) resumeFromPause();
        } else if (ACTION_VEHICLE.equals(action)) {
            inVehicle = true;
            if (vehicleSince == 0) vehicleSince = now;
        } else if (ACTION_NOT_VEHICLE.equals(action)) {
            inVehicle = false;
            vehicleSince = 0;
        }
        checkEnd(now);
        // Beendet Android den Dienst, setzt die App die Fahrt beim nächsten Öffnen fort (OpenRide).
        return START_NOT_STICKY;
    }

    private void record(List<Location> locations) {
        if (finished) return;
        if (pausedAt != 0) {
            // In der Pause nur schauen, ob man sich weit genug wegbewegt hat.
            for (Location loc : locations) {
                if (pauseAnchor == null || !loc.hasAccuracy() || loc.getAccuracy() > AutoRide.PAUSE_ACCURACY_M) continue;
                AutoRide.Point here = new AutoRide.Point(loc.getLatitude(), loc.getLongitude(), Double.NaN, loc.getTime());
                if (AutoRide.haversineM(pauseAnchor, here) >= AutoRide.RESUME_DISTANCE_M) {
                    resumeFromPause();
                    break;
                }
            }
            checkEnd(System.currentTimeMillis());
            return;
        }
        for (Location loc : locations) {
            if (!loc.hasAccuracy() || loc.getAccuracy() > AutoRide.MAX_ACCURACY_M) continue;
            double ele = Double.NaN;
            if (Build.VERSION.SDK_INT >= 34 && loc.hasMslAltitude()) ele = loc.getMslAltitudeMeters();
            else if (loc.hasAltitude()) ele = loc.getAltitude();
            AutoRide.Point p = new AutoRide.Point(loc.getLatitude(), loc.getLongitude(), ele, loc.getTime(), baroAlt);
            points.add(p);
            // Nur saubere Fixes zählen als Bewegung: In Gebäuden springt GPS und meldet
            // sonst Tempo, obwohl man steht, dann endet die Fahrt nie.
            boolean speedOk = trustedSpeed(loc) && loc.getSpeed() >= AutoRide.MOVING_SPEED_MPS;
            // Zweiter Weg (wie iOS): echte Ortsveränderung gegenüber dem letzten genauen
            // Punkt (≥ 30 s alt), falls das Gerät kein verlässliches Tempo meldet.
            boolean displaced = false;
            double displacedV = -1;
            if (loc.getAccuracy() <= AutoRide.TRUSTED_ACCURACY_M) {
                if (moveRef != null && p.t - moveRef.t >= AutoRide.DISPLACEMENT_MS) {
                    double v = AutoRide.haversineM(moveRef, p) / ((p.t - moveRef.t) / 1000.0);
                    displaced = v >= AutoRide.MOVING_SPEED_MPS;
                    displacedV = v;
                    moveRef = p;
                } else if (moveRef == null) {
                    moveRef = p;
                }
            }
            if ((speedOk || displaced) && !inVehicle) {
                lastActive = Math.max(lastActive, loc.getTime());
            }
            if (probing && !inVehicle) {
                // Radtempo laut GPS: sauberes Tempo je Fix, oder die Ortsveränderung über ≥ 30 s
                // (zählt gleich voll, weil sie über viele Fixes gemittelt ist).
                if (trustedSpeed(loc) && loc.getSpeed() >= AutoRide.PROBE_SPEED_MPS) probeHits++;
                if (displacedV >= AutoRide.PROBE_SPEED_MPS) probeHits = AutoRide.PROBE_FIXES;
                if (probeHits >= AutoRide.PROBE_FIXES) confirmProbe();
            }
        }
        persistIfDue();
        checkEnd(System.currentTimeMillis());
    }

    /** Tempo nur glauben, wenn der Fix genau ist (gleiche Schwellen wie iOS). */
    static boolean trustedSpeed(Location loc) {
        if (!loc.hasSpeed() || !loc.hasAccuracy() || loc.getAccuracy() > AutoRide.TRUSTED_ACCURACY_M) return false;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && loc.hasSpeedAccuracy()) {
            return loc.getSpeedAccuracyMetersPerSecond() <= AutoRide.TRUSTED_SPEED_ACCURACY_MPS;
        }
        // Ältere Geräte ohne Tempo-Genauigkeit: nur sehr genaue Fixes.
        return loc.getAccuracy() <= AutoRide.TRUSTED_ACCURACY_NO_SPEED_ACC_M;
    }

    /** GPS hat Radtempo gezeigt: Aus dem Prüflauf wird eine richtige Fahrt (Punkte bleiben). */
    private void confirmProbe() {
        probing = false;
        probeFailedAt = 0;
        RideNotifications.updateRecording(this, false);
        persistNow();
    }

    /** Kein Radtempo im Prüflauf (Gehen, Einkaufswagen, Fehlalarm): still verwerfen. */
    private void abandonProbe() {
        probeFailedAt = System.currentTimeMillis();
        finish(false);
    }

    private void checkEnd(long now) {
        if (finished) return;
        if (probing) {
            if (now - startedAt >= AutoRide.PROBE_WINDOW_MS) abandonProbe();
            return;
        }
        boolean inCar = vehicleSince != 0 && now - vehicleSince >= AutoRide.AUTOMOTIVE_STOP_MS;
        boolean tooLong = now - startedAt >= AutoRide.MAX_DURATION_MS + AutoRide.MAX_PAUSE_MS;
        if (inCar || tooLong) {
            finish(true);
            return;
        }
        if (pausedAt != 0) {
            if (now - pausedAt >= AutoRide.MAX_PAUSE_MS) finish(true);
            return;
        }
        long idle = now - lastActive;
        if (idle >= AutoRide.AUTO_END_AFTER_MS) {
            finish(true);
        } else if (idle >= AutoRide.STOP_AFTER_MS) {
            if (askedPauseAt == 0) {
                askedPauseAt = now;
                RideNotifications.askPause(this);
            }
        } else if (askedPauseAt != 0) {
            // Weitergefahren, bevor jemand geantwortet hat: Frage zurückziehen.
            askedPauseAt = 0;
            RideNotifications.clearPauseQuestion(this);
        }
    }

    private void enterPause(long since) {
        pausedAt = since;
        paused = true;
        askedPauseAt = 0;
        pauseAnchor = points.isEmpty() ? null : points.get(points.size() - 1);
        RideNotifications.clearPauseQuestion(this);
        RideNotifications.updateRecording(this, true);
        // Sparsam orten: reicht, um „losgefahren“ zu erkennen.
        startLocation(true);
    }

    private void resumeFromPause() {
        pausedAt = 0;
        paused = false;
        pauseAnchor = null;
        lastActive = System.currentTimeMillis();
        startLocation(false);
        RideNotifications.updateRecording(this, false);
        persistNow();
    }

    private void persistNow() {
        lastPersist = 0;
        persistIfDue();
    }

    /** Höchstens alle 15 s schreiben (wie iOS): genug, dass beim Beenden der App fast nichts fehlt. */
    private void persistIfDue() {
        long now = System.currentTimeMillis();
        // Im Prüflauf nichts speichern: Nach einem Neustart soll daraus keine Fahrt werden.
        if (finished || probing || now - lastPersist < AutoRide.PERSIST_EVERY_MS) return;
        lastPersist = now;
        OpenRide.save(this, points, startedAt, lastActive, pausedAt);
    }

    /** Aufzeichnung beenden; evaluate=false verwirft sie still (z. B. Handaufnahme läuft). */
    private void finish(boolean evaluate) {
        finish(evaluate, false);
    }

    private void finish(boolean evaluate, boolean manual) {
        if (finished) return;
        finished = true;
        handler.removeCallbacks(watchdog);
        if (fused != null) fused.removeLocationUpdates(callback);
        RideNotifications.clearPauseQuestion(this);
        OpenRide.clear(this);
        stopBarometer();
        if (evaluate) conclude(this, points, lastActive, manual);
        points.clear();
        stopForeground(true);
        stopSelf();
    }

    /** Spur prüfen und je nach Ergebnis „Fahrt speichern?“ oder „Fahrt zu kurz“ melden. */
    static void conclude(Context context, List<AutoRide.Point> points, long lastActive) {
        conclude(context, points, lastActive, false);
    }

    static void conclude(Context context, List<AutoRide.Point> points, long lastActive, boolean manual) {
        // Wartezeit am Ende (Stehen, Auto) abschneiden: Die Fahrt endet mit der letzten Bewegung.
        // Von Hand beendet: alles nehmen (Herumstehen zählt ohnehin nicht als Fahrzeit).
        List<AutoRide.Point> track = manual ? new ArrayList<>(points) : AutoRide.trimAfter(points, lastActive);
        AutoRide.Verdict v = AutoRide.evaluate(track);
        if (v.kind == AutoRide.Kind.RIDE) {
            PendingRides.Ride ride = PendingRides.create(track, v.distanceM);
            PendingRides.save(context, ride);
            RideNotifications.announce(context, ride);
        } else if (v.kind == AutoRide.Kind.TOO_SHORT) {
            RideNotifications.tooShort(context, v.durationMs, v.distanceM);
        } else if (v.kind == AutoRide.Kind.NOT_CYCLING) {
            RideNotifications.info(context, "Keine Radfahrt erkannt", Math.round(v.durationMs / 60_000.0)
                    + " min mit Ø " + Math.round(v.avgKmh) + " km/h. Gespeichert werden Fahrten mit Ø "
                    + Math.round(AutoRide.MIN_AVG_KMH) + "–" + Math.round(AutoRide.MAX_AVG_KMH) + " km/h.");
        } else if (manual) {
            // Von Hand beendet: nie schweigen, sonst wirkt es wie ein Fehler.
            RideNotifications.info(context, "Keine Fahrt gespeichert",
                    "Es kamen zu wenige GPS-Punkte zusammen (" + track.size() + ").");
        }
    }

    /**
     * Beim Öffnen der App (und nach dem Neustart): Liegt noch eine zwischengespeicherte
     * Fahrt herum, ohne dass aufgezeichnet wird? Vorbei → abschließen; sonst und wenn
     * canResume → Aufzeichnung fortsetzen (Vordergrund-Dienst nur aus der offenen App).
     */
    public static void restoreOpenRide(Context context, boolean canResume) {
        if (running) return;
        OpenRide open = OpenRide.load(context);
        if (open == null) return;
        if (!open.isOver(System.currentTimeMillis()) && canResume && RideDetection.ready(context)) {
            try {
                ContextCompat.startForegroundService(context,
                        new Intent(context, RideRecorderService.class).setAction(ACTION_CHECK));
                return; // onCreate übernimmt den Zwischenstand
            } catch (RuntimeException ignored) {
                // nicht erlaubt: dann eben abschließen
            }
        }
        conclude(context, open.points, open.lastActive);
        OpenRide.clear(context);
    }

    @Override
    public void onDestroy() {
        stopBarometer();
        running = false;
        paused = false;
        probing = false;
        handler.removeCallbacks(watchdog);
        if (fused != null) fused.removeLocationUpdates(callback);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
