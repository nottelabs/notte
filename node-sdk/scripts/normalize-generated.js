#!/usr/bin/env node

/**
 * Normalizes generated files to ensure consistent formatting
 * - Converts all line endings to LF
 * - Ensures files end with a single newline
 * - Removes trailing whitespace
 */

const fs = require('fs');
const path = require('path');

const GENERATED_DIR = path.join(__dirname, '../src/lib/client');
const GENERATED_FILES = [
	'index.ts',
	'client.gen.ts',
	'client/client.gen.ts',
	'core/serverSentEvents.gen.ts',
	'sdk.gen.ts',
	'types.gen.ts',
];

const DETECT_SECRETS_ALLOWLIST = '// pragma: allowlist secret'; // pragma: allowlist secret
const SECRET_NAMESPACE_TYPE_PATTERN = /^export type SecretNamespace = .*;(?: \/\/ pragma: allowlist secret)?$/m; // pragma: allowlist secret

function normalizeFile(filePath) {
	let content = fs.readFileSync(filePath, 'utf8');

	// Remove trailing whitespace from each line
	content = content.split('\n').map(line => line.replace(/\s+$/, '')).join('\n');

	// Normalize line endings to LF (remove any CRLF)
	content = content.replace(/\r\n/g, '\n');
	content = content.replace(/\r/g, '\n');

	// OpenAPI includes illustrative proxy credentials, not actual secrets.
	content = content.replace(/^(\s*\* `https?:\/\/user:pass@host:\d+`[^\n]*?)\s*(?:\/\/ pragma: allowlist secret)?$/gm,
		(_, example) => `${example} ${DETECT_SECRETS_ALLOWLIST}`); // pragma: allowlist secret

	// Schemas may come from staging or a preview. Keep both the singleton and
	// its ClientOptions URL literal on production, matching the SDK default.
	if (['client.gen.ts', 'types.gen.ts'].includes(path.basename(filePath))) {
		content = content.replace(/baseUrl: '[^']*'/g, "baseUrl: 'https://api.notte.cc'");
	}

	// The SSE client copies opts before onRequest runs. Resolve fetch lazily so
	// the SDK's request interceptor can install its cancellation adapter.
	if (filePath === path.join(GENERATED_DIR, 'client/client.gen.ts')) {
		const marker = '    return createSseClient({\n      ...opts,';
		const adapter = '      // Request interceptors can replace fetch when the stream starts.\n      fetch: (input, init) => {\n        const transport = opts.fetch!;\n        return transport(input, init);\n      },';
		if (!content.includes(adapter)) {
			if (!content.includes(marker)) throw new Error(`SSE client structure changed in ${filePath}`);
			content = content.replace(marker, `${marker}\n${adapter}`);
		}
	}

	// A redirect the SDK's policy refuses (`src/api-redirects.ts`) is final: end the stream
	// with it instead of resending the request forever.
	if (filePath === path.join(GENERATED_DIR, 'core/serverSentEvents.gen.ts')) {
		const marker = '        // connection failed or aborted; retry after delay\n        onSseError?.(error);\n';
		const terminal = "        if ((error as Record<symbol, unknown> | null)?.[Symbol.for('notte-sdk.terminal')] === true) throw error;\n";
		if (!content.includes(terminal)) {
			if (!content.includes(marker)) throw new Error(`SSE retry loop structure changed in ${filePath}`);
			content = content.replace(marker, `${marker}${terminal}`);
		}
	}

	// Ensure file ends with exactly one newline
	content = content.replace(/\n+$/, '') + '\n';
	// Preserve the old operation exports when refreshing to the renamed API.
	if (path.basename(filePath) === 'index.ts' && !content.includes('as scrapeSpecializedData')) {
		content += "\nexport { fetchSpecializedData as scrapeSpecializedData } from './sdk.gen';\n";
		content += "export type { FetchSpecializedDataData as ScrapeSpecializedDataData, FetchSpecializedDataError as ScrapeSpecializedDataError, FetchSpecializedDataErrors as ScrapeSpecializedDataErrors, FetchSpecializedDataResponse as ScrapeSpecializedDataResponse, FetchSpecializedDataResponses as ScrapeSpecializedDataResponses } from './types.gen';\n";
	}

	// detect-secrets scans staged generated files and flags this schema type name.
	if (path.basename(filePath) === 'types.gen.ts' && SECRET_NAMESPACE_TYPE_PATTERN.test(content)) {
		content = content.replace(SECRET_NAMESPACE_TYPE_PATTERN, line => {
			return line.includes(DETECT_SECRETS_ALLOWLIST) ? line : `${line} ${DETECT_SECRETS_ALLOWLIST}`;
		});

		if (!SECRET_NAMESPACE_TYPE_PATTERN.test(content) || !content.includes(DETECT_SECRETS_ALLOWLIST)) {
			throw new Error(`Failed to apply detect-secrets allowlist to ${filePath}`);
		}
	}

	fs.writeFileSync(filePath, content, 'utf8');
}

// Normalize all generated files
for (const file of GENERATED_FILES) {
	const filePath = path.join(GENERATED_DIR, file);
	if (fs.existsSync(filePath)) {
		normalizeFile(filePath);
		console.log(`Normalized: ${file}`);
	} else {
		console.warn(`Warning: ${file} not found`);
	}
}

console.log('✅ All generated files normalized');
