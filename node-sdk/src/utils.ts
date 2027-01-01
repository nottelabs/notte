/**
 * Helper function to format error messages
 */
import { spawn } from 'node:child_process';
import { constants, accessSync, statSync } from 'node:fs';
import { delimiter, isAbsolute, sep } from 'node:path';

function formatError(error: unknown): string {
	if (typeof error === 'object' && error !== null) {
		// If the error object has a message property, use it
		if ('message' in error && typeof error.message === 'string') {
			return error.message;
		}
		// Otherwise, try to stringify the object
		try {
			return JSON.stringify(error, null, 2);
		} catch {
			return String(error);
		}
	}
	if (error instanceof Error) {
		return error.message;
	}
	return String(error);
}

/**
 * Absolute path of the executable `name` in PATH's absolute directories. A
 * relative or empty PATH entry means the current directory, which is never
 * searched.
 */
function findOnPath(name: string, env: NodeJS.ProcessEnv = process.env): string | undefined {
	for (const directory of (env.PATH ?? '').split(delimiter)) {
		if (!isAbsolute(directory)) {
			continue;
		}
		// concatenated, not joined: collapsing `..` before a symlink would name another file
		const candidate = directory.endsWith(sep) ? directory + name : directory + sep + name;
		try {
			if (statSync(candidate).isFile()) {
				accessSync(candidate, constants.X_OK);
				return candidate;
			}
		} catch {
			// not there, or not executable: try the next directory
		}
	}
	return undefined;
}

/**
 * Whether `root` is a fully qualified Windows path: a drive and a root
 * (`C:\Windows`) or a share (`\\server\share`). A rooted path without a drive
 * (`\Windows`) names a folder on whatever drive is current.
 */
function isFullyQualifiedWindowsPath(root: string): boolean {
	return /^[A-Za-z]:[\\/]/.test(root) || /^[\\/]{2}[^\\/]+[\\/]+[^\\/]+/.test(root);
}

/**
 * The command that opens `url` in the user's browser, started by an absolute
 * path: the URL carries the viewer's session token, and Windows looks a bare
 * name up in the current directory before PATH.
 */
function browserOpenCommand(
	url: string,
	platform: NodeJS.Platform = process.platform,
	env: NodeJS.ProcessEnv = process.env,
): { command: string; args: string[] } | undefined {
	if (platform === 'darwin') {
		return { command: '/usr/bin/open', args: [url] };
	}
	if (platform === 'win32') {
		const systemRoot = [env.SystemRoot, env.windir].find(
			(root): root is string => root !== undefined && isFullyQualifiedWindowsPath(root),
		);
		return {
			command: `${(systemRoot ?? 'C:\\Windows').replace(/[\\/]+$/, '')}\\System32\\rundll32.exe`,
			args: ['url.dll,FileProtocolHandler', url],
		};
	}
	const xdgOpen = findOnPath('xdg-open', env);
	return xdgOpen === undefined ? undefined : { command: xdgOpen, args: [url] };
}

function openBrowser(url: string): void {
	const opener = browserOpenCommand(url);
	if (opener === undefined) {
		// The viewer is a convenience path: no browser opener on PATH opens nothing.
		return;
	}
	const child = spawn(opener.command, opener.args, {
		detached: true,
		stdio: 'ignore',
	});
	child.on('error', () => {
		// The viewer is a convenience path; avoid crashing the process if no
		// local browser opener exists in the current environment.
	});
	child.unref();
}

/** JSON Schema keywords whose value is a single subschema (or a boolean). */
const SCHEMA_KEYWORDS = new Set([
  'items', 'additionalItems', 'additionalProperties', 'contains', 'propertyNames',
  'not', 'if', 'then', 'else', 'unevaluatedItems', 'unevaluatedProperties',
]);
/** Keywords whose value is an array of subschemas. */
const SCHEMA_ARRAY_KEYWORDS = new Set(['anyOf', 'oneOf', 'allOf', 'prefixItems']);
/**
 * Keywords that shape the value of one specific type and are read by the API's
 * converter from the branch carrying that type.
 */
