import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { transformSync } from 'esbuild';
import { describe, expect, it } from 'vitest';
import { ExpectedFunctionError, FunctionError, NotteError, RetryableFunctionError } from '@/errors';
import * as sdk from '@/index';

type Attributes = { heal: boolean; retry: boolean; status_code: number; code: string | undefined };

function attributes(error: FunctionError): Attributes {
  return { heal: error.heal, retry: error.retry, status_code: error.status_code, code: error.code };
}

/** Constructor names along the prototype chain, as the Functions runtime reads them. */
function chain(error: object): string[] {
  const names: string[] = [];
  // Stop before the root object, which belongs to another realm in the minified case.
  for (let proto = Object.getPrototypeOf(error); Object.getPrototypeOf(proto) !== null; proto = Object.getPrototypeOf(proto)) {
    names.push(proto.constructor.name);
  }
  return names;
}

describe('typed function errors', () => {
  it('are exported from the package entry point', () => {
    expect(sdk.FunctionError).toBe(FunctionError);
    expect(sdk.ExpectedFunctionError).toBe(ExpectedFunctionError);
    expect(sdk.RetryableFunctionError).toBe(RetryableFunctionError);
  });

  it('have the Python SDK defaults', () => {
    expect(attributes(new FunctionError('x'))).toEqual({ heal: true, retry: false, status_code: 500, code: undefined });
    expect(attributes(new ExpectedFunctionError('x'))).toEqual({ heal: false, retry: false, status_code: 422, code: undefined });
    expect(attributes(new RetryableFunctionError('x'))).toEqual({ heal: false, retry: true, status_code: 503, code: undefined });
  });

  it('are plain Errors named after their class, not SDK errors', () => {
    const error = new ExpectedFunctionError('no unique account', { cause: 'lookup' });
    expect(error).toBeInstanceOf(FunctionError);
    expect(error).toBeInstanceOf(Error);
    expect(error).not.toBeInstanceOf(NotteError);
    expect(error.name).toBe('ExpectedFunctionError');
    expect(error.message).toBe('no unique account');
    expect(error.cause).toBe('lookup');
    expect(String(error)).toBe('ExpectedFunctionError: no unique account');
    expect(chain(error)).toEqual(['ExpectedFunctionError', 'FunctionError', 'Error']);
    expect(chain(new RetryableFunctionError())).toEqual(['RetryableFunctionError', 'FunctionError', 'Error']);
  });

  it('keep the defaults off the instance so subclasses can override them', () => {
    const error = new RetryableFunctionError('down');
    expect(Object.keys(error)).not.toEqual(expect.arrayContaining(['heal', 'retry', 'status_code', 'code']));
    expect('status_code' in error).toBe(true);
    expect('code' in error).toBe(true);
  });

  it('let subclasses override attributes with class fields', () => {
    class AccountNotUnique extends ExpectedFunctionError {
      status_code = 409;
    }
    class PortalUnavailable extends RetryableFunctionError {
      code = 'portal_down';
      heal = true;
    }

    const notUnique = new AccountNotUnique('2 accounts match');
    expect(attributes(notUnique)).toEqual({ heal: false, retry: false, status_code: 409, code: undefined });
    expect(notUnique.name).toBe('AccountNotUnique');
    expect(chain(notUnique)).toEqual(['AccountNotUnique', 'ExpectedFunctionError', 'FunctionError', 'Error']);

    expect(attributes(new PortalUnavailable())).toEqual({ heal: true, retry: true, status_code: 503, code: 'portal_down' });
    // Overrides stay on the subclass.
    expect(attributes(new ExpectedFunctionError())).toEqual({ heal: false, retry: false, status_code: 422, code: undefined });
  });

  it('let an instance set its own attributes', () => {
    const error = Object.assign(new ExpectedFunctionError('refused'), { code: 'order_needs_review', status_code: 409 });
    expect(attributes(error)).toEqual({ heal: false, retry: false, status_code: 409, code: 'order_needs_review' });
    expect(new ExpectedFunctionError().code).toBeUndefined();
  });

  it('keep their class names when a bundler minifies them', () => {
    const source = readFileSync(fileURLToPath(new URL('../src/errors.ts', import.meta.url)), 'utf8');
    const { code } = transformSync(source, { loader: 'ts', format: 'cjs', minify: true, target: 'es2022' });
    // The minifier renames local classes; the test fails if this stops proving anything.
    expect(code).not.toMatch(/class ExpectedFunctionError\b/);

    type ErrorClass = new (message?: string) => Error;
    const module = { exports: {} as Record<string, ErrorClass> };
    runInNewContext(code, { module, exports: module.exports, console, setTimeout });
    const { ExpectedFunctionError: Expected, RetryableFunctionError: Retryable } = module.exports;

    class AccountNotUnique extends Expected {}
    const error = new AccountNotUnique('x');
    expect(chain(error)).toEqual(['AccountNotUnique', 'ExpectedFunctionError', 'FunctionError', 'Error']);
    expect(new Expected('x').name).toBe('ExpectedFunctionError');
    expect(chain(new Retryable('x'))).toEqual(['RetryableFunctionError', 'FunctionError', 'Error']);
    expect((error as unknown as Attributes).status_code).toBe(422);
  });
});
