package net.saddlequest.app.widget;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Daten für die Home-Widgets: Level/XP und die aktuellen Quests des angemeldeten Nutzers.
 *
 * Login: Die App ist ein WebView auf https://saddlequest.de. Das Widget schickt dasselbe
 * Sitzungs-Cookie mit, das der WebView nach dem Anmelden hält (Android-CookieManager, im
 * selben App-Prozess). Es gibt keinen eigenen Widget-Schlüssel und keinen öffentlichen
 * Feed: jeder Nutzer sieht automatisch seine eigenen Daten. Dieselben Endpunkte wie die
 * iOS-App (ios/Sources/SaddleQuestShared/API.swift): /auth/me, /me/status, /me/quests/today.
 *
 * Der letzte gute Stand liegt als JSON in privaten SharedPreferences, damit das Widget
 * bei fehlendem Netz den alten Stand zeigt statt leer zu werden.
 */
public final class WidgetData {
    public static final String ORIGIN = "https://saddlequest.de";
    private static final String API = ORIGIN + "/api";
    private static final String PREFS = "sq_widget";
    private static final String KEY_SNAPSHOT = "snapshot";
    private static final String KEY_ERROR = "error";
    private static final int TIMEOUT_MS = 10_000;

    /** Eine Quest, so knapp wie das Widget sie zeigt. */
    public static final class Quest {
        public final String kind;   // Heute, Woche, Erkundung, Kampagne
        public final String title;
        public final String meta;
        public final boolean done;

        Quest(String kind, String title, String meta, boolean done) {
            this.kind = kind;
            this.title = title;
            this.meta = meta;
            this.done = done;
        }
    }

    /** Was die Widgets anzeigen. */
    public static final class Snapshot {
        public String username = "";
        public int level;
        public double xpIntoLevel;
        public double xpForNextLevel;
        public final java.util.List<Quest> quests = new java.util.ArrayList<>();
        public long fetchedAt;

        public int progressPercent() {
            if (xpForNextLevel <= 0) return 0;
            return (int) Math.round(Math.max(0, Math.min(1, xpIntoLevel / xpForNextLevel)) * 100);
        }

        public int openQuests() {
            int n = 0;
            for (Quest q : quests) if (!q.done) n++;
            return n;
        }
    }

    /** Fehler, die das Widget dem Nutzer in Worten zeigt. */
    public static final class WidgetException extends Exception {
        WidgetException(String message) {
            super(message);
        }
    }

    private WidgetData() {
    }

    /** Lädt frisch vom Server (Netz, also NICHT auf dem Main-Thread) und speichert den Stand. */
    public static Snapshot refresh(Context context, String cookie) throws WidgetException {
        if (cookie == null || !cookie.contains("sq_session=")) {
            throw new WidgetException("Öffne die SaddleQuest-App und melde dich an.");
        }
        JSONObject me = getJson("/auth/me", cookie);
        JSONObject status = getJson("/me/status", cookie);
        JSONObject quests = null;
        try {
            quests = getJson("/me/quests/today", cookie);
        } catch (WidgetException e) {
            // Quests hängen an Wetter/OSM und dauern manchmal länger: Level zeigen wir trotzdem.
        }
        Snapshot s = parse(me, status, quests);
        s.fetchedAt = System.currentTimeMillis();
        prefs(context).edit()
                .putString(KEY_SNAPSHOT, toJson(me, status, quests, s.fetchedAt).toString())
                .remove(KEY_ERROR)
                .apply();
        return s;
    }

    /** Der zuletzt gespeicherte Stand, oder null. */
    public static Snapshot cached(Context context) {
        String raw = prefs(context).getString(KEY_SNAPSHOT, null);
        if (raw == null) return null;
        try {
            JSONObject o = new JSONObject(raw);
            Snapshot s = parse(o.getJSONObject("me"), o.getJSONObject("status"), o.optJSONObject("quests"));
            s.fetchedAt = o.optLong("fetchedAt");
            return s;
        } catch (Exception e) {
            return null;
        }
    }

    public static void saveError(Context context, String message) {
        prefs(context).edit().putString(KEY_ERROR, message).apply();
    }

    public static String lastError(Context context) {
        return prefs(context).getString(KEY_ERROR, null);
    }

