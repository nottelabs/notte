import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { chmod, mkdtemp, open, readFile, readdir, rm, stat, symlink, writeFile, type FileHandle } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const mocks = vi.hoisted(() => ({
  uploadSessionFile: vi.fn(),
  listSessionFiles: vi.fn(),
  downloadSessionFile: vi.fn(),
  deleteSessionFile: vi.fn(),
}));

vi.mock('@/lib/client/sdk.gen', async importOriginal => {
  const actual = await importOriginal<typeof import('@/lib/client/sdk.gen')>();
  return { ...actual, ...mocks };
});

import type { NotteClient } from '@/client';
import { InvalidRequestError, NotteAPIError } from '@/errors';
import { FileExistsError, FileNotFoundError, RemoteFileStorage, SessionFiles, sanitizeFilename } from '@/files';
import type { SessionFile } from '@/files';
import type { Client } from '@/lib/client/client/types.gen';
import { createClient } from '@/lib/client/client';

const generatedClient = { id: 'generated-client' } as unknown as Client;
const client = { getClient: () => generatedClient } as unknown as NotteClient;

function fileMetadata(overrides: Partial<SessionFile> = {}): SessionFile {
  return {
    id: 'file-id',
    session_id: 'session-id',
    filename: 'input.txt',
    mime_type: 'text/plain',
    size: 5,
    checksum: 'a'.repeat(64),
    created_at: '2026-08-21T00:00:00Z',
    expires_at: '2026-08-22T00:00:00Z',
    source: 'user_upload',
    ...overrides,
  };
}

function page(files: SessionFile[], total = files.length, offset = 0) {
  return { data: { files, total, limit: 1000, offset } };
}

function apiError(status = 500): NotteAPIError {
  return new NotteAPIError('/sessions/session-id/files', status, { message: 'failed' });
}

let tmpPath: string;

beforeEach(async () => {
  Object.values(mocks).forEach(mock => mock.mockReset());
  tmpPath = await mkdtemp(join(tmpdir(), 'notte-files-'));
});

afterEach(async () => {
  await rm(tmpPath, { recursive: true, force: true });
});

describe('multipart upload through the real generated client', () => {
  it('sends multipart bytes with the requested filename', async () => {
    const { uploadSessionFile } = await vi.importActual<typeof import('@/lib/client/sdk.gen')>('@/lib/client/sdk.gen');
    mocks.uploadSessionFile.mockImplementation(uploadSessionFile);
    const fetch = vi.fn<typeof globalThis.fetch>(async input => {
      const request = input instanceof Request ? input : new Request(input);
      expect(request.headers.get('content-type')).toMatch(/^multipart\/form-data; boundary=/);
      const body = await request.formData();
      const file = body.get('file') as File;
      expect(file.name).toBe('test.txt');
      expect(file.type).toBe('text/plain');
      expect(await file.text()).toBe('file bytes');
      return Response.json({ id: 'file' }, { status: 201 });
    });
    const realClient = createClient({ baseUrl: 'https://example.com', fetch });
    await expect(new SessionFiles(realClient, 'session').upload(new Blob(['file bytes']), 'test.txt')).resolves.toEqual({
      id: 'file',
    });
    expect(fetch).toHaveBeenCalledOnce();
  });
});

