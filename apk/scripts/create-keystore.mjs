// Creates the release keystore once, outside the repository:
//   ~/.kitchenforge-signing/kitchenforge-release.jks + keystore.properties
//
// Android installs an update only if it carries the same signature. Lose this
// folder and every phone has to uninstall the app before the next update, so
// back it up twice (e.g. password manager + an offline copy). Never commit it.
import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

// KF_SIGNING_DIR overrides the location (e.g. for a throwaway test key).
const SIGNING_DIR = process.env.KF_SIGNING_DIR ?? join(homedir(), '.kitchenforge-signing');
const STORE_FILE = 'kitchenforge-release.jks';
const ALIAS = 'kitchenforge';
const IMAGE = 'ghcr.io/cirruslabs/android-sdk:36';

if (existsSync(join(SIGNING_DIR, STORE_FILE))) {
	console.error(`✖ ${join(SIGNING_DIR, STORE_FILE)} existiert schon – nicht überschrieben.`);
	process.exit(1);
}
mkdirSync(SIGNING_DIR, { recursive: true });

// Random password, kept next to the keystore: whoever has the folder has both.
const password = randomBytes(24).toString('base64url');
const result = spawnSync(
	'docker',
	[
		'run', '--rm',
		'-v', `${SIGNING_DIR}:/signing`,
		'-e', 'KF_PASS',
		IMAGE,
		'keytool', '-genkeypair', '-v',
		'-keystore', `/signing/${STORE_FILE}`,
		'-alias', ALIAS,
		'-keyalg', 'RSA', '-keysize', '4096', '-validity', '10000',
		'-storepass:env', 'KF_PASS', '-keypass:env', 'KF_PASS',
		'-dname', 'CN=KitchenForge'
	],
	{ stdio: 'inherit', env: { ...process.env, KF_PASS: password } }
);
if (result.status !== 0) {
	console.error('✖ keytool fehlgeschlagen');
	process.exit(1);
}

writeFileSync(
	join(SIGNING_DIR, 'keystore.properties'),
	`storeFile=${STORE_FILE}\nstorePassword=${password}\nkeyAlias=${ALIAS}\n`,
	{ mode: 0o600 }
);
console.log(`\n✔ Keystore angelegt in ${SIGNING_DIR}`);
console.log('  Diesen Ordner doppelt sichern – ohne ihn kein Update mehr ohne Deinstallieren.');