    /** Abmelden in der App: alten Stand verwerfen, damit kein fremder Stand stehen bleibt. */
    public static void clear(Context context) {
        prefs(context).edit().clear().apply();
    }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private static JSONObject toJson(JSONObject me, JSONObject status, JSONObject quests, long at) {
        JSONObject o = new JSONObject();
        try {
            // Nur, was das Widget braucht: keine E-Mail, kein Gewicht, keine Watt.
            JSONObject slimMe = new JSONObject();
            slimMe.put("username", me.optString("username", ""));
            slimMe.put("name", me.optString("name", ""));
            JSONObject slimStatus = new JSONObject();
            slimStatus.put("level", status.optInt("level"));
            slimStatus.put("xp_into_level", status.optDouble("xp_into_level", 0));
            slimStatus.put("xp_for_next_level", status.optDouble("xp_for_next_level", 0));
            o.put("me", slimMe);
            o.put("status", slimStatus);
            if (quests != null) o.put("quests", quests);
            o.put("fetchedAt", at);
        } catch (Exception ignored) {
            // org.json wirft nur bei NaN-Werten; dann fehlt eben der Cache.
        }
        return o;
    }

    static Snapshot parse(JSONObject me, JSONObject status, JSONObject quests) {
        Snapshot s = new Snapshot();
        String username = me.optString("username", "");
        s.username = username.isEmpty() || "null".equals(username) ? me.optString("name", "") : username;
        s.level = status.optInt("level");
        s.xpIntoLevel = status.optDouble("xp_into_level", 0);
        s.xpForNextLevel = status.optDouble("xp_for_next_level", 0);
        if (quests == null) return s;

        JSONObject daily = quests.optJSONObject("daily");
        if (daily != null) {
            int minutes = daily.optInt("duration_min", 0);
            JSONArray intervals = daily.optJSONArray("intervals");
            String meta = intervals != null && intervals.length() == 2
                    ? intervals.optInt(0) + " × " + intervals.optInt(1) + " min"
                    : minutes > 0 ? minutes + " min" : "";
            s.quests.add(new Quest("Heute", daily.optString("title"), meta, quests.optBoolean("daily_done")));
        }
        JSONObject weekly = quests.optJSONObject("weekly");
        if (weekly != null) {
            int target = weekly.optInt("rides_target");
            int done = weekly.optInt("rides_done");
            int hardTarget = weekly.optInt("hard_rides_target");
            int hardDone = weekly.optInt("hard_rides_done");
            String meta = Math.min(done, target) + "/" + target + " Fahrten"
                    + (hardTarget > 0 ? " · " + Math.min(hardDone, hardTarget) + "/" + hardTarget + " Bossfights" : "");
            s.quests.add(new Quest("Woche", weekly.optString("title"), meta, done >= target && hardDone >= hardTarget));
        }
        JSONObject exploration = quests.optJSONObject("exploration");
        if (exploration != null) {
            JSONObject q = exploration.optJSONObject("quest");
            s.quests.add(new Quest("Erkundung", q != null ? q.optString("title") : "Erkundung",
                    exploration.optInt("explored_cell_count") + " Felder entdeckt", exploration.optBoolean("completed")));
        }
        JSONObject campaign = quests.optJSONObject("campaign");
        if (campaign != null) {
            String meta = "Kapitel " + (campaign.optInt("chapter_index") + 1) + "/" + campaign.optInt("chapter_count")
                    + " · " + campaign.optString("chapter_title");
            s.quests.add(new Quest("Kampagne", campaign.optString("title"), meta, false));
        }
        return s;
    }

    private static JSONObject getJson(String path, String cookie) throws WidgetException {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(API + path).openConnection();
            c.setConnectTimeout(TIMEOUT_MS);
            c.setReadTimeout(TIMEOUT_MS);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Cookie", cookie);
            c.setRequestProperty("Accept", "application/json");
            int code = c.getResponseCode();
            if (code == 401) throw new WidgetException("Anmeldung abgelaufen. Öffne die App und melde dich an.");
            if (code == 403) throw new WidgetException("Öffne die App, dort wartet etwas auf dich.");
            if (code != 200) throw new WidgetException("saddlequest.de antwortet mit " + code + ".");
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) != -1) {
                    out.write(buf, 0, n);
                    if (out.size() > 512 * 1024) throw new WidgetException("Antwort zu groß.");
                }
                return new JSONObject(out.toString(StandardCharsets.UTF_8.name()));
            }
        } catch (WidgetException e) {
            throw e;
        } catch (Exception e) {
            throw new WidgetException("Keine Verbindung zu saddlequest.de.");
        } finally {
            if (c != null) c.disconnect();
        }
    }
}
