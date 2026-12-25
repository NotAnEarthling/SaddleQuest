package net.saddlequest.app.ride;

import android.content.Context;
import android.os.Build;

import androidx.health.connect.client.HealthConnectClient;
import androidx.health.connect.client.records.HeartRateRecord;
import androidx.health.connect.client.records.PowerRecord;
import androidx.health.connect.client.request.ReadRecordsRequest;
import androidx.health.connect.client.response.ReadRecordsResponse;
import androidx.health.connect.client.time.TimeRangeFilter;

import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import kotlin.coroutines.EmptyCoroutineContext;
import kotlin.jvm.JvmClassMappingKt;
import kotlinx.coroutines.BuildersKt;

/**
 * Puls und Leistung aus Health Connect für eine automatisch erkannte Fahrt (Gegenstück zu
 * WatchData.swift, das Apple Health liest). Bewusst NUR über diese Sammelstelle, egal von
 * welcher Quelle, ohne Hersteller-APIs: So funktionieren alle Uhren und Ringe, deren App
 * nach Health Connect schreibt (Wunsch des Nutzers 19.12.2026); hängt man die Werte ans GPX, wertet der Server die
 * Fahrt als Pulsfahrt und prüft Zonen-Quests echt.
 *
 * Dicht genug ist der Puls nur, wenn die Uhr ein Training aufzeichnet. Ohne Training misst
 * sie nur alle paar Minuten; dann lassen wir den Puls weg (AutoRide.MIN_HR_COVERAGE).
 *
 * Health Connect ist eine Kotlin-Bibliothek mit suspend-Funktionen; hier aus Java per
 * runBlocking aufgerufen, darum NUR auf Hintergrund-Threads (Upload).
 */
public final class HealthData {
    public static final String PROVIDER = "com.google.android.apps.healthdata";
    public static final String READ_HEART_RATE = "android.permission.health.READ_HEART_RATE";
    public static final String READ_POWER = "android.permission.health.READ_POWER";

    private HealthData() {
    }

    /** Die beiden Lese-Berechtigungen, die die App erfragt. */
    public static Set<String> permissions() {
        Set<String> p = new HashSet<>();
        p.add(READ_HEART_RATE);
        p.add(READ_POWER);
        return p;
    }

    /** Health Connect installiert und nutzbar? (Android 9+, auf Android 14+ im System.) */
    public static boolean available(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.P) return false;
        try {
            return HealthConnectClient.getSdkStatus(context, PROVIDER) == HealthConnectClient.SDK_AVAILABLE;
        } catch (Throwable t) {
            return false;
        }
    }

    /** Schon erlaubt? Nur auf Hintergrund-Threads aufrufen. */
    public static Set<String> granted(Context context) {
        if (!available(context)) return Collections.emptySet();
        try {
            HealthConnectClient client = HealthConnectClient.getOrCreate(context, PROVIDER);
            Set<String> g = BuildersKt.runBlocking(EmptyCoroutineContext.INSTANCE,
                    (scope, cont) -> client.getPermissionController().getGrantedPermissions(cont));
            return g != null ? g : Collections.emptySet();
        } catch (Throwable t) {
            return Collections.emptySet();
        }
    }

    /** Zeitlich sortierte Werte (t in ms, v = bpm bzw. Watt). */
    public static final class Series {
        public final List<AutoRide.Sample> hr = new ArrayList<>();
        public final List<AutoRide.Sample> power = new ArrayList<>();
    }

    /**
     * Puls und Leistung im Zeitraum der Fahrt (±60 s, wie iOS). Leer, wenn Health Connect
     * fehlt oder nicht erlaubt ist. Netzfrei, aber blockierend: nur im Hintergrund.
     */
    public static Series series(Context context, long startMs, long endMs) {
        Series s = new Series();
        if (!available(context)) return s;
        Set<String> granted = granted(context);
        HealthConnectClient client;
        try {
            client = HealthConnectClient.getOrCreate(context, PROVIDER);
        } catch (Throwable t) {
            return s;
        }
        TimeRangeFilter range = TimeRangeFilter.between(
                Instant.ofEpochMilli(startMs - 60_000L), Instant.ofEpochMilli(endMs + 60_000L));
        if (granted.contains(READ_HEART_RATE)) {
            for (HeartRateRecord r : read(client, HeartRateRecord.class, range)) {
                for (HeartRateRecord.Sample x : r.getSamples()) {
                    s.hr.add(new AutoRide.Sample(x.getTime().toEpochMilli(), x.getBeatsPerMinute()));
                }
            }
        }
        if (granted.contains(READ_POWER)) {
            for (PowerRecord r : read(client, PowerRecord.class, range)) {
                for (PowerRecord.Sample x : r.getSamples()) {
                    s.power.add(new AutoRide.Sample(x.getTime().toEpochMilli(), x.getPower().getWatts()));
                }
            }
        }
        Collections.sort(s.hr, (a, b) -> Long.compare(a.t, b.t));
        Collections.sort(s.power, (a, b) -> Long.compare(a.t, b.t));
        return s;
    }

    private static <T extends androidx.health.connect.client.records.Record> List<T> read(
            HealthConnectClient client, Class<T> type, TimeRangeFilter range) {
        List<T> out = new ArrayList<>();
        String pageToken = null;
        try {
            do {
                ReadRecordsRequest<T> req = new ReadRecordsRequest<>(JvmClassMappingKt.getKotlinClass(type), range,
                        Collections.emptySet(), true, 1000, pageToken);
                ReadRecordsResponse<T> resp = BuildersKt.runBlocking(EmptyCoroutineContext.INSTANCE,
                        (scope, cont) -> client.readRecords(req, cont));
                out.addAll(resp.getRecords());
                pageToken = resp.getPageToken();
            } while (pageToken != null && !pageToken.isEmpty() && out.size() < 20_000);
        } catch (Throwable t) {
            // Nicht erlaubt, Health Connect beschäftigt o. Ä.: dann ohne diese Werte.
        }
        return out;
    }
}
