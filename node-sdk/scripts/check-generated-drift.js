#!/usr/bin/env node

/**
 * Checks whether the checked-in SDK output matches the committed OpenAPI snapshot.
 *
 * The check regenerates the SDK in a temporary directory and compares the
 * generated files, instead of comparing an OpenAPI hash. This avoids release
 * failures when the raw spec changes in a way that does not affect generated
 * SDK output.
 */

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const SDK_DIR = path.resolve(__dirname, '..');
const GENERATED_PATHS = [
  'src/lib/client',
  'src/proxy/patterns.ts',
  'src/resources.gen.ts',
];
// The only programs this script shells out to.
const ALLOWED_COMMANDS = new Set(['git', 'npm']);
const WINDOWS_NPM_GENERATE = 'npm run generate';

function run(command, args, options = {}) {
  if (!ALLOWED_COMMANDS.has(command)) {
    throw new Error(`Refusing to run unexpected command: ${command}`);
  }

  // npm is a .cmd shim on Windows, which spawnSync can start only through a shell.
  // That shell gets a fixed command line, so no argument or path reaches it.
  const windowsNpm = process.platform === 'win32' && command === 'npm';
  if (windowsNpm && !(args.length === 2 && args[0] === 'run' && args[1] === 'generate')) {
    throw new Error(`Refusing to run npm ${args.join(' ')} through the Windows shell`);
  }

  // nosemgrep: javascript.lang.security.detect-child-process.detect-child-process -- command is allowlisted above
  const result = windowsNpm
    ? spawnSync(WINDOWS_NPM_GENERATE, {
        cwd: options.cwd || SDK_DIR,
        env: process.env,
        encoding: 'utf8',
        stdio: options.stdio || 'pipe',
        shell: true,
      })
    : spawnSync(command, args, {
        cwd: options.cwd || SDK_DIR,
        env: process.env,
        encoding: 'utf8',
        stdio: options.stdio || 'pipe',
      });

  if (result.status !== 0) {
    const output = [result.stdout, result.stderr].filter(Boolean).join('\n').trim();
    throw new Error(`${command} ${args.join(' ')} failed${output ? `\n${output}` : ''}`);
  }

  return typeof result.stdout === 'string' ? result.stdout.trim() : '';
}

function runIn(cwd, command, args, options = {}) {
  return run(command, args, { cwd, ...options });
}

// Resolves segments under baseDir and refuses any result that escapes it.
// Segments come from `git ls-files` and directory listings, never from users,
// so this is a guard against a malformed path rather than an expected failure.
function resolveInside(baseDir, ...segments) {
  // nosemgrep: javascript.lang.security.audit.path-traversal.path-join-resolve-traversal.path-join-resolve-traversal -- checked below
  const resolved = path.resolve(baseDir, ...segments);
  const relative = path.relative(baseDir, resolved);
  if (relative === '..' || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) {
    throw new Error(`Path escapes ${baseDir}: ${segments.join('/')}`);
  }
  return resolved;
}

function copyFile(source, destination) {
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.copyFileSync(source, destination);
}

function copyTrackedSdkFiles(destinationSdkDir) {
  const repoRoot = run('git', ['rev-parse', '--show-toplevel']);
  const sdkRelativePath = path.relative(repoRoot, SDK_DIR);
  const trackedFiles = runIn(repoRoot, 'git', ['ls-files', '-z', '--', sdkRelativePath])
    .split('\0')
    .filter(Boolean);

  for (const repoRelativeFile of trackedFiles) {
    const source = resolveInside(repoRoot, repoRelativeFile);
    if (!fs.existsSync(source)) {
      continue;
    }

    const sdkRelativeFile = path.relative(sdkRelativePath, repoRelativeFile);
    copyFile(source, resolveInside(destinationSdkDir, sdkRelativeFile));
  }
}

// Lists files under targetPath, relative to rootPath. A file root yields ['']
// (the root itself).
function listFiles(rootPath, targetPath = rootPath) {
  if (!fs.existsSync(targetPath)) {
    return [];
  }

  const stat = fs.lstatSync(targetPath);
  if (stat.isFile() || stat.isSymbolicLink()) {
    return [path.relative(rootPath, targetPath)];
  }

  const files = [];
  const entries = fs.readdirSync(targetPath, { withFileTypes: true });
  for (const entry of entries) {
    const entryPath = resolveInside(targetPath, entry.name);
    if (entry.isDirectory()) {
      files.push(...listFiles(rootPath, entryPath));
    } else if (entry.isFile() || entry.isSymbolicLink()) {
      files.push(path.relative(rootPath, entryPath));
    }
  }

  return files.sort();
}

