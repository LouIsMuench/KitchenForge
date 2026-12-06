import type { CapacitorConfig } from '@capacitor/cli';

// The APK bundles the frontend (`npm run build:native` in frontend/) and talks
// to the Pi by the home-network address the user enters in the settings
// (frontend/src/lib/server.ts). Nothing about the server is baked in here.
const config: CapacitorConfig = {
	// Never change the appId: Android ties updates, data and permissions to it.
	appId: 'app.kitchenforge',
	appName: 'KitchenForge',
	webDir: '../frontend/build-native',
	server: {
		// The app runs at http://localhost: still a secure context (camera,
		// BarcodeDetector), yet calls to http://<pi-ip>:8000 are not mixed
		// content. The backend allows exactly this origin via CORS.
		androidScheme: 'http',
		// The Pi speaks plain HTTP inside the home network. Android cannot limit
		// cleartext to private IP ranges, so it is allowed app-wide.
		cleartext: true
	}
};

export default config;
