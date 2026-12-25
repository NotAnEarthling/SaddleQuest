package net.saddlequest.app.ride;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/**
 * Die Knöpfe der Mitteilung „Fahrt erkannt“: Speichern, Radcomputer lief mit, Verwerfen.
 * Dieselben Wege nutzt der Dialog in der App (RideInbox), damit beides gleich wirkt.
 */
public class RideActionReceiver extends BroadcastReceiver {
    public static final String ACTION_SAVE = "net.saddlequest.app.ride.SAVE";
    public static final String ACTION_COMPUTER = "net.saddlequest.app.ride.COMPUTER";
    public static final String ACTION_DISCARD = "net.saddlequest.app.ride.DISCARD";
    public static final String EXTRA_RIDE = "rideId";

    @Override
    public void onReceive(Context context, Intent intent) {
        String id = intent.getStringExtra(EXTRA_RIDE);
        if (id == null) return;
        Context app = context.getApplicationContext();
        String action = intent.getAction();
        if (ACTION_SAVE.equals(action)) {
            // Upload im Hintergrund; goAsync hält den Prozess so lange am Leben.
            final PendingResult pending = goAsync();
            final String cookie = RideUploader.sessionCookie();
            new Thread(() -> {
                try {
                    RideInbox.save(app, id, cookie);
                } finally {
                    pending.finish();
                }
            }, "sq-ride-upload").start();
        } else if (ACTION_COMPUTER.equals(action)) {
            RideInbox.useComputerFile(app, id);
        } else if (ACTION_DISCARD.equals(action)) {
            RideInbox.discard(app, id);
        }
    }
}