describe('SessionFiles', () => {
  it('uploads a Blob wrapped as a named File', async () => {
    const metadata = fileMetadata({ filename: 'report.pdf' });
    mocks.uploadSessionFile.mockResolvedValue({ data: metadata });
    const files = new SessionFiles(generatedClient, 'session-id');

    await expect(files.upload(new Blob(['pdf bytes'], { type: 'application/pdf' }), 'report.pdf')).resolves.toBe(metadata);

    const options = mocks.uploadSessionFile.mock.calls[0]![0];
    expect(options.client).toBe(generatedClient);
    expect(options.path).toEqual({ session_id: 'session-id' });
    const uploaded = options.body.file as File;
    expect(uploaded).toBeInstanceOf(File);
    expect(uploaded.name).toBe('report.pdf');
    expect(uploaded.type).toBe('application/pdf');
    expect(await uploaded.text()).toBe('pdf bytes');
  });

  it('uploads raw bytes and guesses the MIME type from the filename', async () => {
    mocks.uploadSessionFile.mockResolvedValue({ data: fileMetadata() });
    await new SessionFiles(generatedClient, 'session-id').upload(Buffer.from('hello'), 'hello.txt');
    const uploaded = mocks.uploadSessionFile.mock.calls[0]![0].body.file as File;
    expect(uploaded.name).toBe('hello.txt');
    expect(uploaded.type).toBe('text/plain');
    expect(await uploaded.text()).toBe('hello');
  });

  it('forwards source and pagination when listing files', async () => {
    const result = { files: [], total: 0, limit: 25, offset: 50 };
    mocks.listSessionFiles.mockResolvedValue({ data: result });

    await expect(
      new SessionFiles(generatedClient, 'session-id').list({ source: 'session_download', limit: 25, offset: 50 }),
    ).resolves.toBe(result);

    expect(mocks.listSessionFiles).toHaveBeenCalledWith(
      expect.objectContaining({
        path: { session_id: 'session-id' },
        query: { source: 'session_download', limit: 25, offset: 50 },
      }),
    );
  });

  it('leaves omitted pagination defaults to the API', async () => {
    mocks.listSessionFiles.mockResolvedValue(page([]));
    await new SessionFiles(generatedClient, 'session-id').list();
    expect(mocks.listSessionFiles.mock.calls[0]![0].query).toEqual({});
  });

  it('downloads binary data as a Blob', async () => {
    const blob = new Blob(['download body']);
    mocks.downloadSessionFile.mockResolvedValue({ data: blob });

    await expect(new SessionFiles(generatedClient, 'session-id').download('file-id')).resolves.toBe(blob);

    expect(mocks.downloadSessionFile).toHaveBeenCalledWith(
      expect.objectContaining({ path: { session_id: 'session-id', file_id: 'file-id' }, parseAs: 'blob' }),
    );
  });

  it('deletes a session file', async () => {
    mocks.deleteSessionFile.mockResolvedValue({ data: undefined });
    await expect(new SessionFiles(generatedClient, 'session-id').delete('file-id')).resolves.toBeUndefined();
    expect(mocks.deleteSessionFile).toHaveBeenCalledWith(
      expect.objectContaining({ path: { session_id: 'session-id', file_id: 'file-id' } }),
    );
  });

  it('finds metadata across pages and rejects unknown IDs', async () => {
    const first = fileMetadata({ id: 'first' });
    const second = fileMetadata({ id: 'second' });
    mocks.listSessionFiles.mockResolvedValueOnce(page([first], 2, 0)).mockResolvedValueOnce(page([second], 2, 1));
    const files = new SessionFiles(generatedClient, 'session-id');
    await expect(files.metadata('second')).resolves.toBe(second);
    expect(mocks.listSessionFiles.mock.calls.map(([options]) => options.query.offset)).toEqual([0, 1]);

    mocks.listSessionFiles.mockReset();
    mocks.listSessionFiles.mockResolvedValue(page([first]));
    const failure = files.metadata('missing');
    await expect(failure).rejects.toBeInstanceOf(FileNotFoundError);
    await expect(failure).rejects.toThrow('File missing was not found in session session-id');
  });

  it('rejects with FileNotFoundError on an empty session', async () => {
    mocks.listSessionFiles.mockResolvedValue(page([]));
    await expect(new SessionFiles(generatedClient, 'session-id').metadata('x')).rejects.toBeInstanceOf(FileNotFoundError);
    expect(mocks.listSessionFiles).toHaveBeenCalledOnce();
  });

  it.each([
    ['upload', () => new SessionFiles(generatedClient, 'session-id').upload(new Blob(['x']), 'x.txt'), mocks.uploadSessionFile],
    ['list', () => new SessionFiles(generatedClient, 'session-id').list(), mocks.listSessionFiles],
    ['download', () => new SessionFiles(generatedClient, 'session-id').download('file-id'), mocks.downloadSessionFile],
    ['delete', () => new SessionFiles(generatedClient, 'session-id').delete('file-id'), mocks.deleteSessionFile],
  ])('propagates %s API failures as NotteAPIError', async (_operation, invoke, mock) => {
    mock.mockRejectedValue(apiError(503));
    const failure = invoke();
    await expect(failure).rejects.toBeInstanceOf(NotteAPIError);
    await expect(failure).rejects.toMatchObject({ statusCode: 503 });
  });
});

