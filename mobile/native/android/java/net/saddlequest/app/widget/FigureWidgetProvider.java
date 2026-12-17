package net.saddlequest.app.widget;

import android.content.Context;
import android.graphics.Bitmap;
import android.view.View;
import android.widget.RemoteViews;

import net.saddlequest.app.R;

/** Widget „Figur": Porträt der eigenen Figur, Level, XP-Balken und die wichtigste offene Quest. */
public class FigureWidgetProvider extends BaseWidgetProvider {
    @Override
    protected RemoteViews render(Context context, WidgetData.Snapshot s, String error) {
        RemoteViews v = new RemoteViews(context.getPackageName(), R.layout.sq_widget_figure);
        v.setOnClickPendingIntent(R.id.sq_root, openApp(context, 10));
        v.setOnClickPendingIntent(R.id.sq_refresh, refreshIntent(context, 11));
        Bitmap portrait = s == null ? null : WidgetData.portrait(context, 320);
        if (portrait != null) v.setImageViewBitmap(R.id.sq_portrait, portrait);
        else v.setImageViewResource(R.id.sq_portrait, R.mipmap.ic_launcher);

        if (s == null) {
            v.setTextViewText(R.id.sq_level, "–");
            v.setTextViewText(R.id.sq_xp, "");
            v.setProgressBar(R.id.sq_bar, 100, 0, false);
            v.setTextViewText(R.id.sq_name, "SaddleQuest");
            v.setTextViewText(R.id.sq_next, error != null ? error : "Lädt …");
            v.setViewVisibility(R.id.sq_next_meta, View.GONE);
            return v;
        }
        v.setTextViewText(R.id.sq_level, String.valueOf(s.level));
        v.setTextViewText(R.id.sq_xp, Math.round(s.xpIntoLevel) + " / " + Math.round(s.xpForNextLevel) + " XP");
        v.setProgressBar(R.id.sq_bar, 100, s.progressPercent(), false);
        v.setTextViewText(R.id.sq_name, s.username);

        WidgetData.Quest next = null;
        for (WidgetData.Quest q : s.quests) {
            if (!q.done) {
                next = q;
                break;
            }
        }
        if (error != null) {
            v.setTextViewText(R.id.sq_next, error);
            v.setViewVisibility(R.id.sq_next_meta, View.GONE);
        } else if (next != null) {
            v.setTextViewText(R.id.sq_next, next.title);
            v.setTextViewText(R.id.sq_next_meta, next.kind + (next.meta.isEmpty() ? "" : " · " + next.meta));
            v.setViewVisibility(R.id.sq_next_meta, View.VISIBLE);
        } else {
            v.setTextViewText(R.id.sq_next, s.quests.isEmpty() ? "Keine Quests" : "Alle Quests erledigt");
            v.setViewVisibility(R.id.sq_next_meta, View.GONE);
        }
        return v;
    }

}
