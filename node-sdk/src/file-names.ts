// A name the server chose decides where a download is written only when nothing
// would act on a file of that name: no shell, build tool, project loader, coding
// agent or file manager. Rather than list every name such a program reads, which
// grows with each tool, a name is kept only when its extension is one of a short
// list of document, data, media and archive formats that programs open only when a
// person asks them to. A name without an extension (Makefile, Brewfile) is refused,
// and so is any other extension (.ts, .mjs, .go, .sh, .yml, .tf, .cfg). The few
// names with such an extension that a tool still reads on its own (package.json,
// CLAUDE.md, main.tf.json, jest.config.json) are refused by name. Such a name is
// refused rather than renamed, so the caller picks one (`filename`). A name the
// caller passes is never checked. The same lists are in notte-core
// (`notte_core/file_names.py`); a test compares them.

/**
 * Extensions of files that programs open only when a person asks them to, folded
 * and with their dot. Anything else, or no extension, is refused.
 */
const INERT_EXTENSIONS = new Set([
  // Documents and text
  '.pdf', '.txt', '.md', '.rtf', '.csv', '.tsv', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
  '.odt', '.ods', '.odp', '.epub', '.ics', '.vcf', '.eml',
  // Data and logs
  '.json', '.jsonl', '.ndjson', '.geojson', '.xml', '.parquet', '.har', '.log', '.bin', '.dat',
  // Web pages, opened in a browser
  '.html', '.htm', '.mhtml', '.svg',
  // Images
  '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico', '.tif', '.tiff', '.heic', '.avif',
  // Audio and video
  '.mp3', '.wav', '.ogg', '.m4a', '.flac', '.aac', '.mp4', '.mov', '.webm', '.mkv', '.avi',
  // Archives, which act on nothing until a person extracts them
  '.zip', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.7z', '.rar', '.zst',
  // What the browser appends to a name it refuses
  '.download',
]);

/**
 * Names with an inert extension that a tool still reads from the directory it runs
 * in, folded: it runs commands or loads code the file names, or a coding agent takes
 * the file as its instructions.
 */
const PROJECT_FILE_NAMES = new Set([
  // Package managers and task runners
  'package.json', 'package-lock.json', 'npm-shrinkwrap.json', 'deno.json', 'composer.json',
  'devbox.json', 'requirements.txt',
  // Configuration that runs commands (build, deploy, watch, git hooks) or loads code
  'nodemon.json', 'vercel.json', 'now.json', 'firebase.json', 'cdk.json', 'nx.json', 'project.json',
  'workspace.json', 'angular.json', 'lerna.json', 'wrangler.json', 'lefthook.json',
  'lefthook-local.json', 'tslint.json', 'tsconfig.json', 'jsconfig.json', 'app.json',
  'serverless.json', 'host.json', 'local.settings.json', 'dprint.json', 'vcpkg.json',
  'vcpkg-configuration.json', 'conanfile.txt',
  // MCP servers are commands a coding agent starts
  'mcp.json', 'opencode.json', 'crush.json',
  // Build files
  'cmakelists.txt', 'pom.xml', 'build.xml', 'phpunit.xml',
  // Coding agents read these as their instructions
  'agents.md', 'agent.md', 'claude.md', 'claude.local.md', 'gemini.md', 'qwen.md', 'crush.md',
  'warp.md',
]);

/**
 * Endings of names a tool loads, whatever comes before them, folded: Terraform reads
 * every *.tf.json as configuration and *.auto.tfvars.json and terraform.tfvars.json
 * as variables.
 */
const PROJECT_FILE_SUFFIXES = ['.tf.json', '.tfvars.json'];

/** Names Windows maps to a device whatever their extension, folded. */
const WINDOWS_DEVICE_NAMES = new Set(['con', 'prn', 'aux', 'nul', 'conin$', 'conout$', 'clock$']);

const CONTROL_OR_INVISIBLE = /[\p{Cc}\p{Cf}\p{Cs}]/u;
const WINDOWS_SPECIAL = /[<>:"|?*\\/]/;

/**
 * The form a lookup that ignores case and Unicode width compares: macOS and Windows
 * file systems ignore case with Unicode folding, so a Kelvin sign K matches k.
 */
function fold(name: string): string {
  // Python's casefold also turns ß into ss; toLowerCase keeps it.
  return name.normalize('NFKC').toLowerCase().replace(/ß/g, 'ss');
}

/** COM0-9 and LPT0-9 (NFKC has already turned superscript digits into digits). */
function isWindowsPort(stem: string): boolean {
  return /^(com|lpt)[0-9]$/.test(stem);
}

function extension(name: string): string | undefined {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(dot) : undefined;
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
  if (PROJECT_FILE_NAMES.has(folded) || PROJECT_FILE_SUFFIXES.some(suffix => folded.endsWith(suffix))) {
    return 'build tools, project loaders or coding agents read a file of that name';
  }
  // The extension as sent must be the one it folds to: "report．pdf" has none.
  const sent = extension(name);
  if (sent === undefined || !INERT_EXTENSIONS.has(fold(sent)) || extension(folded) !== fold(sent)) {
    return (
      'it has no extension or one that programs may run or load; only document, data, ' +
      'media and archive extensions are kept'
    );
  }
  // x.config.json: Jest, Babel, Capacitor and others read <tool>.config.<ext>.
  // A quarantined name such as nuget.config.download is read by none of them.
  const parts = folded.split('.');
  if (parts.length >= 3 && parts[parts.length - 2] === 'config' && parts[parts.length - 1] !== 'download') {
    return 'build tools and project loaders read a file of that name';
  }
  const stem = parts[0].replace(/ +$/, '');
  if (WINDOWS_DEVICE_NAMES.has(stem) || isWindowsPort(stem)) {
    return 'Windows reserves it for a device';
  }
  return undefined;
}
