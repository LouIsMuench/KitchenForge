package app.kitchenforge;

import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    // Literal instead of Manifest.permission.ACCESS_LOCAL_NETWORK so the code
    // does not depend on the compile SDK exposing the constant.
    private static final String LOCAL_NETWORK = "android.permission.ACCESS_LOCAL_NETWORK";
    private static final int API_37 = 37;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // Local plugins must be registered before the bridge starts.
        registerPlugin(BackupDownloadPlugin.class);
        registerPlugin(SecureKeyPlugin.class);
        registerPlugin(BackButtonPlugin.class);
        registerPlugin(KeepAwakePlugin.class);
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        requestLocalNetworkAccess();
    }

    /**
     * Android 17 blocks connections to private addresses (the Pi at
     * 192.168.x.x) for apps targeting API 37 until the user grants this
     * permission. Older Android versions grant it implicitly with INTERNET.
     */
    private void requestLocalNetworkAccess() {
        if (Build.VERSION.SDK_INT < API_37) return;
        if (ContextCompat.checkSelfPermission(this, LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED) return;
        ActivityCompat.requestPermissions(this, new String[] { LOCAL_NETWORK }, 4711);
    }
}
