package app.kitchenforge;

import android.view.WindowManager;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * "Bildschirm anlassen" in the cooking mode (phase 11d, K5).
 *
 * The Android System WebView has no navigator.wakeLock, so the web app asks
 * for FLAG_KEEP_SCREEN_ON on the activity window instead. The flag only acts
 * while the activity is visible and needs no permission. The web app clears
 * it again when the cooking page closes. Replaces a keep-awake npm package
 * (no new dependency). Window flags may only change on the UI thread, and
 * plugin methods run on the plugin thread.
 */
@CapacitorPlugin(name = "KeepAwake")
public class KeepAwakePlugin extends Plugin {

    @PluginMethod
    public void keepOn(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            getActivity().getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            call.resolve();
        });
    }

    @PluginMethod
    public void allowSleep(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            getActivity().getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            call.resolve();
        });
    }
}
