package net.saddlequest.app.widget;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.webkit.CookieManager;
import android.widget.RemoteViews;

/**
 * Gemeinsamer Ablauf beider Widgets: erst den gespeicherten Stand zeigen, dann im
 * Hintergrund neu laden und neu zeichnen. Android ruft onUpdate etwa alle 30 Minuten
 * (updatePeriodMillis); der Aktualisieren-Knopf und das Öffnen der App lösen es sofort aus.
 */
public abstract class BaseWidgetProvider extends AppWidgetProvider {
    public static final String ACTION_REFRESH = "net.saddlequest.app.widget.REFRESH";

    /** Zeichnet das Widget aus dem Stand (s kann null sein: noch nie geladen). */
    protected abstract RemoteViews render(Context context, WidgetData.Snapshot s, String error);

    @Override
    public void onReceive(Context context, Intent intent) {
        if (ACTION_REFRESH.equals(intent.getAction())) {
            AppWidgetManager manager = AppWidgetManager.getInstance(context);
            int[] ids = manager.getAppWidgetIds(new ComponentName(context, getClass()));
            onUpdate(context, manager, ids);
            return;
        }
        super.onReceive(context, intent);
    }

    @Override
    public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        if (ids == null || ids.length == 0) return;
        Context app = context.getApplicationContext();
        draw(app, manager, ids, WidgetData.cached(app), WidgetData.lastError(app));

        // Das Sitzungs-Cookie des WebViews der App (gleicher Prozess, nie außerhalb der App).
        String cookie;
        try {
            cookie = CookieManager.getInstance().getCookie(WidgetData.ORIGIN);
        } catch (Exception e) {
            cookie = null;
        }
        final String session = cookie;
        final PendingResult pending = goAsync();
        new Thread(() -> {
            try {
                WidgetData.Snapshot fresh = WidgetData.refresh(app, session);
                draw(app, manager, ids, fresh, null);
            } catch (WidgetData.WidgetException e) {
                WidgetData.saveError(app, e.getMessage());
                draw(app, manager, ids, WidgetData.cached(app), e.getMessage());
            } finally {
                pending.finish();
            }
        }, "sq-widget").start();
    }

    private void draw(Context context, AppWidgetManager manager, int[] ids, WidgetData.Snapshot s, String error) {
        for (int id : ids) manager.updateAppWidget(id, render(context, s, error));
    }

    /** Öffnet die App (sie lädt saddlequest.de und steht dort, wo man zuletzt war). */
    protected static PendingIntent openApp(Context context, int requestCode) {
        Intent intent = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (intent == null) intent = new Intent(Intent.ACTION_VIEW, Uri.parse(WidgetData.ORIGIN));
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Der Aktualisieren-Knopf: schickt ACTION_REFRESH an genau dieses Widget. */
    protected PendingIntent refreshIntent(Context context, int requestCode) {
        Intent intent = new Intent(context, getClass()).setAction(ACTION_REFRESH);
        return PendingIntent.getBroadcast(context, requestCode, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Beide Widgets neu laden, z. B. wenn die App in den Hintergrund geht. */
    public static void refreshAll(Context context) {
        for (Class<?> cls : new Class<?>[]{FigureWidgetProvider.class, QuestsWidgetProvider.class}) {
            context.sendBroadcast(new Intent(context, cls).setAction(ACTION_REFRESH));
        }
    }
}
