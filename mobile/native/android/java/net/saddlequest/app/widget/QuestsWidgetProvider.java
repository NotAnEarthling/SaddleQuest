package net.saddlequest.app.widget;

import android.content.Context;
import android.view.View;
import android.widget.RemoteViews;

import net.saddlequest.app.R;

/** Widget „Quests": Tag, Woche, Erkundung und Kampagne mit Haken und Fortschritt. */
public class QuestsWidgetProvider extends BaseWidgetProvider {
    private static final int[] ROWS = {R.id.sq_q1, R.id.sq_q2, R.id.sq_q3, R.id.sq_q4};
    private static final int[] TICKS = {R.id.sq_q1_tick, R.id.sq_q2_tick, R.id.sq_q3_tick, R.id.sq_q4_tick};
    private static final int[] TITLES = {R.id.sq_q1_title, R.id.sq_q2_title, R.id.sq_q3_title, R.id.sq_q4_title};
    private static final int[] METAS = {R.id.sq_q1_meta, R.id.sq_q2_meta, R.id.sq_q3_meta, R.id.sq_q4_meta};

    @Override
    protected RemoteViews render(Context context, WidgetData.Snapshot s, String error) {
        RemoteViews v = new RemoteViews(context.getPackageName(), R.layout.sq_widget_quests);
        v.setOnClickPendingIntent(R.id.sq_root, openApp(context, 20));
        v.setOnClickPendingIntent(R.id.sq_refresh, refreshIntent(context, 21));

        int n = s == null ? 0 : Math.min(ROWS.length, s.quests.size());
        if (s == null) {
            v.setTextViewText(R.id.sq_head, "Quests");
        } else {
            int open = s.openQuests();
            v.setTextViewText(R.id.sq_head, open == 0 && n > 0 ? "Alle Quests erledigt" : open + (open == 1 ? " Quest offen" : " Quests offen"));
        }
        for (int i = 0; i < ROWS.length; i++) {
            if (i >= n) {
                v.setViewVisibility(ROWS[i], View.GONE);
                continue;
            }
            WidgetData.Quest q = s.quests.get(i);
            v.setViewVisibility(ROWS[i], View.VISIBLE);
            v.setTextViewText(TICKS[i], q.done ? "✓" : "○");
            v.setContentDescription(TICKS[i], q.done ? "Erledigt" : "Offen");
            v.setTextViewText(TITLES[i], q.title);
            v.setTextViewText(METAS[i], q.kind + (q.meta.isEmpty() ? "" : " · " + q.meta));
            v.setOnClickPendingIntent(ROWS[i], openApp(context, 30 + i));
        }
        boolean empty = n == 0;
        v.setViewVisibility(R.id.sq_empty, empty || error != null ? View.VISIBLE : View.GONE);
        v.setTextViewText(R.id.sq_empty, error != null ? error : s == null ? "Lädt …" : "Keine Quests");
        return v;
    }
}
