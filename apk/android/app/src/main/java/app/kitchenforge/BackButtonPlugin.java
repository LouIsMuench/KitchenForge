package app.kitchenforge;

import androidx.activity.OnBackPressedCallback;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Android's back button for the web app (phase 11b, item 10).
 *
 * Without this, the back press never reaches the WebView: Capacitor's
 * BridgeActivity has no handler, so Android leaves the app even while a
 * dialog is open. This callback swallows every back press and raises the
 * window event "kitchenforge:back" instead; the app decides (lib/back.ts)
 * whether to close the topmost overlay, go one page back, or call exitApp().
 * Replaces @capacitor/app's backButton listener (no new npm dependency).
 */
@CapacitorPlugin(name = "BackButton")
public class BackButtonPlugin extends Plugin {

    @Override
    public void load() {
        getActivity().getOnBackPressedDispatcher().addCallback(getActivity(), new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                getBridge().triggerWindowJSEvent("kitchenforge:back");
            }
        });
    }

    /**
     * Back on a main page: leave the app the way Android 12+ does for a root
     * activity, by moving the task to the background instead of finishing it.
     * TODO(ANNahme): "beendet die App" = moveTaskToBack, so running timers and
     * the WebView state survive a stray back press.
     */
    @PluginMethod
    public void exitApp(PluginCall call) {
        getActivity().runOnUiThread(() -> getActivity().moveTaskToBack(true));
        call.resolve();
    }
}
