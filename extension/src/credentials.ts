import { constants } from 'node:fs';
import { lstat, open } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export class ClientError extends Error {
  constructor(readonly code: string, message: string) { super(message); }
}

export function serviceAddress(value: string): URL {
  let address: URL;
  try { address = new URL(value); }
  catch { throw new ClientError('INVALID_SERVICE_URL', 'Set Service URL to http://127.0.0.1:<port>.'); }
  if (address.protocol !== 'http:' || address.hostname !== '127.0.0.1' || address.username || address.password
      || address.pathname !== '/' || address.search || address.hash || !address.port
      || Number(address.port) < 1024 || Number(address.port) > 65535
      || !/^http:\/\/127\.0\.0\.1:[0-9]+\/?$/.test(value)) {
    throw new ClientError('INVALID_SERVICE_URL', 'Use an exact http://127.0.0.1:<port> address without credentials, paths, or query parameters.');
  }
  return address;
}

export function defaultTokenFile(): string {
  const directory = process.platform === 'darwin'
    ? path.join(os.homedir(), 'Library', 'Application Support', 'CodeTrace')
    : path.join(process.env.XDG_STATE_HOME || path.join(os.homedir(), '.local', 'state'), 'codetrace');
  return path.join(directory, 'access.token');
}

export async function readToken(file: string): Promise<string> {
  if (!path.isAbsolute(file) || !process.getuid) {
    throw new ClientError('INVALID_TOKEN_FILE', 'Configure an absolute local Token File path on macOS/POSIX.');
  }
  let handle;
  try {
    const directory = await lstat(path.dirname(file));
    if (!directory.isDirectory() || directory.isSymbolicLink() || directory.uid !== process.getuid() || (directory.mode & 0o077)) {
      throw new Error('Unsafe directory');
    }
    handle = await open(file, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    const info = await handle.stat();
    if (!info.isFile() || info.uid !== process.getuid() || (info.mode & 0o077) || info.size > 4096) {
      throw new Error('Unsafe file');
    }
    const buffer = Buffer.alloc(4097);
    const { bytesRead } = await handle.read(buffer, 0, buffer.length, 0);
    const token = buffer.subarray(0, bytesRead).toString('utf8').trim();
    if (bytesRead > 4096 || !/^[A-Za-z0-9_-]{43}$/.test(token)) throw new Error('Invalid token');
    return token;
  } catch {
    throw new ClientError('TOKEN_FILE_UNAVAILABLE', 'Cannot safely read Token File. Start the service, check the absolute path, and use its private 0700 directory and 0600 regular file.');
  } finally { await handle?.close(); }
}