describe('sanitizeFilename', () => {
  it.each([
    ['input.txt', 'input.txt'],
    ['../../secret.txt', 'secret.txt'],
    ['..\\..\\secret.txt', 'secret.txt'],
    ['/tmp/secret.txt', 'secret.txt'],
    ['C:\\Users\\me\\secret.txt', 'secret.txt'],
    ['C:secret.txt', 'secret.txt'],
    ['dir/sub/', 'sub'],
    ['..', '..'],
    ['', ''],
  ])('reduces %j to %j', (input, expected) => {
    expect(sanitizeFilename(input)).toBe(expected);
  });
});

describe('RemoteFileStorage', () => {
  it('requires a session for every operation', async () => {
    const storage = new RemoteFileStorage(client);
    expect(storage.isBound).toBe(false);
    expect(() => storage.sessionId).toThrow(InvalidRequestError);
    await expect(storage.list()).rejects.toThrow(/session ID/);
    await expect(storage.upload(Buffer.from('x'), 'x.txt')).rejects.toBeInstanceOf(InvalidRequestError);
    expect(mocks.listSessionFiles).not.toHaveBeenCalled();
    expect(mocks.uploadSessionFile).not.toHaveBeenCalled();
  });

  it('binds with setSessionId', async () => {
    mocks.listSessionFiles.mockResolvedValue(page([]));
    const storage = new RemoteFileStorage(client);
    storage.setSessionId('session-id');
    expect(storage.sessionId).toBe('session-id');
    await storage.list();
    expect(mocks.listSessionFiles.mock.calls[0]![0].path).toEqual({ session_id: 'session-id' });
  });

  it('is cloned when reused across sessions', () => {
    const storage = new RemoteFileStorage(client);

    const first = storage.forSession('session-a');
    const again = storage.forSession('session-a');
    const second = storage.forSession('session-b');

    expect(first).toBe(storage);
    expect(again).toBe(storage);
    expect(first.sessionId).toBe('session-a');
    expect(second).not.toBe(storage);
    expect(second.sessionId).toBe('session-b');
    expect(second.client).toBe(storage.client);
  });

  it('uploads a local path, deriving the filename', async () => {
    const local = join(tmpPath, 'input.txt');
    await writeFile(local, 'hello');
    const metadata = fileMetadata();
    mocks.uploadSessionFile.mockResolvedValue({ data: metadata });

    await expect(new RemoteFileStorage(client, 'session-id').upload(local)).resolves.toBe(metadata);

    const options = mocks.uploadSessionFile.mock.calls[0]![0];
    expect(options.client).toBe(generatedClient);
    expect(options.path).toEqual({ session_id: 'session-id' });
    const uploaded = options.body.file as File;
    expect(uploaded.name).toBe('input.txt');
    expect(uploaded.type).toBe('text/plain');
    expect(await uploaded.text()).toBe('hello');
  });

  it('honours an explicit upload filename', async () => {
    const local = join(tmpPath, 'input.txt');
    await writeFile(local, 'hello');
    mocks.uploadSessionFile.mockResolvedValue({ data: fileMetadata() });

    await new RemoteFileStorage(client, 'session-id').upload(local, 'renamed.txt');
    expect((mocks.uploadSessionFile.mock.calls[0]![0].body.file as File).name).toBe('renamed.txt');
  });

  it('rejects a non-existent path or a directory before calling the API', async () => {
    const storage = new RemoteFileStorage(client, 'session-id');
    const missing = join(tmpPath, 'non_existent_file.txt');
    const failure = storage.upload(missing);
    await expect(failure).rejects.toBeInstanceOf(InvalidRequestError);
    await expect(failure).rejects.toThrow(`Cannot upload file ${missing}: it is not a file`);
    await expect(storage.upload(tmpPath)).rejects.toBeInstanceOf(InvalidRequestError);
    expect(mocks.uploadSessionFile).not.toHaveBeenCalled();
  });

  it('uploads Blobs, Files and buffers', async () => {
    mocks.uploadSessionFile.mockResolvedValue({ data: fileMetadata() });
    const storage = new RemoteFileStorage(client, 'session-id');

    await storage.upload(new Blob(['a']));
    await storage.upload(new File(['b'], 'named.txt'));
    await storage.upload(Buffer.from('c'), 'buffer.bin');

    const names = mocks.uploadSessionFile.mock.calls.map(([options]) => (options.body.file as File).name);
    expect(names).toEqual(['file', 'named.txt', 'buffer.bin']);
  });

  it('lists, reads metadata, downloads a Blob and deletes through the session client', async () => {
    const metadata = fileMetadata();
    mocks.listSessionFiles.mockResolvedValue(page([metadata]));
    mocks.downloadSessionFile.mockResolvedValue({ data: new Blob(['hello']) });
    mocks.deleteSessionFile.mockResolvedValue({ data: undefined });
    const storage = new RemoteFileStorage(client, 'session-id');

    await expect(storage.list({ source: 'user_upload' })).resolves.toEqual(page([metadata]).data);
    await expect(storage.metadata('file-id')).resolves.toBe(metadata);
    await expect((await storage.downloadBlob('file-id')).text()).resolves.toBe('hello');
    await storage.delete('file-id');

    expect(mocks.listSessionFiles.mock.calls[0]![0].query).toEqual({ source: 'user_upload' });
    expect(mocks.deleteSessionFile.mock.calls[0]![0].path).toEqual({ session_id: 'session-id', file_id: 'file-id' });
  });

  it('streams file bytes through the bound session', async () => {
    const body = new Blob(['streamed content']).stream();
    mocks.downloadSessionFile.mockResolvedValue({ data: body });
    const storage = new RemoteFileStorage(client, 'session-id');

    const stream = await storage.stream('file-id');
    expect(stream).toBe(body);
    await expect(new Response(stream).text()).resolves.toBe('streamed content');
    expect(mocks.downloadSessionFile).toHaveBeenCalledWith(expect.objectContaining({
      path: { session_id: 'session-id', file_id: 'file-id' },
      parseAs: 'stream',
    }));
  });

  describe('download to disk', () => {
    function mockDownload(metadata: SessionFile, content: string) {
      mocks.listSessionFiles.mockResolvedValue(page([metadata]));
      mocks.downloadSessionFile.mockImplementation(async () => ({ data: new Blob([content]).stream() }));
    }

    it('writes the file under the local directory and returns its path', async () => {
      mockDownload(fileMetadata(), 'hello');
      const storage = new RemoteFileStorage(client, 'session-id');

      const destination = await storage.download('file-id', tmpPath);

      expect(destination).toBe(join(tmpPath, 'input.txt'));
      await expect(readFile(destination, 'utf8')).resolves.toBe('hello');
      expect(mocks.downloadSessionFile).toHaveBeenCalledWith(
        expect.objectContaining({ path: { session_id: 'session-id', file_id: 'file-id' }, parseAs: 'stream' }),
      );
    });

    it('creates missing directories', async () => {
      mockDownload(fileMetadata(), 'hello');
      const nested = join(tmpPath, 'nested', 'dir');
      const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', nested);
      expect(destination).toBe(join(nested, 'input.txt'));
      await expect(readFile(destination, 'utf8')).resolves.toBe('hello');
    });

    it.each(['../../secret.txt', '..\\..\\secret.txt', '/tmp/secret.txt'])('sanitizes the server filename %j', async filename => {
      mockDownload(fileMetadata({ filename }), 'hello');
      const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath);
      expect(destination).toBe(join(tmpPath, 'secret.txt'));
      await expect(readFile(destination, 'utf8')).resolves.toBe('hello');
    });

    it.each(['..', '.', '/', ''])('refuses the unsafe server filename %j', async filename => {
      mockDownload(fileMetadata({ filename }), 'hello');
      await expect(new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath)).rejects.toThrow(
        /Unsafe filename returned for file file-id/,
      );
      expect(mocks.downloadSessionFile).not.toHaveBeenCalled();
    });

    it('rejects with FileExistsError unless force is set', async () => {
      mockDownload(fileMetadata(), 'new content');
      const destination = join(tmpPath, 'input.txt');
      await writeFile(destination, 'old content');
      const storage = new RemoteFileStorage(client, 'session-id');

      const failure = storage.download('file-id', tmpPath);
      await expect(failure).rejects.toBeInstanceOf(FileExistsError);
      await expect(failure).rejects.toThrow(`${destination} already exists; pass force: true to overwrite it`);
      await expect(readFile(destination, 'utf8')).resolves.toBe('old content');
      expect(mocks.downloadSessionFile).not.toHaveBeenCalled();

      await expect(storage.download('file-id', tmpPath, { force: true })).resolves.toBe(destination);
      await expect(readFile(destination, 'utf8')).resolves.toBe('new content');
    });

    async function downloadUnderUmask(storage: RemoteFileStorage, options: { force?: boolean } = {}, umask = 0o022) {
      const previous = process.umask(umask);
      try {
        return await storage.download('file-id', tmpPath, options);
      } finally {
        process.umask(previous);
      }
    }

    it.skipIf(process.platform === 'win32').each([false, true])(
      'saves the file readable by its owner only (force: %s)',
      async force => {
        mockDownload(fileMetadata(), 'private');
        const storage = new RemoteFileStorage(client, 'session-id');

        const destination = await downloadUnderUmask(storage, { force });

        expect((await stat(destination)).mode & 0o777).toBe(0o600);
        expect(await readdir(tmpPath)).toEqual(['input.txt']);
      },
    );

    it.skipIf(process.platform === 'win32').each([false, true])(
      'saves the file readable and writable by its owner under a umask that masks the owner (force: %s)',
      async force => {
        mockDownload(fileMetadata(), 'private');

        const destination = await downloadUnderUmask(new RemoteFileStorage(client, 'session-id'), { force }, 0o277);

        expect((await stat(destination)).mode & 0o777).toBe(0o600);
        await expect(readFile(destination, 'utf8')).resolves.toBe('private');
      },
    );

    it.skipIf(process.platform === 'win32')('keeps the partial file private while it downloads', async () => {
      mocks.listSessionFiles.mockResolvedValue(page([fileMetadata()]));
      let partialMode: number | undefined;
      mocks.downloadSessionFile.mockImplementation(async () => ({
        data: new ReadableStream<Uint8Array>({
          // The write stream opens its file after the first chunk arrives.
          async pull(controller) {
            const [partial] = (await readdir(tmpPath)).filter(name => name.endsWith('.part'));
            if (partial === undefined) {
              controller.enqueue(new TextEncoder().encode('pri'));
              await new Promise(resolve => setTimeout(resolve, 5));
              return;
            }
            partialMode = (await stat(join(tmpPath, partial))).mode & 0o777;
            controller.enqueue(new TextEncoder().encode('vate'));
            controller.close();
          },
        }),
      }));

      await downloadUnderUmask(new RemoteFileStorage(client, 'session-id'));

      expect(partialMode).toBe(0o600);
    });

    it.skipIf(process.platform === 'win32')('releases the response when the file cannot be made private', async () => {
      mocks.listSessionFiles.mockResolvedValue(page([fileMetadata()]));
      let cancelled = false;
      mocks.downloadSessionFile.mockImplementation(async () => ({
        data: new ReadableStream<Uint8Array>({
          cancel() {
            cancelled = true;
          },
        }),
      }));
      const probe = await open(join(tmpPath, 'probe'), 'w');
      const fileHandle = Object.getPrototypeOf(probe) as FileHandle;
      await probe.close();
      await rm(join(tmpPath, 'probe'));
      const chmodSpy = vi
        .spyOn(fileHandle, 'chmod')
        .mockRejectedValue(Object.assign(new Error('operation not permitted'), { code: 'EPERM' }));
      try {
        await expect(new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath)).rejects.toThrow(
          'operation not permitted',
        );
      } finally {
        chmodSpy.mockRestore();
      }

      expect(cancelled).toBe(true);
      expect(await readdir(tmpPath)).toEqual([]);
    });

    it.skipIf(process.platform === 'win32')('makes a replaced readable file private', async () => {
      mockDownload(fileMetadata(), 'new content');
      const destination = join(tmpPath, 'input.txt');
      await writeFile(destination, 'old content');
      await chmod(destination, 0o644);

      await downloadUnderUmask(new RemoteFileStorage(client, 'session-id'), { force: true });

      expect((await stat(destination)).mode & 0o777).toBe(0o600);
    });

    it('does not follow a predictable temporary symlink', async () => {
      const outside = join(tmpPath, '..', `notte-outside-${process.pid}.txt`);
      await writeFile(outside, 'safe');
      try {
        await symlink(outside, join(tmpPath, '.input.txt.part'));
        mockDownload(fileMetadata(), 'download');

        const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath);

        await expect(readFile(destination, 'utf8')).resolves.toBe('download');
        await expect(readFile(outside, 'utf8')).resolves.toBe('safe');
      } finally {
        await rm(outside, { force: true });
      }
    });

    it('cleans up the temporary file when the stream fails', async () => {
      mocks.listSessionFiles.mockResolvedValue(page([fileMetadata()]));
      mocks.downloadSessionFile.mockResolvedValue({
        data: new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode('partial'));
            controller.error(new Error('connection reset'));
          },
        }),
      });

      await expect(new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath)).rejects.toThrow('connection reset');

      const { readdir } = await import('node:fs/promises');
      await expect(readdir(tmpPath)).resolves.toEqual([]);
    });

    it('propagates download API errors', async () => {
      mocks.listSessionFiles.mockResolvedValue(page([fileMetadata()]));
      mocks.downloadSessionFile.mockRejectedValue(apiError(410));
      await expect(new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath)).rejects.toMatchObject({
        statusCode: 410,
      });
    });
  });
});

