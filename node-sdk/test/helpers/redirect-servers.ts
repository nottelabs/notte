import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

/** A local HTTP server that counts its requests, for redirect tests. */
export interface CountingServer {
  url: string;
  hits: () => number;
  close: () => Promise<void>;
}

async function listen(server: Server): Promise<string> {
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      server.off('error', reject);
      resolve();
    });
  });
  return `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
}

function closer(server: Server): () => Promise<void> {
  return () => new Promise<void>((resolve) => server.close(() => resolve()));
}

/** Answers every request with `body`. A download refused before it must never reach it. */
export async function markerServer(body = 'internal-marker'): Promise<CountingServer> {
  let hits = 0;
  const server = createServer((_request, response) => {
    hits += 1;
    response.end(body);
  });
  return { url: await listen(server), hits: () => hits, close: closer(server) };
}

/** Answers every request with a redirect to `location()`. */
export async function redirectServer(status: number, location: () => string): Promise<CountingServer> {
  let hits = 0;
  const server = createServer((_request, response) => {
    hits += 1;
    response.writeHead(status, { location: location() });
    response.end();
  });
  return { url: await listen(server), hits: () => hits, close: closer(server) };
}
