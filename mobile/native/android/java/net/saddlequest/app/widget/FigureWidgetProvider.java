package net.saddlequest.app.widget;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Shader;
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
        if (portrait != null) v.setImageViewBitmap(R.id.sq_portrait, framed(portrait));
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

    /**
     * Porträt rund ausschneiden, auf blassem Lila-Grund mit Neon-Lila-Ring, wie im
     * iOS-Widget (Portrait in Views.swift). RemoteViews können nicht selbst beschneiden.
     */
    static Bitmap framed(Bitmap src) {
        int size = Math.min(320, Math.max(src.getWidth(), src.getHeight()));
        Bitmap out = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        float r = size / 2f;
        float ring = Math.max(3f, size / 40f);

        Paint bg = new Paint(Paint.ANTI_ALIAS_FLAG);
        bg.setColor(0x40B16BFF);
        c.drawCircle(r, r, r - ring, bg);

        // Bild einpassen (fitCenter), dann nur innerhalb des Kreises zeichnen.
        float inner = 2 * (r - ring);
        float scale = Math.min(inner / src.getWidth(), inner / src.getHeight());
        Matrix m = new Matrix();
        m.postScale(scale, scale);
        m.postTranslate(r - src.getWidth() * scale / 2f, r - src.getHeight() * scale / 2f);
        BitmapShader shader = new BitmapShader(src, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
        shader.setLocalMatrix(m);
        Paint img = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        img.setShader(shader);
        // CLAMP würde die Randpixel nach außen ziehen: nur die Bildfläche füllen.
        c.save();
        c.clipRect(r - src.getWidth() * scale / 2f, r - src.getHeight() * scale / 2f,
                r + src.getWidth() * scale / 2f, r + src.getHeight() * scale / 2f);
        c.drawCircle(r, r, r - ring, img);
        c.restore();

        Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeWidth(ring);
        stroke.setColor(0xFFB16BFF);
        c.drawCircle(r, r, r - ring / 2f, stroke);
        return out;
    }
}