const TYPE_SCOPED_KEYWORDS = new Set([
  'items', 'prefixItems', 'additionalItems', 'contains', 'unevaluatedItems',
  'properties', 'patternProperties', 'required', 'additionalProperties', 'propertyNames', 'unevaluatedProperties',
  'format',
]);
/** Keywords whose value is a map from name to subschema. */
const SCHEMA_MAP_KEYWORDS = new Set(['properties', 'patternProperties', '$defs', 'definitions', 'dependentSchemas']);

/**
 * Normalise a JSON Schema produced by `z.toJSONSchema()` into the shape the
 * Notte API accepts. zod >= 4.6 emits nullable fields as a type array
 * (`{ type: ['string', 'null'] }`); the API's structured-output validator
 * only understands the `anyOf` form zod used to emit, so expand type arrays
 * back into `anyOf` branches.
 *
 * Only schema-bearing keywords are traversed. Instance-valued keywords such as
 * `default`, `examples`, `const` and `enum` hold caller data, not schemas, and
 * are passed through untouched even if they happen to contain a `type` key.
 *
 * When a type array is expanded, the split mirrors how the API's converter
 * (`notte_core.schema.create_model_from_schema`) reads a
 * property: it resolves the Python type by recursing into each `anyOf` branch,
 * so type-scoped keywords (`items`, `properties`, `required`, `format`, ...)
 * move into the matching typed branch, while field constraints and
 * annotations (`minimum`, `minItems`, `enum`, `description`, `default`, ...)
 * are read from the property itself and therefore stay on the parent. A
 * pre-existing `anyOf` is intersected with the allowed types instead of being
 * overwritten.
 */
function normalizeJsonSchema(schema: unknown): unknown {
  if (schema === null || typeof schema !== 'object' || Array.isArray(schema)) return schema;
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(schema as Record<string, unknown>)) {
    if (SCHEMA_KEYWORDS.has(key) || (key === 'items' && Array.isArray(value))) {
      out[key] = Array.isArray(value) ? value.map(normalizeJsonSchema) : normalizeJsonSchema(value);
    } else if (SCHEMA_ARRAY_KEYWORDS.has(key) && Array.isArray(value)) {
      out[key] = value.map(normalizeJsonSchema);
    } else if (SCHEMA_MAP_KEYWORDS.has(key) && value !== null && typeof value === 'object' && !Array.isArray(value)) {
      out[key] = Object.fromEntries(
        Object.entries(value as Record<string, unknown>).map(([name, sub]) => [name, normalizeJsonSchema(sub)]),
      );
    } else {
      out[key] = value;
    }
  }
  if (Array.isArray(out.type)) {
    const { type, anyOf: existing, ...rest } = out;
    const types = type as string[];
    const parent: Record<string, unknown> = {};
    const scoped: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(rest)) {
      (TYPE_SCOPED_KEYWORDS.has(key) ? scoped : parent)[key] = value;
    }
    const typed = (t: string): Record<string, unknown> => (t === 'null' ? { type: t } : { type: t, ...scoped });
    let branches: Record<string, unknown>[];
    if (Array.isArray(existing)) {
      // Intersect the existing alternatives with the allowed types: typed
      // branches survive only if their type is allowed; untyped branches are
      // expanded once per allowed type, null included, so the result never
      // accepts a value the original rejected (e.g. null when no branch did).
      const seen = new Set<string>();
      branches = [];
      const push = (b: Record<string, unknown>) => {
        const key = JSON.stringify(b);
        if (!seen.has(key)) {
          seen.add(key);
          branches.push(b);
        }
      };
      for (const branch of existing as Record<string, unknown>[]) {
        if (typeof branch.type === 'string') {
          if (types.includes(branch.type)) push(branch.type === 'null' ? branch : { ...scoped, ...branch });
        } else {
          for (const t of types) push({ ...typed(t), ...branch });
        }
      }
    } else {
      branches = types.map(typed);
    }
    return { ...parent, anyOf: branches };
  }
  return out;
}

export { browserOpenCommand, formatError, normalizeJsonSchema, openBrowser };
