import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchPresigned } from '@/presigned';
import { NotteError } from '@/errors';
import { markerServer, redirectServer, type CountingServer } from './helpers/redirect-servers';

// Presigned storage URLs (function code, replay videos) are fetched from the URL the API
// returned: storage serves the object itself, so a redirect means the URL or the answer is
// not what the API meant to hand out.

const servers: CountingServer[] = [];

async function track(server: Promise<CountingServer>): Promise<CountingServer> {
  const started = await server;
  servers.push(started);
  return started;
}

afterEach(async () => {
  vi.unstubAllGlobals();
  await Promise.all(servers.splice(0).map((server) => server.close()));
});

describe('fetchPresigned', () => {
  for (const status of [301, 302, 303, 307, 308]) {
    it(`refuses a ${status} redirect and never requests its target`, async () => {
      const target = await track(markerServer());
      const redirect = await track(redirectServer(status, () => `${target.url}/internal?X-Amz-Signature=NEXT`));

      const rejection = fetchPresigned(`${redirect.url}/code.py?X-Amz-Signature=SECRET`);
      await expect(rejection).rejects.toBeInstanceOf(NotteError);
      await expect(rejection).rejects.toThrow('Refusing to follow a redirect from a presigned download URL');
      await expect(rejection).rejects.not.toThrow('SECRET');
      expect(target.hits()).toBe(0);
    });
  }

  it('refuses the first hop of a redirect chain', async () => {
    const target = await track(markerServer());
    const second = await track(redirectServer(302, () => `${target.url}/internal`));
    const first = await track(redirectServer(302, () => `${second.url}/hop`));

    await expect(fetchPresigned(`${first.url}/replay.mp4`)).rejects.toThrow('Refusing to follow a redirect');
    expect(second.hits()).toBe(0);
    expect(target.hits()).toBe(0);
  });

  it.each([
    'http://files.example.test/code.py?X-Amz-Signature=SECRET',
    'http://10.0.0.1/internal',
    'http://169.254.169.254/latest/meta-data/',
    'http://127.0.0.2:8080/internal',
    'http://0.0.0.0:8080/internal',
    'http://[::ffff:127.0.0.1]:8080/internal',
    'http://localhost.example.test/internal',
    'http://127.0.0.1.nip.io/internal',
    'ftp://files.example.test/code.py',
    'file:///etc/passwd',
    'data:text/plain,internal',
    'https://user:pass@files.example.test/code.py', // pragma: allowlist secret
    'http://user@127.0.0.1:8080/code.py',
    '/code.py',
  ])('refuses %s before sending it', async (url) => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const rejection = fetchPresigned(url);
    await expect(rejection).rejects.toBeInstanceOf(NotteError);
    await expect(rejection).rejects.not.toThrow('SECRET');
    await expect(rejection).rejects.not.toThrow('pass');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('fetches an HTTPS URL without following redirects', async () => {
    const fetchMock = vi.fn(async () => new Response('code'));
    vi.stubGlobal('fetch', fetchMock);

    const response = await fetchPresigned('https://files.example.test/code.py?X-Amz-Signature=SIG');
    expect(await response.text()).toBe('code');
    expect(fetchMock).toHaveBeenCalledWith(
      'https://files.example.test/code.py?X-Amz-Signature=SIG',
      expect.objectContaining({ redirect: 'manual' }),
    );
  });

  it('fetches plain HTTP on a loopback host, for local development', async () => {
    const storage = await track(markerServer('object'));
    for (const url of [storage.url, storage.url.replace('127.0.0.1', 'localhost')]) {
      const response = await fetchPresigned(`${url}/code.py`);
      expect(response.status).toBe(200);
      expect(await response.text()).toBe('object');
    }
  });
});
