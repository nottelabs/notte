// @sniptest filename=typed_errors.ts
// @sniptest show=1-23
import { ExpectedFunctionError, RetryableFunctionError } from 'notte-sdk';

class AccountNotUnique extends ExpectedFunctionError {
  status_code = 409;
}

class PortalUnavailable extends RetryableFunctionError {}

interface Input {
  email: string;
  accountIds: string[];
  portalUp?: boolean;
}

export async function run({ email, accountIds, portalUp = true }: Input) {
  if (!portalUp) {
    throw new PortalUnavailable('The portal is down, try again later');
  }
  if (accountIds.length !== 1) {
    throw new AccountNotUnique(`${accountIds.length} accounts match ${email}`);
  }
  return { account_id: accountIds[0] };
}

async function raised(accountIds: string[], portalUp = true): Promise<unknown> {
  try {
    await run({ email: 'user@example.com', accountIds, portalUp });
  } catch (error) {
    return error;
  }
  return null;
}

const ok = await run({ email: 'a@example.com', accountIds: ['acct_1'] });
if (ok.account_id !== 'acct_1') throw new Error('Unexpected result');
const notUnique = await raised(['acct_1', 'acct_2']);
if (!(notUnique instanceof AccountNotUnique) || notUnique.status_code !== 409 || notUnique.heal) {
  throw new Error('Expected AccountNotUnique');
}
const unavailable = await raised(['acct_1'], false);
if (!(unavailable instanceof PortalUnavailable) || !unavailable.retry || unavailable.status_code !== 503) {
  throw new Error('Expected PortalUnavailable');
}
const results = [true];
export { results };
