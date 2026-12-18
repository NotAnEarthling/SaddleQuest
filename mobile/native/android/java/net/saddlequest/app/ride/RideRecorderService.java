package net.saddlequest.app.ride;

import android.annotation.SuppressLint;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationCallback;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;

import java.util.ArrayList;
import java.util.List;

/**
 * Zeichnet eine erkannte Fahrt per GPS auf (Vordergrund-Dienst mit Mitteilung
 * „Fahrt wird aufgezeichnet“, die Android dafür vorschreibt).
 *
 * Ende wie in der iOS-App (RideDetector.swift): fünf Minuten ohne Bewegung, drei
 * Minuten im Auto/Zug oder nach acht Stunden. Hält die Aufzeichnung den Grenzen in
 * AutoRide stand, kommt „Fahrt speichern?“; war sie zu kurz, der Hinweis „Fahrt zu
 * kurz“. Hochgeladen wird erst nach dem Ja (RideActionReceiver / MainActivity).
 *
 * Die erste Minute einer Fahrt fehlt meist: So lange braucht die Erkennung.
 */
public class RideRecorderService extends Service {
    public static final String ACTION_CYCLING = "net.saddlequest.app.ride.CYCLING";
    public static final String ACTION_NOT_CYCLING = "net.saddlequest.app.ride.NOT_CYCLING";
    public static final String ACTION_VEHICLE = "net.saddlequest.app.ride.VEHICLE";
    public static final String ACTION_NOT_VEHICLE = "net.saddlequest.app.ride.NOT_VEHICLE";
    public static final String ACTION_STOP = "net.saddlequest.app.ride.STOP";
    /** Nur aufs Ende prüfen (beim Öffnen der App). */
    public static final String ACTION_CHECK = "net.saddlequest.app.ride.CHECK";

    private static final long WATCHDOG_MS = 30_000L;
    private static volatile boolean running;

    private final List<AutoRide.Point> points = new ArrayList<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private FusedLocationProviderClient fused;
    private long startedAt;
    /** Zuletzt Rad gefahren laut Erkennung oder in Bewegung laut GPS (nicht im Auto). */
    private long lastActive;
    private long vehicleSince;
    private boolean inVehicle;
    private boolean finished;

    private final LocationCallback callback = new LocationCallback() {
        @Override
        public void onLocationResult(LocationResult result) {
            for (Location loc : result.getLocations()) record(loc);
            checkEnd(System.currentTimeMillis());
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

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        long now = System.currentTimeMillis();
        startedAt = now;
        lastActive = now;
        goForeground();
        startLocation();
        handler.postDelayed(watchdog, WATCHDOG_MS);
    }

    private void goForeground() {
        RideNotifications.ensureChannels(this);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(RideNotifications.RECORDING_ID, RideNotifications.recording(this),
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
        } else {
            startForeground(RideNotifications.RECORDING_ID, RideNotifications.recording(this));
        }
    }

    @SuppressLint("MissingPermission") // nur gestartet, wenn RideDetection.ready() stimmt
    private void startLocation() {
        fused = LocationServices.getFusedLocationProviderClient(this);
        LocationRequest request = new LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, 1000)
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
            finish(true);
        } else if (ACTION_CYCLING.equals(action)) {
            lastActive = now;
        } else if (ACTION_VEHICLE.equals(action)) {
            inVehicle = true;
            if (vehicleSince == 0) vehicleSince = now;
        } else if (ACTION_NOT_VEHICLE.equals(action)) {
            inVehicle = false;
            vehicleSince = 0;
        }
        checkEnd(now);
        // Hat Android den Dienst beendet, ist die Fahrt verloren; kein Neustart mit leerer Spur.
        return START_NOT_STICKY;
    }

    private void record(Location loc) {
        if (!loc.hasAccuracy() || loc.getAccuracy() > AutoRide.MAX_ACCURACY_M) return;
        double ele = Double.NaN;
        if (Build.VERSION.SDK_INT >= 34 && loc.hasMslAltitude()) ele = loc.getMslAltitudeMeters();
        else if (loc.hasAltitude()) ele = loc.getAltitude();
        points.add(new AutoRide.Point(loc.getLatitude(), loc.getLongitude(), ele, loc.getTime()));
        // Nur saubere Fixes zählen als Bewegung: In Gebäuden springt GPS und meldet sonst
        // Tempo, obwohl man steht, dann endet die Fahrt nie (iOS, 18.12.2026: GPS-Anzeige blieb an).
        if (trustedSpeed(loc) && loc.getSpeed() >= AutoRide.MOVING_SPEED_MPS && !inVehicle) {
            lastActive = Math.max(lastActive, loc.getTime());
        }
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

    private void checkEnd(long now) {
        if (finished) return;
        boolean idle = now - lastActive >= AutoRide.STOP_AFTER_MS;
        boolean inCar = vehicleSince != 0 && now - vehicleSince >= AutoRide.AUTOMOTIVE_STOP_MS;
        boolean tooLong = now - startedAt >= AutoRide.MAX_DURATION_MS;
        if (idle || inCar || tooLong) finish(true);
    }

    /** Aufzeichnung beenden; evaluate=false verwirft sie still (z. B. Handaufnahme läuft). */
    private void finish(boolean evaluate) {
        if (finished) return;
        finished = true;
        handler.removeCallbacks(watchdog);
        if (fused != null) fused.removeLocationUpdates(callback);

        if (evaluate) {
            // Wartezeit am Ende (Stehen, Auto) abschneiden: Die Fahrt endet mit der letzten Bewegung.
            List<AutoRide.Point> track = AutoRide.trimAfter(points, lastActive);
            AutoRide.Verdict v = AutoRide.evaluate(track);
            if (v.kind == AutoRide.Kind.RIDE) {
                PendingRides.Ride ride = PendingRides.create(track, v.distanceM);
                PendingRides.save(this, ride);
                RideNotifications.announce(this, ride);
            } else if (v.kind == AutoRide.Kind.TOO_SHORT) {
                RideNotifications.tooShort(this, v.durationMs, v.distanceM);
            }
        }
        points.clear();
        stopForeground(true);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        running = false;
        handler.removeCallbacks(watchdog);
        if (fused != null) fused.removeLocationUpdates(callback);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
