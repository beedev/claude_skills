/**
 * Elixa's test helper: Playwright's own `test` and `expect`, which also keep the proof for the functional test report
 * (Elixa docs/elixa/THREE-REPORTS-DESIGN-2026-12-26.md section 3). Elixa puts this file in tests/support/ and
 * replaces it before every test round: do not edit it here.
 *
 *   import { test, expect, picture } from '../../support/proof';
 *   await expect(page.getByTestId('total'), 'Total after the discount').toHaveText('$70.00');
 *   await picture(page, 'The cart after the discount');
 *
 * Every comparison is Playwright's own, with its waiting and its messages; the helper only writes down what was
 * expected, what was seen and whether they agree. A picture is taken by `picture`, at the end of a test that used a
 * page and took none, and always when a test fails. Without PROOF_DIR (a run by hand) nothing is written.
 */
import { expect as baseExpect, test as baseTest, type Page, type TestInfo } from '@playwright/test';
import * as fs from 'node:fs';
import * as path from 'node:path';

interface Check { what: string; how: string; expected: string; seen: string; ok: boolean }
interface Picture { file: string; caption: string; auto: boolean }
interface State { info: TestInfo; dir: string; checks: Check[]; pictures: Picture[]; page?: Page; shotFailed: boolean }

const ROOT = process.env.PROOF_DIR ?? '';
const LONGEST = 300;
let now: State | undefined;     // a worker runs one test at a time

const hide = (s: string): string => s.replace(/eyJ[\w-]+\.[\w-]+\.[\w-]*/g, '[token]').replace(/(bearer\s+)[\w.~+/=-]+/gi, '$1[token]')
  .replace(/("(?:[^"]*(?:password|secret|token|api_?key)[^"]*)"\s*:\s*)"[^"]*"/gi, '$1"[hidden]"');

/** A value as short text, with sign-in tokens removed: the report goes to a customer. */
function text(v: unknown): string {
  let s: string;
  if (v === undefined) return '';
  if (typeof v === 'string') s = v;
  else if (v instanceof RegExp) s = String(v);
  else {
    try { s = JSON.stringify(v, (_k, x) => (x instanceof RegExp || typeof x === 'bigint' ? String(x) : typeof x?.asymmetricMatch === 'function' ? '(any fitting value)' : x)) ?? String(v); } catch { s = String(v); }
  }
  s = hide(s).replace(/\s+/g, ' ').trim();
  return s.length > LONGEST ? `${s.slice(0, LONGEST)}…` : s;
}

/** True for a Playwright Locator, without importing its class. */
const isLocator = (v: any): boolean => !!v && typeof v === 'object' && typeof v.page === 'function' && typeof v.innerText === 'function';
const isPage = (v: any): v is Page => !!v && typeof v === 'object' && typeof v.goto === 'function' && typeof v.screenshot === 'function';

/** What a web comparison saw, for one that passed: read from the page only when the value adds something. */
async function seenOnPage(actual: any, how: string): Promise<string | undefined> {
  const opt = { timeout: 1000 };
  try {
    if (isPage(actual)) return how === 'toHaveURL' ? actual.url() : how === 'toHaveTitle' ? await actual.title() : undefined;
    if (how === 'toHaveCount') return String(await actual.count());
    if (how === 'toHaveValue') return await actual.inputValue(opt);
    if (how === 'toHaveText' || how === 'toContainText') return (await actual.allInnerTexts()).join(' | ');
  } catch { /* the page moved on: the comparison itself passed */ }
  return undefined;
}

const WORDS: Record<string, string> = {
  toBeVisible: 'visible', toBeHidden: 'hidden', toBeEnabled: 'enabled', toBeDisabled: 'disabled', toBeChecked: 'checked',
  toBeFocused: 'focused', toBeEditable: 'editable', toBeEmpty: 'empty', toBeAttached: 'present', toBeInViewport: 'in view',
  toBeTruthy: 'yes', toBeFalsy: 'no', toBeNull: 'nothing', toBeUndefined: 'nothing', toBeDefined: 'present', toBeOK: 'a good answer',
};
const LEAD: Record<string, string> = {
  toContain: 'contains ', toContainText: 'contains ', toContainEqual: 'contains ', toMatch: 'matches ', toMatchObject: 'has ',
  toBeGreaterThan: 'more than ', toBeGreaterThanOrEqual: 'at least ', toBeLessThan: 'less than ', toBeLessThanOrEqual: 'at most ',
};

function expectedWords(how: string, args: unknown[], not: boolean): string {
  const v = WORDS[how] ?? (LEAD[how] ?? '') + args.filter((a, i) => !(i > 0 && a && typeof a === 'object' && !Array.isArray(a) && !(a instanceof RegExp))).map(text).join(', ');
  return (not ? 'not ' : '') + v;
}

function describe(actual: any, how: string, message: string): string {
  if (message) return text(message);      // many tests put the whole server answer here: it can hold a sign-in token
  if (isLocator(actual)) return String(actual).replace(/^Locator@/, '');
  return isPage(actual) ? (how === 'toHaveURL' ? 'Address of the page' : 'The page') : '';
}

