// Builds the KitchenForge APK: the native frontend bundle, `cap sync`, then
// Gradle inside Docker (no Android Studio or JDK on the host).
//
//   npm run apk
//
// With a release keystore
// from `npm run apk:keystore` the APK is release-signed, otherwise it falls
// back to a debug build (fine for testing, but switching to release later
// means uninstalling once because the signature changes).
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const APK_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const ANDROID_DIR = join(APK_DIR, 'android');
// KF_SIGNING_DIR overrides the location (e.g. for a throwaway test key).
const SIGNING_DIR = process.env.KF_SIGNING_DIR ?? join(homedir(), '.kitchenforge-signing');
const IMAGE = 'ghcr.io/cirruslabs/android-sdk:36';

function fail(message) {
	console.error(`\n✖ ${message}`);
	process.exit(1);
}

function readProperties(file) {
	const out = {};
	for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
		const m = line.match(/^\s*([\w.]+)\s*=\s*(.*?)\s*$/);
		if (m) out[m[1]] = m[2];
	}
	return out;
}

function run(cmd, args, options = {}) {
	const result = spawnSync(cmd, args, { stdio: 'inherit', ...options });
	if (result.status !== 0) fail(`${cmd} ${args.join(' ')} failed`);
}

// 1. Frontend bundle ------------------------------------------------------
// The APK carries the app itself (frontend/build-native, no service worker);
// the Pi's address is entered in the app's settings, never baked in here.
// One command string through the shell: npm is a .cmd shim on Windows.
const frontend = join(APK_DIR, '..', 'frontend');
const npmBuild = spawnSync('npm run build:native', { cwd: frontend, stdio: 'inherit', shell: true });
if (npmBuild.status !== 0) fail('Frontend-Build (npm run build:native) fehlgeschlagen.');

// 2. Version + Capacitor sync --------------------------------------------
const versionCode = execFileSync('git', ['rev-list', '--count', 'HEAD'], { cwd: APK_DIR })
	.toString()
	.trim();
const versionName = JSON.parse(readFileSync(join(APK_DIR, 'package.json'), 'utf8')).version;
console.log(`→ KitchenForge ${versionName} (versionCode ${versionCode})`);

// The CLI's own entry point through this Node: no .cmd shim, no shell.
run(process.execPath, [join(APK_DIR, 'node_modules/@capacitor/cli/bin/capacitor'), 'sync', 'android'], {
	cwd: APK_DIR
});

// 3. Gradle in Docker ------------------------------------------------------
const propsFile = join(SIGNING_DIR, 'keystore.properties');
const release = existsSync(propsFile);
const dockerArgs = [
	'run', '--rm',
	// The whole apk/ folder: Gradle includes ../node_modules/@capacitor/android.
	'-v', `${APK_DIR}:/apk`,
	// Named volumes keep Gradle downloads, the auto-installed SDK platform and
	// the debug key between builds.
	'-v', 'kitchenforge-gradle:/root/.gradle',
	'-v', 'kitchenforge-android-sdk:/opt/android-sdk-linux',
	'-v', 'kitchenforge-android-home:/root/.android',
	'-w', '/apk/android'
];
if (release) {
	const props = readProperties(propsFile);
	dockerArgs.push(
		'-v', `${SIGNING_DIR}:/signing:ro`,
		'-e', `KF_KEYSTORE_FILE=/signing/${props.storeFile}`,
		'-e', 'KF_KEYSTORE_PASSWORD',
		'-e', `KF_KEY_ALIAS=${props.keyAlias}`
	);
	// Passed by name only, so the password never shows up in the process list.
	process.env.KF_KEYSTORE_PASSWORD = props.storePassword;
} else {
	console.warn(
		'⚠ Kein Release-Keystore gefunden (npm run apk:keystore) – baue eine Debug-APK.'
	);
}
const task = release ? 'assembleRelease' : 'assembleDebug';
dockerArgs.push(
	IMAGE,
	'bash', './gradlew', '--no-daemon', task,
	`-PkfVersionCode=${versionCode}`, `-PkfVersionName=${versionName}`
);
run('docker', dockerArgs);

// 4. Collect the result ----------------------------------------------------
const variant = release ? 'release' : 'debug';
const built = join(ANDROID_DIR, 'app', 'build', 'outputs', 'apk', variant, `app-${variant}.apk`);
if (!existsSync(built)) fail(`APK nicht gefunden: ${built}`);
const dist = join(APK_DIR, 'dist');
mkdirSync(dist, { recursive: true });
const out = join(dist, `kitchenforge-${versionName}-${versionCode}-${variant}.apk`);
copyFileSync(built, out);
console.log(`\n✔ ${out}`);
