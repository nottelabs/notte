// A name the server chose decides where a download is written only when nothing
// would act on a file of that name: no shell, build tool, project loader or file
// manager. Such a name is refused rather than renamed, so the caller picks one
// (`filename`). A name the caller passes is never checked. The same lists are in
// the Python SDK (`notte_sdk/_file_names.py`).

/**
 * File names a build tool, package manager, language runtime or file manager reads
 * from the directory it runs in, folded (see `fold`). Hidden files are refused
 * separately.
 */
const PROJECT_FILE_NAMES = new Set([
  // make, just, rake, task and similar runners
  'makefile', 'gnumakefile', 'bsdmakefile', 'justfile', 'rakefile', 'taskfile.yml', 'taskfile.yaml',
  'taskfile.dist.yml', 'taskfile.dist.yaml', 'magefile.go', 'earthfile', 'tiltfile', 'procfile',
  'vagrantfile', 'dockerfile', 'containerfile', 'compose.yml', 'compose.yaml', 'docker-compose.yml',
  'docker-compose.yaml',
  // JavaScript
  'package.json', 'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml',
  'pnpm-workspace.yaml', 'bunfig.toml', 'deno.json', 'deno.jsonc',
  // Python
  'pyproject.toml', 'setup.py', 'setup.cfg', 'requirements.txt', 'pipfile', 'tox.ini', 'pytest.ini',
  'noxfile.py',
  // npm runs node-gyp on a package's binding.gyp at install
  'binding.gyp',
  // Ruby, PHP
  'gemfile', 'gemfile.lock', 'composer.json',
  // Go, Rust
  'go.mod', 'go.sum', 'go.work', 'cargo.toml', 'build.rs',
  // JVM
  'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts', 'gradlew', 'gradlew.bat',
  'gradle.properties', 'pom.xml', 'mvnw', 'mvnw.cmd', 'build.sbt', 'build.xml',
  // C, C++, Bazel, Nix, Swift
  'cmakelists.txt', 'meson.build', 'configure', 'build', 'build.bazel', 'workspace', 'workspace.bazel',
  'module.bazel', 'flake.nix', 'shell.nix', 'default.nix', 'devbox.json', 'package.swift',
  // Environment managers
  'mise.toml', 'rust-toolchain', 'rust-toolchain.toml',
  // Windows Explorer reads these when it opens the folder
  'desktop.ini', 'autorun.inf', 'thumbs.db',
]);

/**
 * Extensions of files a program runs or loads from the working directory by their
 * name alone, or that a file manager acts on when the folder is opened, folded.
 */
const ACTED_ON_EXTENSIONS = new Set([
  // cmd.exe runs a program from the working directory before PATH, for every
  // extension in the default PATHEXT; PowerShell scripts and DLLs next to it.
  '.com', '.exe', '.bat', '.cmd', '.vbs', '.vbe', '.js', '.jse', '.wsf', '.wsh', '.msc', '.ps1', '.psm1',
  '.psd1', '.dll', '.scr', '.pif', '.cpl', '.hta', '.msi', '.jar',
  // Explorer, Finder and Linux desktops act on these when the folder is shown or
  // the file is opened.
  '.lnk', '.url', '.scf', '.library-ms', '.searchconnector-ms', '.desktop', '.command', '.terminal',
  // Python imports source and native modules from the working directory under
  // python -m and -c, shadowing the module of the same name (json.py, json.so,
  // conftest.py, sitecustomize.py).
  '.py', '.pyc', '.pth', '.so', '.pyd',
  // Node's require loads index.node from a directory as native code.
  '.node',
]);

/** Names Windows maps to a device whatever their extension, folded. */
const WINDOWS_DEVICE_NAMES = new Set(['con', 'prn', 'aux', 'nul', 'conin$', 'conout$', 'clock$']);

const CONTROL_OR_INVISIBLE = /[\p{Cc}\p{Cf}\p{Cs}]/u;
const WINDOWS_SPECIAL = /[<>:"|?*\\/]/;

/**
 * The form a lookup that ignores case and Unicode width compares: macOS and Windows
 * file systems ignore case with Unicode folding, so a Kelvin sign K matches k.
 */
function fold(name: string): string {
  return name.normalize('NFKC').toLowerCase();
}

/** COM0-9 and LPT0-9 (NFKC has already turned superscript digits into digits). */
function isWindowsPort(stem: string): boolean {
  return /^(com|lpt)[0-9]$/.test(stem);
}

/** Why `name`, a single path element the server chose, must not be used, or undefined. */
export function refusedFilenameReason(name: string): string | undefined {
  if (name.trim() === '' || name === '.' || name === '..') {
    return 'nothing usable is left';
  }
  // Each check reads the name as sent and as folded, so a fullwidth dot, slash
  // or asterisk counts as the character it folds to.
  const folded = fold(name);
  const forms = [name, folded];
  if (forms.some(form => CONTROL_OR_INVISIBLE.test(form))) {
    return 'it holds a control or invisible character';
  }
  if (forms.some(form => WINDOWS_SPECIAL.test(form))) {
    return 'it holds a character Windows gives a meaning';
  }
  if (forms.some(form => form.endsWith('.') || form.endsWith(' '))) {
    return 'it ends with a dot or a space, which Windows removes';
  }
  if (name.startsWith('.') || folded.startsWith('.')) {
    return 'it is a hidden file, which shells and tools read as configuration';
  }
  if (name.startsWith('-') || folded.startsWith('-')) {
    return 'it starts with a dash, which a command given * reads as an option';
  }
  if (PROJECT_FILE_NAMES.has(folded)) {
    return 'build tools and project loaders read a file of that name';
  }
  const dot = folded.lastIndexOf('.');
  if (dot > 0 && ACTED_ON_EXTENSIONS.has(folded.slice(dot))) {
    return 'programs run or load a file with that extension from the folder';
  }
  const stem = folded.split('.', 1)[0].replace(/ +$/, '');
  if (WINDOWS_DEVICE_NAMES.has(stem) || isWindowsPort(stem)) {
    return 'Windows reserves it for a device';
  }
  return undefined;
}