// Names a server may return that a shell, a build tool, a project loader or the file
// manager would act on once they sit in the directory. Without `filename` none is saved.
const REFUSED_SERVER_NAMES = [
  // Hidden files: shell startup files, direnv, dotenv, package managers, git.
  '.zshrc', '.bashrc', '.bash_profile', '.profile', '.envrc', '.env', '.npmrc', '.gitconfig', '.gitattributes',
  '.tool-versions', '.git', '.ZshRc',
  // Build and project files, in any case (macOS and Windows file systems ignore case).
  'Makefile', 'makefile', 'GNUmakefile', 'MAKEFILE', 'justfile', 'Rakefile', 'Gemfile', 'package.json',
  'pyproject.toml', 'setup.py', 'conftest.py', 'sitecustomize.py', 'go.mod', 'Cargo.toml', 'build.rs',
  'build.gradle', 'gradlew', 'pom.xml', 'CMakeLists.txt', 'flake.nix', 'mise.toml', 'Taskfile.yml',
  'desktop.ini', 'autorun.inf', 'binding.gyp',
  // Python source and native modules shadow a module of the same name under python -m/-c.
  'json.py', 'requests.py', 'json.so', 'json.pyd', 'index.node',
  // Files Windows runs from the working directory or acts on when the folder is opened.
  'git.exe', 'git.bat', 'python.cmd', 'npm.com', 'notte.ps1', 'run.vbs', 'tool.js', 'Report.LNK', 'page.url',
  '@x.scf', 'dll.dll', 'x.command', 'x.desktop', 'x.library-ms',
  // Windows device names, with or without an extension.
  'CON', 'nul', 'nul.txt', 'COM1', 'lpt9.log', 'AUX.json', 'CONIN$', 'com\u00b9',
  // Trailing dots and spaces, which Windows strips: "Makefile." is Makefile.
  'Makefile.', 'Makefile ', 'report.txt.', 'report.txt ',
  // Lookalikes a case-insensitive file system or a Unicode-folding lookup treats as a
  // refused name: Kelvin sign K, long s, fullwidth letters and a one-dot leader.
  'Ma\u212aefile', '\u017fetup.py', '\uff2dakefile', '\u2024zshrc',
  // Fullwidth forms of a trailing dot, an asterisk and a slash before an extension.
  'Makefile\uff0e', 'a\uff0ab.txt', 'report\uff0f.exe',
  // Control and invisible characters, and characters Windows gives a meaning.
  'report\x00.txt', 'report\n.txt', 'report\x1b[31m.txt', 'report\x85.txt', 'report\u202egnp.exe',
  'report\u200b.txt', 'report:stream.txt', 'a<b.txt', 'a|b.txt', 'a?b.txt', 'a*b.txt', 'a"b.txt',
  // A leading dash: `tar cf out.tar *` reads it as an option (fullwidth too).
  '--checkpoint=1', '--checkpoint-action=exec=sh x.sh', '-rf', '\uff0d-help.txt',
  // The last element of a path is what is checked.
  'dir/sub/.zshrc', '..\\..\\Makefile',
];