/** Playwright's matchers, each one noted. */
function watched(matchers: any, actual: any, message: string, how: { not?: boolean; soft?: boolean; late?: boolean }): any {
  return new Proxy(matchers, {
    get(target, name) {
      const m = target[name];
      if (name === 'not') return watched(m, actual, message, { ...how, not: !how.not });
      if (name === 'resolves' || name === 'rejects') return watched(m, actual, message, { ...how, late: true });
      if (typeof m !== 'function' || typeof name !== 'string') return m;
      return (...args: unknown[]) => {
        const s = now;
        if (!s) return m.apply(target, args);
        if (isLocator(actual)) s.page = actual.page(); else if (isPage(actual)) s.page = actual;
        const web = isLocator(actual) || isPage(actual);
        const errorsBefore = s.info.errors.length;
        // noted before it is known: a comparison the test's own time limit cuts off stays in the record as not agreed
        const c: Check = { what: describe(actual, name, message), how: name, expected: expectedWords(name, args, !!how.not), seen: '', ok: false };
        s.checks.push(c);
        const passed = (seen?: string) => {
          c.ok = s.info.errors.length === errorsBefore;       // expect.soft notes its failure instead of throwing
          const plain = web || how.late || typeof actual === 'function' ? undefined : text(actual);
          c.seen = seen !== undefined ? text(seen) : plain ?? (c.ok ? 'as expected' : '');
          if (!c.ok && !c.seen) c.seen = text(s.info.errors.at(-1)?.message?.replace(/\u001b\[[\d;]*m/g, ''));
        };
        const failed = (e: any) => {
          // the error points at the test's line, not at this file: a person and a fix session read it
          if (typeof e?.stack === 'string') e.stack = e.stack.split('\n').filter((l: string) => !/support[\\/]proof\.ts/.test(l)).join('\n');
          const r = e?.matcherResult;
          c.seen = r && r.actual !== undefined ? text(r.actual) : web ? 'not on the screen as expected' : how.late || typeof actual === 'function' ? text(String(e?.message ?? '').replace(/\u001b\[[\d;]*m/g, '')) : text(actual);
        };
        let out: any;
        try { out = m.apply(target, args); } catch (e) { failed(e); throw e; }
        if (out && typeof out.then === 'function') {
          return out.then(async (v: any) => { passed(web && !how.not ? await seenOnPage(actual, name) : undefined); return v; }, (e: any) => { failed(e); throw e; });
        }
        passed();
        return out;
      };
    },
  });
}

function wrap(base: any, soft = false): any {
  return new Proxy(base, {
    apply(target, self, args) {
      const m = args[1];
      return watched(Reflect.apply(target, self, args), args[0], typeof m === 'string' ? m : m?.message ?? '', { soft });
    },
    get(target, name) {
      const v = target[name];
      if (name === 'soft') return wrap(v, true);
      if (name === 'poll') return wrap(v);
      if (name === 'configure' || name === 'extend') return (...a: any[]) => wrap(v.apply(target, a), soft);
      return v;
    },
  });
}

export const expect: typeof baseExpect = wrap(baseExpect);

async function shoot(s: State, page: Page, caption: string, auto: boolean): Promise<void> {
  if (page.isClosed() || page.url() === 'about:blank') return;
  const file = `${s.pictures.length + 1}.jpg`;
  await page.screenshot({ path: path.join(s.dir, file), type: 'jpeg', quality: 75, animations: 'disabled', timeout: 10_000 });
  s.pictures.push({ file, caption, auto });
}

/** Takes a picture of the screen as it is now, for the report. Say in the caption what the reader should see. */
export async function picture(page: Page, caption: string): Promise<void> {
  if (now) await shoot(now, page, caption, false).catch(() => { /* a picture never decides a test */ });
}

/** The last picture of a test: always when it fails, else only when the test took none. */
async function lastPicture(page: Page | undefined): Promise<void> {
  const s = now;
  if (!s || !page || s.shotFailed) return;
  const bad = s.info.status !== s.info.expectedStatus;
  if (!bad && s.pictures.length) return;
  s.shotFailed = true;
  await shoot(s, page, bad ? 'The screen when the test failed' : 'The screen at the end of the test', true).catch(() => { s.shotFailed = false; });
}

export const test = baseTest.extend<{ proof: void }>({
  proof: [async ({}, use, info) => {
    if (!ROOT) { await use(); return; }
    const dir = path.join(ROOT, `${path.basename(info.file).replace(/\W+/g, '-')}-${info.testId.slice(-12)}${info.retry ? `-r${info.retry}` : ''}`);
    fs.rmSync(dir, { recursive: true, force: true });
    fs.mkdirSync(dir, { recursive: true });
    const s: State = { info, dir, checks: [], pictures: [], shotFailed: false };
    now = s;
    await use();
    await lastPicture(s.page);      // a page the test opened itself (its own browser context) is still open here
    now = undefined;
    const clean = (m?: string) => (m ?? '').replace(/\u001b\[[\d;]*m/g, '');
    fs.writeFileSync(path.join(dir, 'proof.json'), JSON.stringify({
      file: path.relative(process.cwd(), info.file), title: info.title, titlePath: info.titlePath.slice(1), line: info.line,
      status: info.status, expectedStatus: info.expectedStatus, retry: info.retry, ms: Math.round(info.duration),
      errors: info.errors.map((e) => hide(clean(e.message)).slice(0, 1500)), checks: s.checks, pictures: s.pictures,
    }, null, 1));
  }, { auto: true }],
  page: async ({ page }, use) => {
    if (now) now.page = page;
    await use(page);
    await lastPicture(page);
  },
});
export type { APIRequestContext, APIResponse, Browser, BrowserContext, Locator, Page, TestInfo } from '@playwright/test';
// everything else the test tool offers (browsers, devices, request ...) as it is; `test` and `expect` above win over its own
export * from '@playwright/test';
