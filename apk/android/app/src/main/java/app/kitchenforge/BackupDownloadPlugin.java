package app.kitchenforge;

import android.app.DownloadManager;
import android.content.Context;
import android.net.Uri;
import android.os.Environment;
import android.webkit.CookieManager;
import android.widget.Toast;
import com.getcapacitor.Plugin;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Makes "Export (JSON)" (SPEC 9.9) work inside the APK.
 *
 * The web app exports by navigating to {server}/api/export and relies on the
 * browser honouring Content-Disposition. In the APK that navigation leaves the
 * bundled app for another host, which Capacitor would hand to an external
 * browser, and a WebView has no download handling of its own. This hook
 * catches that one navigation and hands it to Android's DownloadManager, which
 * saves it to "Downloads" and shows a notification.
 */
@CapacitorPlugin(name = "BackupDownload")
public class BackupDownloadPlugin extends Plugin {

    private static final String EXPORT_PATH = "/api/export";

    @Override
    public Boolean shouldOverrideLoad(Uri url) {
        // The export lives on the Pi (the address set in the app's settings),
        // never on the bundled app's own localhost origin.
        String scheme = url.getScheme();
        boolean remoteHttp = ("http".equals(scheme) || "https".equals(scheme)) && !"localhost".equals(url.getHost());
        if (!remoteHttp || !EXPORT_PATH.equals(url.getPath())) {
            return null; // not ours: let Capacitor decide
        }

        // Same name pattern as the backend's Content-Disposition.
        String stamp = new SimpleDateFormat("yyyyMMdd-HHmm", Locale.ROOT).format(new Date());
        DownloadManager.Request request = new DownloadManager.Request(url)
            .setTitle("KitchenForge-Backup")
            .setMimeType("application/json")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "kitchenforge-" + stamp + ".json");
        String cookie = CookieManager.getInstance().getCookie(url.toString());
        if (cookie != null) {
            request.addRequestHeader("Cookie", cookie);
        }

        DownloadManager manager = (DownloadManager) getContext().getSystemService(Context.DOWNLOAD_SERVICE);
        manager.enqueue(request);
        Toast.makeText(getContext(), "Backup wird in „Downloads“ gespeichert …", Toast.LENGTH_SHORT).show();
        return true; // the WebView stays on the settings page
    }
}
