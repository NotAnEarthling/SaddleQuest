package net.saddlequest.app.ride;

import android.content.Context;
import android.webkit.CookieManager;

import net.saddlequest.app.widget.BaseWidgetProvider;
import net.saddlequest.app.workshop.WorkshopReminders;
import net.saddlequest.app.widget.WidgetData;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/**
 * Lädt freigegebene Fahrten als GPX an POST /api/me/rides hoch, mit dem Login-Cookie
 * des App-WebViews (wie die Widgets, WidgetData). Keine Server-Änderung nötig.
 *
 * Klappt der Upload nicht (offline, Login abgelaufen), bleibt die Fahrt freigegeben
 * liegen und geht beim nächsten Öffnen der App raus. Kam sie doch schon an, meldet der
 * Server beim zweiten Versuch 409 (Dublette) und die Fahrt wird nur noch weggeräumt.
 */
public final class RideUploader {
    /** Der Server rechnet Untergrund und Höhe nach, das dauert auf dem Pi. */
    private static final int READ_TIMEOUT_MS = 50_000;

    private RideUploader() {
    }

    /** Auf dem Main-Thread holen (CookieManager), dann an upload() geben. */
    public static String sessionCookie() {
        try {
            String c = CookieManager.getInstance().getCookie(WidgetData.ORIGIN);
            return c != null && c.contains("sq_session=") ? c : null;
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * Netz, also NICHT auf dem Main-Thread. quiet: Fehler, nach denen die Fahrt weiter
     * wartet, nicht melden (Wiederholung beim Öffnen der App).
     */
    public static void upload(Context context, PendingRides.Ride ride, String cookie, boolean quiet) {
        if (cookie == null) {
            if (!quiet) RideNotifications.info(context, "Fahrt wartet",
                    "Öffne die SaddleQuest-App und melde dich an, dann wird die Fahrt gespeichert.");
            return;
        }
        String boundary = "sq-" + UUID.randomUUID();
        // Erst beim Hochladen holen: Uhren gleichen ihre Werte oft erst Minuten nach der Fahrt ab.
        HealthData.Series health = HealthData.series(context, ride.start(),
                ride.points.isEmpty() ? ride.start() : ride.points.get(ride.points.size() - 1).t);
        byte[] gpx = AutoRide.gpx(ride.points, health.hr, health.power).getBytes(StandardCharsets.UTF_8);
        HttpURLConnection c = null;
        int code;
        String body = "";
        try {
            c = (HttpURLConnection) new URL(WidgetData.ORIGIN + "/api/me/rides").openConnection();
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setConnectTimeout(15_000);
            c.setReadTimeout(READ_TIMEOUT_MS);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Cookie", cookie);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
            try (OutputStream out = c.getOutputStream()) {
                out.write(("--" + boundary + "\r\n"
                        + "Content-Disposition: form-data; name=\"file\"; filename=\""
                        + AutoRide.filename(ride.start()) + "\"\r\n"
                        + "Content-Type: application/gpx+xml\r\n\r\n").getBytes(StandardCharsets.UTF_8));
                out.write(gpx);
                out.write(("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8));
            }
            code = c.getResponseCode();
            body = readBody(c, code);
        } catch (Exception e) {
            if (!quiet) RideNotifications.info(context, "Fahrt wartet",
                    "Keine Verbindung zu saddlequest.de. Sie wird beim nächsten Öffnen der App gespeichert.");
            return;
        } finally {
            if (c != null) c.disconnect();
        }

        if (code >= 200 && code < 300) {
            PendingRides.remove(context, ride.id);
            BaseWidgetProvider.refreshAll(context);
            // Die neue Fahrt kann ein Verschleißteil fällig machen (Werkstatt-Erinnerung).
            WorkshopReminders.checkAsync(context);
            // Wie iOS: sagen, ob der Puls mitkam, und wenn er zu selten war, warum nicht.
            AutoRide.HrStatus hr = AutoRide.hrStatus(ride.points, health.hr);
            String msg = ride.summary()
                    + (hr == AutoRide.HrStatus.OK ? " · mit Puls ❤"
                    : hr == AutoRide.HrStatus.SPARSE
                    ? "\nPuls zu selten gemessen, zählt als GPS-Fahrt. Tipp: Training auf der Uhr starten." : "");
            RideNotifications.info(context, "Fahrt gespeichert ✓", msg);
        } else if (code == 409) {
            PendingRides.remove(context, ride.id);
        } else if (code == 422) {
            PendingRides.remove(context, ride.id);
            RideNotifications.info(context, "Fahrt nicht gespeichert", detail(body));
        } else if (!quiet) {
            String why = code == 401 ? "Anmeldung abgelaufen. Öffne die App und melde dich an."
                    : code == 403 ? "Öffne die App, dort wartet etwas auf dich."
                    : "saddlequest.de antwortet mit " + code + ".";
            RideNotifications.info(context, "Fahrt wartet", why + " Sie wird beim nächsten Öffnen der App gespeichert.");
        }
    }

    /** detail = {code, message[, params]} (routes/common.py: _api_error) */
    private static String detail(String body) {
        try {
            String m = new JSONObject(body).getJSONObject("detail").optString("message", "");
            if (!m.isEmpty()) return m;
        } catch (Exception ignored) {
            // kein JSON
        }
        return "Der Server hat die Fahrt nicht angenommen.";
    }

    private static String readBody(HttpURLConnection c, int code) {
        try (InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream()) {
            if (in == null) return "";
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) != -1 && out.size() < 64 * 1024) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } catch (Exception e) {
            return "";
        }
    }
}
