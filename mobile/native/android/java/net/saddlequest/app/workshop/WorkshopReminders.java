package net.saddlequest.app.workshop;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import net.saddlequest.app.R;
import net.saddlequest.app.ride.RideUploader;
import net.saddlequest.app.widget.WidgetData;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Calendar;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * Werkstatt-Erinnerungen aufs Handy (Werkstatt-Ausbau 27.12.2026), Gegenstück zur
 * iOS-App (ios/Sources/SaddleQuest/WorkshopReminders.swift).
 *
 * Kein Push-Dienst (kein Firebase): Die App fragt selbst GET /api/me/workshop/reminders ab
 * und zeigt eine LOKALE Mitteilung — nach jeder hochgeladenen Fahrt, wenn man die App
 * verlässt, und alle ~6 Stunden per JobScheduler (überlebt Neustarts). Jede Aufgabe
 * meldet sich höchstens zweimal: bei „fällig“ und bei „überfällig“ (Schlüssel vom Server,
 * core/maintenance.reminder_key). Zwischen 21 und 8 Uhr wird nichts gemeldet; der nächste
 * Abruf danach holt es nach.
 */
public final class WorkshopReminders {
    public static final String EXTRA_PATH = "sq_open_path";
    static final String CHANNEL = "sq_workshop";
    private static final int NOTIFICATION_ID = 7201;
    private static final int JOB_ID = 7202;
    private static final long PERIOD_MS = 6L * 3600_000L;
    private static final String PREFS = "sq_workshop";
    private static final String KEY_SEEN = "notified";
    /** Etwas wäre zu melden, aber Mitteilungen sind aus: Die App fragt einmal nach. */
    private static final String KEY_WANTS_PERMISSION = "wants_permission";
    private static final String KEY_ASKED = "permission_asked";
    private static final int QUIET_FROM = 21;
    private static final int QUIET_UNTIL = 8;
    private static final int TIMEOUT_MS = 30_000;
    private static final int MAX_BYTES = 256 * 1024;
    private static final int ACCENT = 0xFFB16BFF; // Neon-Lila wie im Spiel

    private WorkshopReminders() {
    }

    /** Regelmäßigen Abruf anmelden (idempotent: ein schon angemeldeter Job bleibt). */
    public static void schedule(Context context) {
        JobScheduler js = (JobScheduler) context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (js == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N && js.getPendingJob(JOB_ID) != null) return;
        JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(context, WorkshopRefreshJob.class))
                .setPeriodic(PERIOD_MS)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build();
        try {
            js.schedule(job);
        } catch (RuntimeException ignored) {
            // z. B. zu viele Jobs: dann eben nur nach Fahrten und beim Verlassen der App.
        }
    }

    /** Im Hintergrund-Thread prüfen (für Aufrufer auf dem Main-Thread). */
    public static void checkAsync(Context context) {
        final Context app = context.getApplicationContext();
        new Thread(() -> check(app), "sq-workshop-check").start();
    }

    /** Netz, also NICHT auf dem Main-Thread. Gibt true zurück, wenn der Abruf geklappt hat. */
    public static boolean check(Context context) {
        String cookie = RideUploader.sessionCookie();
        if (cookie == null) return true; // nicht angemeldet: nichts zu tun
        JSONObject state;
        try {
            state = fetch(cookie);
        } catch (Exception e) {
            return false;
        }
        JSONArray items = state.optJSONArray("items");
        Set<String> current = new HashSet<>();
        if (items != null) {
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.optJSONObject(i);
                if (item != null) current.add(item.optString("key"));
            }
        }
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        // Vergessen, was nicht mehr fällig ist; kommt es wieder, hat es einen neuen Schlüssel.
        Set<String> seen = new HashSet<>(prefs.getStringSet(KEY_SEEN, new HashSet<>()));
        seen.retainAll(current);
        Set<String> fresh = new HashSet<>(current);
        fresh.removeAll(seen);
        String title = state.isNull("title") ? null : state.optString("title", null);
        String body = state.isNull("body") ? null : state.optString("body", null);
        if (!state.optBoolean("enabled", false) || fresh.isEmpty() || title == null || body == null) {
            prefs.edit().putStringSet(KEY_SEEN, seen).apply();
            return true;
        }
        // Ohne Erlaubnis nichts als gemeldet merken; die App fragt beim Öffnen einmal.
        if (!NotificationManagerCompat.from(context).areNotificationsEnabled()) {
            prefs.edit().putStringSet(KEY_SEEN, seen).putBoolean(KEY_WANTS_PERMISSION, true).apply();
            return true;
        }
        // Nachts nicht stören: der nächste Abruf ab 8 Uhr holt es nach.
        if (quietNow()) {
            prefs.edit().putStringSet(KEY_SEEN, seen).apply();
            return true;
        }
        String path = state.isNull("path") ? null : state.optString("path", null);
        if (post(context, title, body, path)) {
            prefs.edit().putStringSet(KEY_SEEN, current).apply();
        }
        return true;
    }

    /**
     * Soll die App jetzt (einmalig) um die Mitteilungs-Erlaubnis bitten? Nur, wenn in der
     * Werkstatt wirklich etwas fällig war (wie iOS). Merkt sich die Frage.
     */
    public static boolean takePermissionRequest(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (!prefs.getBoolean(KEY_WANTS_PERMISSION, false) || prefs.getBoolean(KEY_ASKED, false)) return false;
        prefs.edit().putBoolean(KEY_ASKED, true).apply();
        return true;
    }

    private static boolean quietNow() {
        int hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        return hour >= QUIET_FROM || hour < QUIET_UNTIL;
    }

    private static boolean post(Context context, String title, String body, String path) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationManager nm = context.getSystemService(NotificationManager.class);
            if (nm != null) {
                NotificationChannel ch = new NotificationChannel(CHANNEL, "Werkstatt",
                        NotificationManager.IMPORTANCE_DEFAULT);
                ch.setDescription("Erinnert, wenn am Rad eine Wartung fällig wird.");
                nm.createNotificationChannel(ch);
            }
        }
        Intent open = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (open == null) open = new Intent();
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (path != null && path.startsWith("/")) open.putExtra(EXTRA_PATH, path);
        PendingIntent tap = PendingIntent.getActivity(context, NOTIFICATION_ID, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String first = body.contains("\n") ? body.substring(0, body.indexOf('\n')) : body;
        try {
            NotificationManagerCompat.from(context).notify(NOTIFICATION_ID,
                    new NotificationCompat.Builder(context, CHANNEL)
                            .setSmallIcon(R.drawable.sq_ride_notify)
                            .setColor(ACCENT)
                            .setContentTitle(title)
                            .setContentText(first)
                            .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
                            .setAutoCancel(true)
                            .setContentIntent(tap)
                            .build());
            return true;
        } catch (SecurityException e) {
            return false; // Mitteilungen verboten (Android 13+)
        }
    }

    private static JSONObject fetch(String cookie) throws Exception {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(WidgetData.ORIGIN + "/api/me/workshop/reminders").openConnection();
            c.setConnectTimeout(TIMEOUT_MS);
            c.setReadTimeout(TIMEOUT_MS);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Cookie", cookie);
            c.setRequestProperty("Accept", "application/json");
            // Texte in der Sprache des Handys (de/en, Standard de).
            c.setRequestProperty("Accept-Language", Locale.getDefault().toLanguageTag());
            if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) != -1) {
                    out.write(buf, 0, n);
                    if (out.size() > MAX_BYTES) throw new Exception("Antwort zu groß");
                }
                return new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            if (c != null) c.disconnect();
        }
    }
}