function collectGeneratedDiffs(expectedSdkDir, actualSdkDir) {
  const changed = new Set();

  for (const generatedPath of GENERATED_PATHS) {
    const expectedPath = resolveInside(expectedSdkDir, generatedPath);
    const actualPath = resolveInside(actualSdkDir, generatedPath);
    const relativeFiles = new Set([...listFiles(expectedPath), ...listFiles(actualPath)]);

    for (const relativeFile of relativeFiles) {
      const expectedFile = resolveInside(expectedPath, relativeFile);
      const actualFile = resolveInside(actualPath, relativeFile);
      const displayPath = path.relative(expectedSdkDir, expectedFile).split(path.sep).join('/');

      if (!fs.existsSync(expectedFile) || !fs.existsSync(actualFile)) {
        changed.add(displayPath);
        continue;
      }

      const expected = readComparableContent(expectedFile);
      const actual = readComparableContent(actualFile);
      if (!expected.equals(actual)) {
        changed.add(displayPath);
      }
    }
  }

  return [...changed].sort();
}

function readComparableContent(filePath) {
  const stat = fs.lstatSync(filePath);
  if (stat.isSymbolicLink()) {
    return Buffer.from(`symlink:${fs.readlinkSync(filePath)}`);
  }

  const raw = fs.readFileSync(filePath);
  const out = [];
  for (let i = 0; i < raw.length; i += 1) {
    if (raw[i] === 0x0d && raw[i + 1] === 0x0a) {
      continue;
    }
    out.push(raw[i]);
  }
  return Buffer.from(out);
}

function main() {
  const sourceNodeModules = path.join(SDK_DIR, 'node_modules');

  if (!fs.existsSync(sourceNodeModules)) {
    throw new Error('node_modules is missing. Run `npm ci` in node-sdk before checking SDK drift.');
  }

  const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'notte-node-sdk-check-'));
  const tempSdkDir = path.join(tempRoot, 'node-sdk');

  try {
    copyTrackedSdkFiles(tempSdkDir);
    copyFile(
      path.resolve(SDK_DIR, '../openapi/openapi.json'),
      path.join(tempRoot, 'openapi/openapi.json'),
    );
    copyFile(path.resolve(SDK_DIR, '../openapi/resources.json'), path.join(tempRoot, 'openapi/resources.json'));
    // Generate into empty output paths so removed/stale files cannot survive the check.
    for (const generatedPath of GENERATED_PATHS) {
      fs.rmSync(resolveInside(tempSdkDir, generatedPath), { recursive: true, force: true });
    }
    // A junction needs no symlink privilege on Windows (the type is ignored elsewhere);
    // its target must be absolute, which sourceNodeModules is.
    fs.symlinkSync(sourceNodeModules, path.join(tempSdkDir, 'node_modules'), 'junction');

    console.log('Regenerating SDK from openapi/openapi.json in a temporary directory...');
    runIn(tempSdkDir, 'npm', ['run', 'generate'], { stdio: 'inherit' });

    const changedFiles = collectGeneratedDiffs(SDK_DIR, tempSdkDir);
    if (changedFiles.length === 0) {
      console.log('\nGenerated SDK output is up to date with the committed OpenAPI snapshot');
      return;
    }

    console.error('\nSDK is OUTDATED - generated output differs from the committed OpenAPI snapshot.');
    console.error('   Changed generated files:');
    for (const file of changedFiles) {
      console.error(`   - ${file}`);
    }
    console.error('\n   Run `npm run generate` and commit the generated changes.');

    process.exitCode = 1;
  } finally {
    fs.rmSync(tempRoot, { recursive: true, force: true });
  }
}

module.exports = { collectGeneratedDiffs, listFiles, resolveInside, run };

if (require.main === module) {
  try {
    main();
  } catch (err) {
    console.error('Error checking SDK status:', err.message);
    process.exit(1);
  }
}
