package net.saddlequest.app.workshop;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Der regelmäßige Abruf der Werkstatt-Erinnerungen (WorkshopReminders.schedule). */
public class WorkshopRefreshJob extends JobService {
    private Thread worker;

    @Override
    public boolean onStartJob(JobParameters params) {
        worker = new Thread(() -> {
            boolean ok = WorkshopReminders.check(getApplicationContext());
            jobFinished(params, !ok); // Netzfehler: später erneut
        }, "sq-workshop-job");
        worker.start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        if (worker != null) worker.interrupt();
        return true;
    }
}