const ACCEPTED_SERVER_NAMES = [
  'report.csv', 'export_2026-12-24.json', 'rapport-\u00e9t\u00e9.pdf', '\u5831\u544a.xlsx', 'page.html',
  'screenshot.png', 'Makefile.txt', 'notes.md', 'makefile-notes.pdf', 'data.tar.gz', 'console.log',
  'nullable.txt', 'con-fig.txt', 'COM10.txt', 'make file.txt',
  // Not device names: a non-ASCII digit, and a space Windows keeps.
  'com\u0663.txt', 'nul\u1680.log',
];

describe('download to disk: server-chosen names', () => {

  function serve(filename: string) {
    mocks.listSessionFiles.mockResolvedValue(page([fileMetadata({ filename })]));
    mocks.downloadSessionFile.mockImplementation(async () => ({ data: new Blob(['planted']).stream() }));
  }

  it.each(REFUSED_SERVER_NAMES)('refuses %j, with or without force', async filename => {
    serve(filename);
    const storage = new RemoteFileStorage(client, 'session-id');
    for (const force of [false, true]) {
      await expect(storage.download('file-id', tmpPath, { force })).rejects.toThrow(
        /pass the filename option to choose one/,
      );
    }
    expect(mocks.downloadSessionFile).not.toHaveBeenCalled();
    await expect(readdir(tmpPath)).resolves.toEqual([]);
  });

  it.each(ACCEPTED_SERVER_NAMES)('keeps %j', async filename => {
    serve(filename);
    const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath);
    expect(destination).toBe(join(tmpPath, filename));
    await expect(readFile(destination, 'utf8')).resolves.toBe('planted');
  });

  it('saves under a name the caller chose', async () => {
    serve('.zshrc');
    const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath, {
      filename: 'Makefile',
    });
    expect(destination).toBe(join(tmpPath, 'Makefile'));
    await expect(readFile(destination, 'utf8')).resolves.toBe('planted');
  });

  it('saves under a long chosen name: the temporary file is not named after it', async () => {
    serve('report.csv');
    const filename = `${'a'.repeat(246)}.txt`;
    const destination = await new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath, { filename });
    expect(destination).toBe(join(tmpPath, filename));
    await expect(readdir(tmpPath)).resolves.toEqual([filename]);
  });

  it.each(['sub/Makefile', '..\\Makefile', '..', ''])('refuses the chosen filename %j with a path in it', async filename => {
    serve('report.csv');
    await expect(new RemoteFileStorage(client, 'session-id').download('file-id', tmpPath, { filename })).rejects.toThrow(
      /filename must be a single path element/,
    );
    await expect(readdir(tmpPath)).resolves.toEqual([]);
  });
});
